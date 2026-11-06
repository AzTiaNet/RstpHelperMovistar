"""Ayudante mínimo con privilegios para pf (único componente que corre como root).

El proxy (sin root) solo pide "sincroniza estas aperturas". Este módulo valida
TODO lo recibido de forma estricta y genera reglas para un ancla dedicada; nunca
ejecuta nada derivado de datos de red sin validar.

PENDIENTE: transporte entre proxy y ayudante (socket unix 0660 con grupo propio)
y registro del ancla en OPNsense. De momento solo hay validación y render.
"""
from __future__ import annotations

import ipaddress
import re
import subprocess

ANCHOR = "rtsphelper"
_IFACE_RE = re.compile(r"^[a-z]{1,8}[0-9]{1,4}(\.[0-9]{1,4})?$")


class HelperError(ValueError):
    pass


def _ip(value: str) -> str:
    try:
        return str(ipaddress.IPv4Address(value))
    except ValueError as exc:
        raise HelperError(f"IP no válida: {value!r}") from exc


def render_rules(iface: str, pinholes: list[dict]) -> str:
    """Genera las reglas pf del ancla. `pinholes`: dicts server_ip, deco_ip, port."""
    if not _IFACE_RE.match(iface):
        raise HelperError(f"interfaz no válida: {iface!r}")
    lines = []
    for item in pinholes:
        port = int(item["port"])
        if not 1024 <= port <= 65535:
            raise HelperError(f"puerto fuera de rango: {port}")
        server, deco = _ip(item["server_ip"]), _ip(item["deco_ip"])
        lines.append(
            f"pass in quick on {iface} inet proto udp from {server} to {deco} port {port} keep state"
        )
    return "\n".join(lines) + ("\n" if lines else "")


def sync(iface: str, pinholes: list[dict], dry_run: bool = True) -> str:
    rules = render_rules(iface, pinholes)
    if not dry_run:
        subprocess.run(
            ["/sbin/pfctl", "-a", ANCHOR, "-f", "-"],
            input=rules.encode(), check=True, timeout=10,
        )
    return rules
