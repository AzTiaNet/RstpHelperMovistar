"""Registro de decos detectados automáticamente.

Un deco se detecta cuando abre una conexión RTSP (interceptada por pf). Modos:
- "pending" (por defecto): se anota como pendiente; el RTSP se reenvía, pero no
  se abren puertos hasta que se apruebe con un clic (queda fijado por MAC e IP).
- "auto": se aprueba solo si llega por una de las interfaces elegidas.

El estado se vuelca a JSON para la interfaz web (lista de decos y aprobación).
PENDIENTE: resolver MAC/hostname/opción 60 desde ARP y los leases DHCP.
"""
from __future__ import annotations

import ipaddress
import json
import os
import time
from dataclasses import asdict, dataclass, field


@dataclass
class Deco:
    ip: str
    mac: str = ""
    approved: bool = False
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)


class DecoRegistry:
    def __init__(self, mode="pending", approved=None, state_path=None, mac_of=None, auto_nets=()):
        """`approved`: {ip: mac} aprobados en la config. `mac_of(ip)` → MAC o ''.
        `auto_nets`: redes de las interfaces con modo automático."""
        self.mode = mode
        self.auto_nets = [ipaddress.IPv4Network(n) for n in auto_nets]
        self.state_path = state_path
        self.mac_of = mac_of or (lambda ip: "")
        self.decos: dict[str, Deco] = {
            ip: Deco(ip, mac, approved=True) for ip, mac in (approved or {}).items()
        }

    def seen(self, ip: str) -> bool:
        """Anota el deco y devuelve si se le pueden abrir puertos."""
        auto_ok = any(ipaddress.IPv4Address(ip) in n for n in self.auto_nets)
        deco = self.decos.get(ip)
        mac = self.mac_of(ip)
        if deco is None:
            deco = self.decos[ip] = Deco(ip, mac, approved=self.mode == "auto" and auto_ok)
        elif deco.approved and deco.mac and mac and deco.mac.lower() != mac.lower():
            # La IP la tiene ahora otro equipo: no heredar la aprobación.
            self.decos[ip] = deco = Deco(ip, mac)
        deco.last_seen = time.time()
        self._dump()
        return deco.approved

    def _dump(self) -> None:
        if not self.state_path:
            return
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as handle:
            json.dump([asdict(d) for d in self.decos.values()], handle)
        os.replace(tmp, self.state_path)
