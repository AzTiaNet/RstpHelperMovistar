"""Ayudante mínimo con privilegios para pf (único componente que corre como root).

El proxy (sin root) solo pide "sincroniza estas aperturas". Este módulo valida
TODO lo recibido de forma estricta y genera reglas para un ancla dedicada; nunca
ejecuta nada derivado de datos de red sin validar. La interfaz y las redes
permitidas las fija la configuración del ayudante, nunca el cliente.
"""
from __future__ import annotations

import ipaddress
import re
import subprocess

ANCHOR = "rtsphelper"
MAX_PINHOLES = 512
_IFACE_RE = re.compile(r"^[a-z]{1,8}[0-9]{1,4}(\.[0-9]{1,4})?$")


class HelperError(ValueError):
    pass


def parse_nets(value: str) -> list[ipaddress.IPv4Network]:
    try:
        return [ipaddress.IPv4Network(n.strip()) for n in value.split(",") if n.strip()]
    except ValueError as exc:
        raise HelperError(f"red no válida: {value!r}") from exc


def _ip(value, nets) -> str:
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError as exc:
        raise HelperError(f"IP no válida: {value!r}") from exc
    if nets is not None and not any(addr in net for net in nets):
        raise HelperError(f"IP fuera de las redes permitidas: {addr}")
    return str(addr)


def render_rules(iface, pinholes, server_nets=None, deco_nets=None) -> str:
    """Genera las reglas pf del ancla. `pinholes`: dicts server_ip, deco_ip, port."""
    if not _IFACE_RE.match(iface):
        raise HelperError(f"interfaz no válida: {iface!r}")
    if len(pinholes) > MAX_PINHOLES:
        raise HelperError(f"demasiadas aperturas: {len(pinholes)}")
    lines = []
    for item in pinholes:
        try:
            port = int(item["port"])
            server, deco = item["server_ip"], item["deco_ip"]
        except (KeyError, TypeError, ValueError) as exc:
            raise HelperError("apertura mal formada") from exc
        if not 1024 <= port <= 65535:
            raise HelperError(f"puerto fuera de rango: {port}")
        server, deco = _ip(server, server_nets), _ip(deco, deco_nets)
        lines.append(
            f"pass in quick on {iface} inet proto udp from {server} to {deco} port {port} keep state"
        )
    return "\n".join(lines) + ("\n" if lines else "")


def sync(iface, pinholes, server_nets=None, deco_nets=None, dry_run=True) -> str:
    rules = render_rules(iface, pinholes, server_nets, deco_nets)
    if not dry_run:
        subprocess.run(
            ["/sbin/pfctl", "-a", ANCHOR, "-f", "-"],
            input=rules.encode(), check=True, timeout=10,
        )
    return rules
