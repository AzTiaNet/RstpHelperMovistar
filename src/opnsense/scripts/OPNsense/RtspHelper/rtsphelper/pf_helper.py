"""Ayudante mínimo con privilegios para pf (único componente que corre como root).

Sin rutas configuradas:
- Intercepta el RTSP (TCP/554) que sale de las LAN de decos hacia la red privada
  de Movistar (172.16.0.0/12 por defecto) con una `rdr` hacia el proxy local; no
  hace falta lista de servidores. Nunca intercepta destinos de redes propias
  (cámaras, NVR...): esas quedan excluidas con `no rdr`.
- El destino original de cada conexión se averigua en la tabla de estados de pf
  (`lookup`), así que el proxy no necesita root.
- La interfaz IPTV y las redes LAN se detectan a partir de `ifconfig`.

Todo lo que llega del proxy se valida; interfaces y redes las decide el ayudante.
"""
from __future__ import annotations

import ipaddress
import re
import subprocess
from dataclasses import dataclass

ANCHOR = "rtsphelper"
MAX_PINHOLES = 512
RTSP_PORT = 554
IPTV_NET = ipaddress.IPv4Network("10.64.0.0/10")  # direccionamiento de la VLAN 2 de Movistar
_IFACE_RE = re.compile(r"^[a-z][a-z0-9_.]{0,15}$")  # em0, vtnet1_vlan2, vlan0.2, pppoe0


class HelperError(ValueError):
    pass


def parse_nets(value: str) -> list[ipaddress.IPv4Network]:
    try:
        return [ipaddress.IPv4Network(n.strip(), strict=False) for n in value.split(",") if n.strip()]
    except ValueError as exc:
        raise HelperError(f"red no válida: {value!r}") from exc


def _ip(value, nets=None) -> str:
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError as exc:
        raise HelperError(f"IP no válida: {value!r}") from exc
    if nets is not None and not any(addr in net for net in nets):
        raise HelperError(f"IP fuera de las redes permitidas: {addr}")
    return str(addr)


def _iface(name: str) -> str:
    if not _IFACE_RE.match(name or ""):
        raise HelperError(f"interfaz no válida: {name!r}")
    return name


# --- Detección de interfaces -------------------------------------------------

def parse_ifconfig(text: str) -> dict[str, list[ipaddress.IPv4Interface]]:
    """{'vtnet1.2': [IPv4Interface('10.64.1.2/10')], ...} a partir de `ifconfig`."""
    result: dict[str, list[ipaddress.IPv4Interface]] = {}
    current = None
    for line in text.splitlines():
        head = re.match(r"^([a-z0-9_.]+): flags=", line)
        if head:
            current = head.group(1)
            result.setdefault(current, [])
            continue
        inet = re.match(r"^\s+inet (\d+\.\d+\.\d+\.\d+) netmask (0x[0-9a-f]{8})", line)
        if inet and current:
            bits = bin(int(inet.group(2), 16)).count("1")
            result[current].append(ipaddress.IPv4Interface(f"{inet.group(1)}/{bits}"))
    return result


def detect_iptv_iface(ifaces) -> str | None:
    for name, addrs in ifaces.items():
        if any(a.ip in IPTV_NET for a in addrs):
            return name
    return None


def nets_of(ifaces, names) -> list[ipaddress.IPv4Network]:
    return [a.network for n in names for a in ifaces.get(n, [])]


def local_nets(ifaces, exclude=()) -> list[ipaddress.IPv4Network]:
    """Redes conectadas al router (sin loopback ni /32 de túneles y PPPoE)."""
    nets = {
        a.network for n, addrs in ifaces.items() if n not in exclude for a in addrs
        if a.network.prefixlen < 32 and not a.ip.is_loopback
    }
    return sorted(nets)


def _netlist(nets) -> str:
    return "{ " + ", ".join(str(ipaddress.IPv4Network(n)) for n in nets) + " }"


def read_ifconfig() -> dict:
    out = subprocess.run(["/sbin/ifconfig"], capture_output=True, text=True, timeout=10, check=True)
    return parse_ifconfig(out.stdout)


# --- Destino original (tabla de estados) --------------------------------------

_STATE_RE = re.compile(
    r"\btcp (\d+\.\d+\.\d+\.\d+):(\d+) \((\d+\.\d+\.\d+\.\d+):(\d+)\) <- (\d+\.\d+\.\d+\.\d+):(\d+)"
)


def parse_states(text: str, client_ip: str, client_port: int, proxy_port: int):
    """Busca el estado `127.0.0.1:proxy (orig:554) <- cliente` creado por la rdr.

    Formato de `pfctl -ss` en FreeBSD (PENDIENTE de confirmar en el equipo real):
      all tcp 127.0.0.1:8554 (172.26.85.9:554) <- 10.0.5.20:43935  ESTABLISHED:ESTABLISHED
    """
    for m in _STATE_RE.finditer(text):
        if (int(m.group(2)), m.group(5), int(m.group(6))) == (proxy_port, client_ip, client_port):
            return m.group(3), int(m.group(4))
    return None


def lookup(client_ip, client_port, proxy_port, run=None):
    client_ip, client_port = _ip(client_ip), int(client_port)
    if not 1 <= client_port <= 65535:
        raise HelperError("puerto de cliente no válido")
    run = run or (lambda: subprocess.run(
        ["/sbin/pfctl", "-ss"], capture_output=True, text=True, timeout=10, check=True
    ).stdout)
    return parse_states(run(), client_ip, client_port, proxy_port)


# --- Reglas del ancla ---------------------------------------------------------

@dataclass(frozen=True)
class Topology:
    iptv_if: str
    lan_ifs: tuple[str, ...]
    proxy_port: int
    server_nets: tuple
    deco_nets: tuple
    local_nets: tuple = ()  # redes de todas las interfaces propias (no se interceptan)


def render_rules(topo: Topology, pinholes: list[dict]) -> str:
    iptv = _iface(topo.iptv_if)
    lans = [_iface(i) for i in topo.lan_ifs]
    if not 1024 <= int(topo.proxy_port) <= 65535:
        raise HelperError("puerto del proxy no válido")
    if len(pinholes) > MAX_PINHOLES:
        raise HelperError(f"demasiadas aperturas: {len(pinholes)}")

    if not topo.server_nets:
        raise HelperError("sin redes de servidores RTSP")
    rdr, filt, seen = [], [], {}
    # 1) Interceptación genérica: RTSP de las LAN hacia la red de Movistar va al proxy,
    #    salvo destinos en redes propias (cámaras, etc.), que siguen directos.
    for lan in lans:
        if topo.local_nets:
            rdr.append(f"no rdr on {lan} inet proto tcp from any to {_netlist(topo.local_nets)} port {RTSP_PORT}")
        rdr.append(
            f"rdr on {lan} inet proto tcp from ({lan}:network) to {_netlist(topo.server_nets)} "
            f"port {RTSP_PORT} -> 127.0.0.1 port {topo.proxy_port}"
        )
        filt.append(
            f"pass in quick on {lan} inet proto tcp from ({lan}:network) "
            f"to 127.0.0.1 port {topo.proxy_port} keep state"
        )
    # 2) Aperturas: solo desde ese servidor, al puerto pedido, redirigido a ese deco.
    for item in pinholes:
        try:
            port, server, deco = int(item["port"]), item["server_ip"], item["deco_ip"]
        except (KeyError, TypeError, ValueError) as exc:
            raise HelperError("apertura mal formada") from exc
        if not 1024 <= port <= 65535:
            raise HelperError(f"puerto fuera de rango: {port}")
        server, deco = _ip(server, topo.server_nets), _ip(deco, topo.deco_nets)
        if seen.setdefault((server, port), deco) != deco:
            raise HelperError(f"choque: {server} puerto {port} ya asignado a {seen[(server, port)]}")
        rdr.append(f"rdr on {iptv} inet proto udp from {server} to any port {port} -> {deco}")
        filt.append(f"pass in quick on {iptv} inet proto udp from {server} to {deco} port {port} keep state")
    return "\n".join(rdr + filt) + "\n"


def sync(topo: Topology, pinholes, dry_run=True) -> str:
    rules = render_rules(topo, pinholes)
    if not dry_run:
        subprocess.run(["/sbin/pfctl", "-a", ANCHOR, "-f", "-"], input=rules.encode(), check=True, timeout=10)
    return rules
