#!/usr/local/bin/python3
"""
RTSP Helper para OPNsense.

Intercepta (mediante reglas rdr de pf) las conexiones RTSP de los clientes de
la LAN hacia los servidores configurados, las reenvía tal cual al servidor y
lee las peticiones SETUP para abrir dinámicamente los puertos UDP (RTP/RTCP)
que el cliente ha pedido. Cuando la sesión RTSP termina (TEARDOWN o cierre de
la conexión) las aperturas se eliminan.

Reescritura del script de JGeek00/opnsense-rtsp-helper (originalmente de
QuentinC). Fallos corregidos respecto al original:

  * select() con más de 1024 descriptores (rangos /22 o mayores) rompía el
    proceso: ahora se usa selectors (kqueue en FreeBSD) y se sube RLIMIT_NOFILE.
  * Atributos de clase compartidos entre servidores proxy y un bucle con
    sleep(0.0001) que consumía CPU: ahora hay un único bucle de eventos.
  * connect() bloqueante al servidor: un servidor caído congelaba todo.
  * send() sin comprobar envíos parciales: se perdían datos.
  * line.decode() sobre datos binarios (RTP interleaved) lanzaba excepción y
    mataba el demonio: ahora se parsea en bytes / latin-1 con buffer.
  * Las cabeceras partidas entre varios paquetes TCP no se detectaban.
  * Cada SETUP sustituía a los puertos del anterior (audio + vídeo => sólo
    quedaba el último): ahora se acumulan por sesión.
  * Permisos con un único puerto ("554") hacían fallar el arranque y los
    rangos se comparaban como cadenas ("999" > "1024").
  * Sin permisos configurados no se permitía a ningún cliente (en silencio).
  * Líneas vacías en el fichero de configuración rompían el arranque.
  * Cientos/miles de reglas rdr evaluadas para cada conexión nueva del
    firewall: ahora van en sub-anclas protegidas por una regla con la red.
  * Los mensajes iban a print() (/dev/null): ahora se registran en syslog.
"""

import argparse
import configparser
import errno
import ipaddress
import json
import os
import re
import resource
import selectors
import signal
import socket
import subprocess
import sys
import syslog
import time

CONFIG_FILE = '/usr/local/etc/rtsphelper/rtsphelper.conf'
STATE_FILE = '/var/run/rtsphelper.json'
ANCHOR = 'rtsphelper'
PF_TAG = 'RTSPHELPER'
PFCTL = '/sbin/pfctl'

BUF_SIZE = 65536
MAX_PENDING = 1024 * 1024        # por sentido, antes de dejar de leer
MAX_HEADER = 64 * 1024           # tamaño máximo de una cabecera RTSP
CONNECT_TIMEOUT = 10.0
DEFAULT_MAX_HOSTS = 4096
DEFAULT_PERMISSION_NETS = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')


# --------------------------------------------------------------------------
# utilidades
# --------------------------------------------------------------------------

class Log:
    debug_enabled = False
    to_stderr = False

    @classmethod
    def _emit(cls, prio, msg):
        if cls.to_stderr:
            sys.stderr.write(msg + '\n')
        else:
            syslog.syslog(prio, msg)

    @classmethod
    def info(cls, msg):
        cls._emit(syslog.LOG_NOTICE, msg)

    @classmethod
    def warn(cls, msg):
        cls._emit(syslog.LOG_WARNING, msg)

    @classmethod
    def error(cls, msg):
        cls._emit(syslog.LOG_ERR, msg)

    @classmethod
    def debug(cls, msg):
        if cls.debug_enabled:
            cls._emit(syslog.LOG_DEBUG, msg)


def parse_port_range(text):
    """'554' -> (554, 554); '1024-65535' -> (1024, 65535). ValueError si no es válido."""
    text = str(text).strip()
    m = re.fullmatch(r'(\d{1,5})(?:\s*[-:]\s*(\d{1,5}))?', text)
    if not m:
        raise ValueError('rango de puertos no válido: %r' % text)
    lo = int(m.group(1))
    hi = int(m.group(2)) if m.group(2) else lo
    if lo > hi:
        lo, hi = hi, lo
    if lo < 1 or hi > 65535:
        raise ValueError('puerto fuera de rango: %r' % text)
    return lo, hi


class Config:
    def __init__(self):
        self.interface = None
        self.max_hosts = DEFAULT_MAX_HOSTS
        self.rtp_source = 'server'
        self.debug = False
        self.hosts = []          # [(IPv4Network, port)]
        self.permissions = []    # [(IPv4Network, (lo, hi))]
        self.default_permissions = False

    @classmethod
    def load(cls, path):
        cp = configparser.ConfigParser(interpolation=None)
        with open(path) as fh:
            cp.read_file(fh)
        return cls.from_parser(cp)

    @classmethod
    def from_string(cls, text):
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string(text)
        return cls.from_parser(cp)

    @classmethod
    def from_parser(cls, cp):
        cfg = cls()
        if cp.has_section('general'):
            g = cp['general']
            cfg.interface = (g.get('interface') or '').strip() or None
            cfg.max_hosts = g.getint('max_hosts', DEFAULT_MAX_HOSTS)
            cfg.rtp_source = (g.get('rtp_source') or 'server').strip()
            cfg.debug = g.getboolean('debug', False)
        if cp.has_section('hosts'):
            for key, value in cp['hosts'].items():
                try:
                    net, port = value.split()
                    network = ipaddress.IPv4Network(net, strict=False)
                    cfg.hosts.append((network, parse_port_range(port)[0]))
                except ValueError as exc:
                    Log.error('host %s ignorado (%s): %s' % (key, value, exc))
        if cp.has_section('permissions'):
            for key, value in cp['permissions'].items():
                try:
                    parts = value.split()
                    network = ipaddress.IPv4Network(parts[0], strict=False)
                    ports = parse_port_range(parts[1] if len(parts) > 1 else '1024-65535')
                    cfg.permissions.append((network, ports))
                except (ValueError, IndexError) as exc:
                    Log.error('permiso %s ignorado (%s): %s' % (key, value, exc))
        if not cfg.permissions:
            # sin permisos explícitos: sólo clientes con direcciones privadas
            cfg.permissions = [(ipaddress.IPv4Network(n), (1024, 65535)) for n in DEFAULT_PERMISSION_NETS]
            cfg.default_permissions = True
        return cfg

    def allowed_client(self, ip):
        addr = ipaddress.IPv4Address(ip)
        return any(addr in net for net, _ in self.permissions)

    def allowed_port(self, ip, port):
        addr = ipaddress.IPv4Address(ip)
        return any(addr in net and lo <= port <= hi for net, (lo, hi) in self.permissions)


def expand_hosts(hosts, max_hosts):
    """Devuelve [(group_index, network, ip, port)] respetando max_hosts."""
    result = []
    for idx, (network, port) in enumerate(hosts):
        if network.prefixlen == 32:
            addrs = [network.network_address]
        else:
            addrs = list(network.hosts()) if network.prefixlen < 31 else list(network)
        if len(result) + len(addrs) > max_hosts:
            Log.error('%s:%d ignorado: se superaría el máximo de %d hosts '
                      '(ajústalo en la configuración)' % (network, port, max_hosts))
            continue
        for addr in addrs:
            result.append((idx, network, str(addr), port))
    return result


# --------------------------------------------------------------------------
# parser RTSP (sentido cliente -> servidor)
# --------------------------------------------------------------------------

class RtspRequest:
    def __init__(self, method, headers):
        self.method = method
        self.headers = headers   # nombre en minúsculas -> [valores]

    def header(self, name):
        values = self.headers.get(name.lower())
        return values[0] if values else None

    def transports(self):
        out = []
        for value in self.headers.get('transport', []):
            for spec in value.split(','):
                out.append(parse_transport(spec))
        return out

    def session(self):
        value = self.header('session')
        return value.split(';')[0].strip() if value else None


def parse_transport(spec):
    params = {}
    parts = [p.strip() for p in spec.split(';')]
    params['_proto'] = parts[0].upper() if parts else ''
    for part in parts[1:]:
        if '=' in part:
            k, v = part.split('=', 1)
            params[k.strip().lower()] = v.strip()
        elif part:
            params[part.lower()] = True
    return params


def transport_client_ports(params):
    """Puertos UDP a abrir para un Transport, o [] si no aplica."""
    proto = params.get('_proto', '')
    if '/TCP' in proto or 'interleaved' in params or 'multicast' in params:
        return []
    value = params.get('client_port')
    if not value or value is True:
        return []
    try:
        lo, hi = parse_port_range(value)
    except ValueError:
        return []
    if hi - lo > 1:                     # RTP+RTCP son dos puertos consecutivos
        hi = lo + 1
    return list(range(lo, hi + 1))


class RtspStreamParser:
    """Parser incremental: tolera mensajes partidos, varios mensajes por
    segmento, cuerpos (Content-Length) y tramas interleaved binarias ($)."""

    def __init__(self):
        self.buf = bytearray()
        self.skip = 0
        self.broken = False

    def feed(self, data):
        if self.broken:
            return []
        self.buf += data
        out = []
        while True:
            if self.skip:
                n = min(self.skip, len(self.buf))
                del self.buf[:n]
                self.skip -= n
                if self.skip:
                    break
            if not self.buf:
                break
            if self.buf[0:1] == b'$':
                if len(self.buf) < 4:
                    break
                self.skip = 4 + int.from_bytes(self.buf[2:4], 'big')
                continue
            if self.buf[0:1] in (b'\r', b'\n'):
                del self.buf[:1]
                continue
            end = self.buf.find(b'\r\n\r\n')
            sep = 4
            alt = self.buf.find(b'\n\n')
            if alt != -1 and (end == -1 or alt < end):
                end, sep = alt, 2
            if end == -1:
                if len(self.buf) > MAX_HEADER:
                    Log.warn('cabecera RTSP demasiado grande; se deja de inspeccionar esta conexión')
                    self.broken = True
                    self.buf = bytearray()
                break
            head = bytes(self.buf[:end]).decode('latin-1')
            del self.buf[:end + sep]
            req = self._parse_head(head)
            if req is not None:
                out.append(req)
                length = req.header('content-length')
                if length and length.strip().isdigit():
                    self.skip = int(length.strip())
        return out

    @staticmethod
    def _parse_head(head):
        lines = head.replace('\r\n', '\n').split('\n')
        first = lines[0].strip().split()
        if len(first) < 3 or not first[-1].upper().startswith('RTSP/'):
            return None
        headers = {}
        for line in lines[1:]:
            if ':' not in line:
                continue
            name, value = line.split(':', 1)
            headers.setdefault(name.strip().lower(), []).append(value.strip())
        return RtspRequest(first[0].upper(), headers)


# --------------------------------------------------------------------------
# pf
# --------------------------------------------------------------------------

class PfRunner:
    def __init__(self, dry_run=False):
        self.dry_run = dry_run
        self.loaded = {}

    def run(self, args, stdin=None):
        if self.dry_run:
            Log.debug('pfctl %s' % ' '.join(args))
            return ''
        proc = subprocess.run([PFCTL] + args, input=stdin, capture_output=True, text=True)
        if proc.returncode != 0:
            Log.error('pfctl %s falló: %s' % (' '.join(args), proc.stderr.strip()))
        return proc.stdout

    def load(self, anchor, rules):
        self.loaded[anchor] = rules
        self.run(['-a', anchor, '-f', '-'], stdin=rules)

    def flush(self, anchor):
        # nunca "-F all": vaciaría también la tabla de estados global
        self.run(['-a', anchor, '-F', 'rules'])
        self.run(['-a', anchor, '-F', 'nat'])
        self.loaded.pop(anchor, None)

    def sub_anchors(self, anchor):
        out = self.run(['-a', anchor, '-s', 'Anchors'])
        return [line.strip() for line in out.splitlines() if line.strip()]

    def kill_label(self, label):
        self.run(['-k', 'label', '-k', label])

    def flush_all(self):
        for sub in self.sub_anchors(ANCHOR):
            self.flush(sub)
        self.flush(ANCHOR)
        self.kill_label('RTSPHELPER')


def label_for(client_ip, port):
    return 'RTSPHELPER %s %d' % (client_ip, port)


def render_host_anchor(bindings, interface):
    lines = []
    for b in bindings:
        lines.append('rdr on ! %s inet proto tcp from any to %s port %d tag %s -> 127.0.0.1 port %d'
                     % (interface, b['ip'], b['port'], PF_TAG, b['local_port']))
    return '\n'.join(lines) + '\n'


def render_main_anchor(groups, bindings, forwards, cfg):
    """groups: [(idx, network, port)]; forwards: {udp_port: (client_ip, src_net)}"""
    iface = cfg.interface
    out = []
    for idx, network, port in groups:
        out.append('rdr-anchor "h%d" inet proto tcp from any to %s port %d' % (idx, network, port))
    for port, (client_ip, src) in sorted(forwards.items()):
        out.append('rdr on %s inet proto udp from %s to any port %d -> %s'
                   % (iface, src, port, client_ip))
    # filtrado (este ancla se engancha al principio de las reglas: placement head).
    # Las conexiones redirigidas al proxy llevan la etiqueta PF_TAG, así el
    # número de reglas no depende del número de servidores.
    if bindings:
        nets = '{ %s }' % ' '.join(sorted({str(n) for n, _ in cfg.permissions}))
        out.append('block in quick on %s tagged %s' % (iface, PF_TAG))
        out.append('pass in quick inet proto tcp from %s to 127.0.0.1 tagged %s keep state'
                   % (nets, PF_TAG))
        out.append('block in quick tagged %s' % PF_TAG)
    for port, (client_ip, src) in sorted(forwards.items()):
        out.append('pass in quick on %s inet proto udp from %s to %s port %d keep state label "%s"'
                   % (iface, src, client_ip, port, label_for(client_ip, port)))
    return '\n'.join(out) + '\n'


# --------------------------------------------------------------------------
# proxy
# --------------------------------------------------------------------------

class Session:
    """Una conexión RTSP cliente <-> servidor."""

    def __init__(self, engine, client_sock, client_addr, binding):
        self.engine = engine
        self.client = client_sock
        self.client_addr = client_addr
        self.binding = binding
        self.server = None
        self.connected = False
        self.connect_deadline = time.monotonic() + CONNECT_TIMEOUT
        self.to_server = bytearray()
        self.to_client = bytearray()
        self.parser = RtspStreamParser()
        self.ports = set()
        self.closed = False
        self.reg = {}
        self.started = time.time()

    @property
    def client_ip(self):
        return self.client_addr[0]

    def describe(self):
        return '%s:%d -> %s:%d' % (self.client_addr[0], self.client_addr[1],
                                   self.binding['ip'], self.binding['port'])

    def start(self):
        self.client.setblocking(False)
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setblocking(False)
        err = self.server.connect_ex((self.binding['ip'], self.binding['port']))
        if err not in (0, errno.EINPROGRESS, errno.EWOULDBLOCK):
            Log.warn('%s: no se puede conectar al servidor: %s' % (self.describe(), os.strerror(err)))
            self.close()
            return
        self._set(self.server, selectors.EVENT_WRITE, 'server')
        self._set(self.client, selectors.EVENT_READ, 'client')

    def _set(self, sock, ev, role):
        """Registra/modifica/elimina el socket en el selector según la máscara."""
        current = self.reg.get(sock)
        if ev == 0:
            if current is not None:
                self.engine.sel.unregister(sock)
                del self.reg[sock]
        elif current is None:
            self.engine.sel.register(sock, ev, (role, self))
            self.reg[sock] = ev
        elif current != ev:
            self.engine.sel.modify(sock, ev, (role, self))
            self.reg[sock] = ev

    def update_events(self):
        if self.closed:
            return
        if self.connected:
            ev = 0
            if len(self.to_client) < MAX_PENDING:
                ev |= selectors.EVENT_READ
            if self.to_server:
                ev |= selectors.EVENT_WRITE
            self._set(self.server, ev, 'server')
        ev = 0
        if len(self.to_server) < MAX_PENDING:
            ev |= selectors.EVENT_READ
        if self.to_client:
            ev |= selectors.EVENT_WRITE
        self._set(self.client, ev, 'client')

    def on_event(self, role, mask):
        if self.closed:
            return
        try:
            if role == 'server' and not self.connected:
                if mask & selectors.EVENT_WRITE:
                    err = self.server.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    if err:
                        Log.warn('%s: conexión al servidor fallida: %s' % (self.describe(), os.strerror(err)))
                        self.close()
                        return
                    self.connected = True
                    Log.debug('%s: conectado' % self.describe())
                self.update_events()
                return
            src, dst, outbuf = (self.client, self.server, self.to_server) if role == 'client' \
                else (self.server, self.client, self.to_client)
            if mask & selectors.EVENT_READ:
                data = src.recv(BUF_SIZE)
                if not data:
                    self.close()
                    return
                if role == 'client':
                    self.inspect(data)
                outbuf += data
            self.flush()
            self.update_events()
        except (ConnectionError, OSError) as exc:
            if exc.errno not in (errno.EAGAIN, errno.EWOULDBLOCK):
                Log.debug('%s: %s' % (self.describe(), exc))
                self.close()

    def flush(self):
        if self.connected and self.to_server:
            n = self._send(self.server, self.to_server)
            del self.to_server[:n]
        if self.to_client:
            n = self._send(self.client, self.to_client)
            del self.to_client[:n]

    @staticmethod
    def _send(sock, buf):
        try:
            return sock.send(buf)
        except (BlockingIOError, InterruptedError):
            return 0

    def inspect(self, data):
        for req in self.parser.feed(data):
            Log.debug('%s: %s' % (self.describe(), req.method))
            if req.method == 'SETUP':
                added = False
                for params in req.transports():
                    for port in transport_client_ports(params):
                        if port in self.ports:
                            continue
                        if not self.engine.cfg.allowed_port(self.client_ip, port):
                            Log.warn('%s: puerto %d no permitido para %s'
                                     % (self.describe(), port, self.client_ip))
                            continue
                        if self.engine.claim_port(self, port):
                            self.ports.add(port)
                            added = True
                    # sólo la primera especificación de transporte que encaje
                    if added:
                        break
                if added:
                    self.engine.apply_rules()
            elif req.method == 'TEARDOWN':
                self.release_ports()

    def release_ports(self):
        if self.ports:
            self.engine.release_ports(self, self.ports)
            self.ports = set()

    def check_timeout(self, now):
        if not self.connected and not self.closed and now > self.connect_deadline:
            Log.warn('%s: tiempo de conexión agotado' % self.describe())
            self.close()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.release_ports()
        for sock in list(self.reg):
            try:
                self.engine.sel.unregister(sock)
            except (KeyError, ValueError):
                pass
        self.reg = {}
        for sock in (self.client, self.server):
            if sock is None:
                continue
            try:
                sock.close()
            except OSError:
                pass
        self.engine.sessions.discard(self)
        self.engine.write_state()
        Log.debug('%s: cerrada' % self.describe())


class Engine:
    def __init__(self, cfg, pf, state_file=STATE_FILE):
        self.cfg = cfg
        self.pf = pf
        self.state_file = state_file
        self.sel = selectors.DefaultSelector()
        self.bindings = []
        self.groups = []
        self.listeners = {}
        self.sessions = set()
        self.forwards = {}        # puerto udp -> (session, src)
        self.running = True

    # -- arranque ---------------------------------------------------------
    def setup(self):
        raise_fd_limit()
        self.pf.flush_all()
        expanded = expand_hosts(self.cfg.hosts, self.cfg.max_hosts)
        seen = set()
        for idx, network, ip, port in expanded:
            if (ip, port) in seen:
                continue
            seen.add((ip, port))
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('127.0.0.1', 0))
            sock.listen(64)
            sock.setblocking(False)
            binding = {'group': idx, 'network': network, 'ip': ip, 'port': port,
                       'local_port': sock.getsockname()[1]}
            self.bindings.append(binding)
            self.listeners[sock] = binding
            self.sel.register(sock, selectors.EVENT_READ, ('listen', binding))
        groups = {}
        for b in self.bindings:
            groups.setdefault(b['group'], (b['group'], b['network'], b['port']))
        self.groups = sorted(groups.values(), key=lambda g: g[0])
        for idx, network, port in self.groups:
            self.pf.load('%s/h%d' % (ANCHOR, idx), render_host_anchor(
                [b for b in self.bindings if b['group'] == idx], self.cfg.interface))
        self.apply_rules()
        Log.info('iniciado: %d hosts en %d entradas, interfaz %s, %d permisos'
                 % (len(self.bindings), len(self.groups), self.cfg.interface,
                    len(self.cfg.permissions)))
        if self.cfg.default_permissions:
            Log.info('sin permisos configurados: se admiten clientes con IP privada (puertos 1024-65535)')

    def apply_rules(self):
        fw = {port: (sess.client_ip, src) for port, (sess, src) in self.forwards.items()}
        self.pf.load(ANCHOR, render_main_anchor(self.groups, self.bindings, fw, self.cfg))
        self.write_state()

    # -- aperturas ---------------------------------------------------------
    def rtp_source(self, session):
        if self.cfg.rtp_source == 'any':
            return 'any'
        return str(session.binding['network'])

    def claim_port(self, session, port):
        owner = self.forwards.get(port)
        if owner is not None and owner[0] is not session:
            if owner[0].client_ip == session.client_ip:
                # mismo cliente con una conexión nueva: se reasigna
                owner[0].ports.discard(port)
            else:
                Log.warn('puerto UDP %d ya asignado a %s; %s no puede usarlo'
                         % (port, owner[0].client_ip, session.client_ip))
                return False
        self.forwards[port] = (session, self.rtp_source(session))
        Log.info('apertura UDP %d -> %s (%s)' % (port, session.client_ip, session.describe()))
        return True

    def release_ports(self, session, ports):
        changed = []
        for port in ports:
            owner = self.forwards.get(port)
            if owner is not None and owner[0] is session:
                del self.forwards[port]
                changed.append(port)
        if changed:
            Log.info('cierre UDP %s -> %s' % (','.join(str(p) for p in sorted(changed)),
                                              session.client_ip))
            self.apply_rules()
            for port in changed:
                self.pf.kill_label(label_for(session.client_ip, port))

    # -- estado --------------------------------------------------------------
    def write_state(self):
        if not self.state_file:
            return
        data = {
            'pid': os.getpid(),
            'interface': self.cfg.interface,
            'hosts': len(self.bindings),
            'sessions': [{
                'client': '%s:%d' % s.client_addr,
                'server': '%s:%d' % (s.binding['ip'], s.binding['port']),
                'ports': sorted(s.ports),
                'since': int(s.started),
            } for s in self.sessions],
        }
        tmp = self.state_file + '.tmp'
        try:
            with open(tmp, 'w') as fh:
                json.dump(data, fh)
            os.replace(tmp, self.state_file)
        except OSError as exc:
            Log.debug('no se pudo escribir el estado: %s' % exc)

    # -- bucle -------------------------------------------------------------
    def accept(self, sock, binding):
        while True:
            try:
                client, addr = sock.accept()
            except (BlockingIOError, InterruptedError):
                return
            except OSError as exc:
                Log.warn('accept: %s' % exc)
                return
            if not self.cfg.allowed_client(addr[0]):
                Log.warn('cliente %s no permitido (destino %s:%d)' % (addr[0], binding['ip'], binding['port']))
                client.close()
                continue
            session = Session(self, client, addr, binding)
            self.sessions.add(session)
            session.start()
            Log.debug('%s: nueva conexión' % session.describe())

    def run_once(self, timeout=1.0):
        for key, mask in self.sel.select(timeout):
            role, obj = key.data
            if role == 'listen':
                self.accept(key.fileobj, obj)
            else:
                obj.on_event(role, mask)
        now = time.monotonic()
        for s in list(self.sessions):
            s.check_timeout(now)

    def run(self):
        while self.running:
            self.run_once()

    def shutdown(self):
        for s in list(self.sessions):
            s.close()
        for sock in list(self.listeners):
            try:
                self.sel.unregister(sock)
            except (KeyError, ValueError):
                pass
            sock.close()
        self.pf.flush_all()
        if self.state_file:
            try:
                os.unlink(self.state_file)
            except OSError:
                pass


def raise_fd_limit():
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if hard == resource.RLIM_INFINITY or hard > soft:
        try:
            resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))
        except (ValueError, OSError):
            pass


def main():
    parser = argparse.ArgumentParser(description='RTSP Helper para OPNsense')
    parser.add_argument('-c', '--config', default=CONFIG_FILE)
    parser.add_argument('-n', '--dry-run', action='store_true', help='no ejecutar pfctl')
    parser.add_argument('-f', '--foreground', action='store_true', help='registrar en stderr')
    parser.add_argument('--flush', action='store_true', help='vaciar el ancla de pf y salir')
    parser.add_argument('--check', action='store_true', help='validar la configuración y salir')
    args = parser.parse_args()

    syslog.openlog('rtsphelper', syslog.LOG_PID, syslog.LOG_DAEMON)
    Log.to_stderr = args.foreground
    pf = PfRunner(dry_run=args.dry_run)
    if args.flush:
        pf.flush_all()
        return 0

    try:
        cfg = Config.load(args.config)
    except (OSError, configparser.Error) as exc:
        Log.error('no se puede leer %s: %s' % (args.config, exc))
        return 1
    Log.debug_enabled = cfg.debug or args.dry_run
    if not cfg.interface:
        Log.error('no hay interfaz configurada; abortando')
        return 1
    if not cfg.hosts:
        Log.error('no hay servidores RTSP configurados; abortando')
        return 1
    if args.check:
        return 0

    engine = Engine(cfg, pf)

    def stop(signum, frame):
        engine.running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)

    try:
        engine.setup()
        engine.run()
    finally:
        engine.shutdown()
        Log.info('detenido')
    return 0


if __name__ == '__main__':
    sys.exit(main())
