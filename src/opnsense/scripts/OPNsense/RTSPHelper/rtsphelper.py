#!/usr/local/bin/python3

# Copyright (C) 2026 AzTiaNet
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice,
#    this list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright
#    notice, this list of conditions and the following disclaimer in the
#    documentation and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED ``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES,
# INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY
# AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
# AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY,
# OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

"""
RTSP Helper for OPNsense.

Intercepts (through pf rdr rules) RTSP connections from LAN clients to the
configured servers, forwards them unchanged and reads the SETUP requests to
open, on demand, the UDP (RTP/RTCP) ports requested by the client. When the
RTSP session ends (TEARDOWN or connection close) the pinholes are removed.

Rewrite of the script from JGeek00/opnsense-rtsp-helper (originally written
by QuentinC). Issues fixed compared to the original:

  * select() with more than 1024 descriptors (/22 ranges or larger) crashed
    the process: selectors (kqueue on FreeBSD) and a raised RLIMIT_NOFILE.
  * Class attributes shared between proxy servers and a loop calling
    sleep(0.0001) that burned CPU: now a single event loop.
  * Blocking connect() to the server: a dead server froze everything.
  * send() without handling partial writes: data was lost.
  * line.decode() on binary data (interleaved RTP) raised and killed the
    daemon: parsing is now done on bytes / latin-1 with a buffer.
  * Headers split over several TCP segments were not detected.
  * Every SETUP replaced the ports of the previous one (audio + video =>
    only the last stream worked): ports now accumulate per session.
  * Permissions with a single port ("554") broke startup and ranges were
    compared as strings ("999" > "1024").
  * Without configured permissions no client was allowed (silently).
  * Empty lines in the configuration file broke startup.
  * Hundreds/thousands of rdr rules evaluated for every new connection:
    they now live in sub-anchors guarded by a single rule with the network.
  * Messages went to print() (/dev/null): they are now sent to syslog.

Automatic detection (optional): the RTSP servers are the networks that the
routing table sends through the video interface. A single rdr rule covers
them all and the original destination of each connection is read from pf
(DIOCNATLOOK), so the size of those networks does not matter.
"""

import argparse
import configparser
import errno
import fcntl
import ipaddress
import json
import os
import re
import resource
import selectors
import signal
import socket
import struct
import subprocess
import sys
import syslog
import time

CONFIG_FILE = '/usr/local/etc/rtsphelper/rtsphelper.conf'
STATE_FILE = '/var/run/rtsphelper.json'
ANCHOR = 'rtsphelper'
PF_TAG = 'RTSPHELPER'
PFCTL = '/sbin/pfctl'
NETSTAT = '/usr/bin/netstat'
PF_DEVICE = '/dev/pf'
# _IOWR('D', 23, struct pfioc_natlook) on FreeBSD (sizeof = 76)
DIOCNATLOOK = 0xC04C4417
PF_IN, PF_OUT = 1, 2
ROUTE_REFRESH = 60.0             # seconds between routing table checks

BUF_SIZE = 65536
MAX_PENDING = 1024 * 1024        # per direction, before reading stops
MAX_HEADER = 64 * 1024           # maximum size of an RTSP header
CONNECT_TIMEOUT = 10.0
DEFAULT_MAX_HOSTS = 4096
DEFAULT_PERMISSION_NETS = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')


# --------------------------------------------------------------------------
# helpers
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
    """'554' -> (554, 554); '1024-65535' -> (1024, 65535). ValueError when invalid."""
    text = str(text).strip()
    m = re.fullmatch(r'(\d{1,5})(?:\s*[-:]\s*(\d{1,5}))?', text)
    if not m:
        raise ValueError('invalid port range: %r' % text)
    lo = int(m.group(1))
    hi = int(m.group(2)) if m.group(2) else lo
    if lo > hi:
        lo, hi = hi, lo
    if lo < 1 or hi > 65535:
        raise ValueError('port out of range: %r' % text)
    return lo, hi


class Config:
    def __init__(self):
        self.interface = None
        self.max_hosts = DEFAULT_MAX_HOSTS
        self.rtp_source = 'server'
        self.debug = False
        self.auto_detect = False
        self.auto_port = 554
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
            cfg.auto_detect = g.getboolean('auto_detect', False)
            try:
                cfg.auto_port = parse_port_range(g.get('auto_port') or '554')[0]
            except ValueError as exc:
                Log.error('auto_port ignored: %s' % exc)
        if cp.has_section('hosts'):
            for key, value in cp['hosts'].items():
                try:
                    net, port = value.split()
                    network = ipaddress.IPv4Network(net, strict=False)
                    cfg.hosts.append((network, parse_port_range(port)[0]))
                except ValueError as exc:
                    Log.error('host %s ignored (%s): %s' % (key, value, exc))
        if cp.has_section('permissions'):
            for key, value in cp['permissions'].items():
                try:
                    parts = value.split()
                    network = ipaddress.IPv4Network(parts[0], strict=False)
                    ports = parse_port_range(parts[1] if len(parts) > 1 else '1024-65535')
                    cfg.permissions.append((network, ports))
                except (ValueError, IndexError) as exc:
                    Log.error('permission %s ignored (%s): %s' % (key, value, exc))
        if not cfg.permissions:
            # no explicit permissions: only clients with private addresses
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
    """Return [(group_index, network, ip, port)] honouring max_hosts."""
    result = []
    for idx, (network, port) in enumerate(hosts):
        if network.prefixlen == 32:
            addrs = [network.network_address]
        else:
            addrs = list(network.hosts()) if network.prefixlen < 31 else list(network)
        if len(result) + len(addrs) > max_hosts:
            Log.error('%s:%d ignored: it would exceed the maximum of %d hosts '
                      '(raise it in the settings)' % (network, port, max_hosts))
            continue
        for addr in addrs:
            result.append((idx, network, str(addr), port))
    return result


def parse_route_destination(dest, flags):
    """netstat destination ('172.26/16', '10.64.0.1', 'default') -> IPv4Network or None."""
    if dest == 'default':
        return None
    addr, _, mask = dest.partition('/')
    if '%' in addr or ':' in addr:
        return None
    octets = addr.split('.')
    if not mask:
        if 'H' not in flags and len(octets) != 4:
            # classful shorthand without a mask ("10.64"): unsupported
            return None
        mask = '32'
    octets += ['0'] * (4 - len(octets))
    try:
        return ipaddress.IPv4Network('%s/%s' % ('.'.join(octets[:4]), mask), strict=False)
    except ValueError:
        return None


def parse_routes(text, interface):
    """Networks that `netstat -rn -f inet` sends through a gateway on interface.

    Only gateway routes count: the subnet of the interface itself (where the
    gateway lives) and the default route are left out.
    """
    nets = []
    for line in text.splitlines():
        cols = line.split()
        if len(cols) < 4 or cols[0] in ('Destination', 'Routing', 'Internet:'):
            continue
        dest, _gw, flags, netif = cols[:4]
        if netif != interface or 'G' not in flags:
            continue
        net = parse_route_destination(dest, flags)
        if net is None or net.is_loopback or net.prefixlen == 0:
            continue
        if net not in nets:
            nets.append(net)
    return sorted(nets)


def detect_server_networks(interface):
    try:
        proc = subprocess.run([NETSTAT, '-rn', '-f', 'inet'], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        Log.error('cannot read the routing table: %s' % exc)
        return None
    if proc.returncode != 0:
        Log.error('cannot read the routing table: %s' % proc.stderr.strip())
        return None
    return parse_routes(proc.stdout, interface)


class NatLook:
    """Original destination of a connection redirected by pf (like squid)."""

    FMT = '16s16s16s16sHHHHBBB'

    def __init__(self, device=PF_DEVICE):
        self.device = device
        self.fd = None

    def lookup(self, client, local):
        if self.fd is None:
            self.fd = os.open(self.device, os.O_RDWR)
        last = None
        for direction in (PF_OUT, PF_IN):
            req = struct.pack(self.FMT, socket.inet_aton(client[0]) + b'\0' * 12,
                              socket.inet_aton(local[0]) + b'\0' * 12, b'', b'',
                              socket.htons(client[1]), socket.htons(local[1]), 0, 0,
                              socket.AF_INET, socket.IPPROTO_TCP, direction)
            req += b'\0' * (76 - len(req))
            try:
                res = fcntl.ioctl(self.fd, DIOCNATLOOK, req)
            except OSError as exc:
                last = exc
                continue
            fields = struct.unpack(self.FMT, res[:struct.calcsize(self.FMT)])
            return socket.inet_ntoa(fields[3][:4]), socket.ntohs(fields[7])
        raise last

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


# --------------------------------------------------------------------------
# RTSP parser (client -> server direction)
# --------------------------------------------------------------------------

class RtspRequest:
    def __init__(self, method, headers):
        self.method = method
        self.headers = headers   # lower case name -> [values]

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
    """UDP ports to open for a Transport, or [] when not applicable."""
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
    if hi - lo > 1:                     # RTP+RTCP are two consecutive ports
        hi = lo + 1
    return list(range(lo, hi + 1))


class RtspStreamParser:
    """Incremental parser: handles split messages, several messages per
    segment, bodies (Content-Length) and binary interleaved frames ($)."""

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
                    Log.warn('RTSP header too large; no longer inspecting this connection')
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
            Log.error('pfctl %s failed: %s' % (' '.join(args), proc.stderr.strip()))
        return proc.stdout

    def load(self, anchor, rules):
        self.loaded[anchor] = rules
        self.run(['-a', anchor, '-f', '-'], stdin=rules)

    def flush(self, anchor):
        # never "-F all": it would also flush the global state table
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


def render_main_anchor(groups, bindings, forwards, cfg, auto=None):
    """groups: [(idx, network, port)]; forwards: {udp_port: (client_ip, src_net)};
    auto: (networks, port, local_port) for detected servers, or None"""
    iface = cfg.interface
    out = []
    for idx, network, port in groups:
        out.append('rdr-anchor "h%d" inet proto tcp from any to %s port %d' % (idx, network, port))
    if auto and auto[0]:
        nets, port, local_port = auto
        out.append('rdr on ! %s inet proto tcp from any to { %s } port %d tag %s -> 127.0.0.1 port %d'
                   % (iface, ' '.join(str(n) for n in nets), port, PF_TAG, local_port))
    for port, (client_ip, src) in sorted(forwards.items()):
        out.append('rdr on %s inet proto udp from %s to any port %d -> %s'
                   % (iface, src, port, client_ip))
    # filtering (this anchor is hooked at the head of the ruleset).
    # Connections redirected to the proxy carry the PF_TAG tag, so the number
    # of rules does not depend on the number of servers.
    if bindings or (auto and auto[0]):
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
    """One client <-> server RTSP connection."""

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
            Log.warn('%s: cannot connect to server: %s' % (self.describe(), os.strerror(err)))
            self.close()
            return
        self._set(self.server, selectors.EVENT_WRITE, 'server')
        self._set(self.client, selectors.EVENT_READ, 'client')

    def _set(self, sock, ev, role):
        """Register/modify/unregister the socket in the selector for the mask."""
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
                        Log.warn('%s: connection to server failed: %s' % (self.describe(), os.strerror(err)))
                        self.close()
                        return
                    self.connected = True
                    Log.debug('%s: connected' % self.describe())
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
                            Log.warn('%s: port %d not allowed for %s'
                                     % (self.describe(), port, self.client_ip))
                            continue
                        if self.engine.claim_port(self, port):
                            self.ports.add(port)
                            added = True
                    # only the first matching transport specification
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
            Log.warn('%s: connection timed out' % self.describe())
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
        Log.debug('%s: closed' % self.describe())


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
        self.forwards = {}        # udp port -> (session, src)
        self.running = True
        self.natlook = NatLook()
        self.detect = detect_server_networks
        self.auto_nets = []
        self.auto_binding = None
        self.next_route_check = 0.0

    # -- startup ----------------------------------------------------------
    def setup(self):
        raise_fd_limit()
        self.pf.flush_all()
        # with automatic detection the configured server list is not used
        hosts = [] if self.cfg.auto_detect else self.cfg.hosts
        expanded = expand_hosts(hosts, self.cfg.max_hosts)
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
        if self.cfg.auto_detect:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('127.0.0.1', 0))
            sock.listen(128)
            sock.setblocking(False)
            self.auto_binding = {'auto': True, 'port': self.cfg.auto_port,
                                 'local_port': sock.getsockname()[1]}
            self.listeners[sock] = self.auto_binding
            self.sel.register(sock, selectors.EVENT_READ, ('listen', self.auto_binding))
            self.refresh_routes(force=True, apply=False)
        self.apply_rules()
        if self.cfg.auto_detect:
            Log.info('started: automatic server detection on interface %s, %d permissions'
                     % (self.cfg.interface, len(self.cfg.permissions)))
        else:
            Log.info('started: %d hosts in %d entries, interface %s, %d permissions'
                     % (len(self.bindings), len(self.groups), self.cfg.interface,
                        len(self.cfg.permissions)))
        if self.cfg.default_permissions:
            Log.info('no permissions configured: allowing clients with private addresses (ports 1024-65535)')

    def apply_rules(self):
        fw = {port: (sess.client_ip, src) for port, (sess, src) in self.forwards.items()}
        auto = None
        if self.auto_binding:
            auto = (self.auto_nets, self.auto_binding['port'], self.auto_binding['local_port'])
        self.pf.load(ANCHOR, render_main_anchor(self.groups, self.bindings, fw, self.cfg, auto))
        self.write_state()

    def refresh_routes(self, force=False, apply=True):
        """Re-read the routing table; True when the detected networks changed."""
        now = time.monotonic()
        if not self.auto_binding or (not force and now < self.next_route_check):
            return False
        self.next_route_check = now + ROUTE_REFRESH
        nets = self.detect(self.cfg.interface)
        if nets is None or nets == self.auto_nets:
            if force and not nets:
                Log.warn('automatic detection: no routes through %s; add a static route to the '
                         'RTSP servers (for Movistar 172.26.0.0/16 via the IPTV gateway)'
                         % self.cfg.interface)
            return False
        if nets:
            Log.info('RTSP servers detected through %s: %s'
                     % (self.cfg.interface, ', '.join(str(n) for n in nets)))
        else:
            Log.warn('automatic detection: no routes through %s anymore' % self.cfg.interface)
        self.auto_nets = nets
        if apply:
            self.apply_rules()
        return True

    # -- pinholes ---------------------------------------------------------
    def rtp_source(self, session):
        if self.cfg.rtp_source == 'any':
            return 'any'
        return str(session.binding.get('network') or 'any')

    def claim_port(self, session, port):
        owner = self.forwards.get(port)
        if owner is not None and owner[0] is not session:
            if owner[0].client_ip == session.client_ip:
                # same client on a new connection: reassign
                owner[0].ports.discard(port)
            else:
                Log.warn('UDP port %d already assigned to %s; %s cannot use it'
                         % (port, owner[0].client_ip, session.client_ip))
                return False
        self.forwards[port] = (session, self.rtp_source(session))
        Log.info('open UDP %d -> %s (%s)' % (port, session.client_ip, session.describe()))
        return True

    def release_ports(self, session, ports):
        changed = []
        for port in ports:
            owner = self.forwards.get(port)
            if owner is not None and owner[0] is session:
                del self.forwards[port]
                changed.append(port)
        if changed:
            ports = ','.join(str(p) for p in sorted(changed))
            Log.info('close UDP %s -> %s' % (ports, session.client_ip))
            self.apply_rules()
            for port in changed:
                self.pf.kill_label(label_for(session.client_ip, port))

    # -- state ----------------------------------------------------------------
    def write_state(self):
        if not self.state_file:
            return
        data = {
            'pid': os.getpid(),
            'interface': self.cfg.interface,
            'hosts': len(self.bindings),
            'detected': [str(n) for n in self.auto_nets] if self.auto_binding else None,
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
            Log.debug('cannot write state: %s' % exc)

    # -- loop ----------------------------------------------------------------
    def accept(self, sock, binding):
        while True:
            try:
                client, addr = sock.accept()
            except (BlockingIOError, InterruptedError):
                return
            except OSError as exc:
                Log.warn('accept: %s' % exc)
                return
            if binding.get('auto'):
                target = self.original_destination(client, addr)
                if target is None:
                    client.close()
                    continue
            else:
                target = binding
            if not self.cfg.allowed_client(addr[0]):
                Log.warn('client %s not allowed (destination %s:%d)' % (addr[0], target['ip'], target['port']))
                client.close()
                continue
            session = Session(self, client, addr, target)
            self.sessions.add(session)
            session.start()
            Log.debug('%s: new connection' % session.describe())

    def original_destination(self, client, addr):
        try:
            ip, port = self.natlook.lookup(addr, client.getsockname())
        except OSError as exc:
            Log.error('cannot find the original destination of %s:%d in pf: %s' % (addr[0], addr[1], exc))
            return None
        dest = ipaddress.IPv4Address(ip)
        network = next((n for n in self.auto_nets if dest in n), None)
        if network is None:
            Log.warn('%s:%d -> %s:%d is not a detected RTSP server; closed' % (addr[0], addr[1], ip, port))
            return None
        return {'ip': ip, 'port': port, 'network': network}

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
        self.refresh_routes()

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
        self.natlook.close()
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
    parser = argparse.ArgumentParser(description='RTSP Helper for OPNsense')
    parser.add_argument('-c', '--config', default=CONFIG_FILE)
    parser.add_argument('-n', '--dry-run', action='store_true', help='do not run pfctl')
    parser.add_argument('-f', '--foreground', action='store_true', help='log to stderr')
    parser.add_argument('--flush', action='store_true', help='flush the pf anchor and exit')
    parser.add_argument('--check', action='store_true', help='validate the configuration and exit')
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
        Log.error('cannot read %s: %s' % (args.config, exc))
        return 1
    Log.debug_enabled = cfg.debug or args.dry_run
    if not cfg.interface:
        Log.error('no interface configured; aborting')
        return 1
    if not cfg.hosts and not cfg.auto_detect:
        Log.error('no RTSP servers configured; aborting')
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
        Log.info('stopped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
