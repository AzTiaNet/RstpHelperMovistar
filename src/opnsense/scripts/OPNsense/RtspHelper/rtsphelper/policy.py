"""Tabla de aperturas mínimas (pinholes) con caducidad por inactividad."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class PinholeKey:
    """Una apertura: solo desde el servidor, solo hacia ese deco y ese puerto."""

    server_ip: str
    deco_ip: str
    port: int
    proto: str = "udp"


class PinholeTable:
    def __init__(self, idle_timeout: float, clock: Callable[[], float] = time.monotonic):
        self.idle_timeout = idle_timeout
        self._clock = clock
        self._expiry: dict[PinholeKey, float] = {}
        self._by_session: dict[str, set[PinholeKey]] = {}

    def conflict(self, key: PinholeKey) -> PinholeKey | None:
        """Otra apertura del mismo servidor y puerto hacia OTRO deco (choque de puertos)."""
        for other in self._expiry:
            if (other.server_ip, other.port, other.proto) == (key.server_ip, key.port, key.proto) \
                    and other.deco_ip != key.deco_ip:
                return other
        return None

    def touch(self, key: PinholeKey, session: str | None = None) -> bool:
        """Crea o renueva la apertura. Devuelve True si es nueva."""
        is_new = key not in self._expiry
        self._expiry[key] = self._clock() + self.idle_timeout
        if session:
            self._by_session.setdefault(session, set()).add(key)
        return is_new

    def renew_session(self, session: str) -> int:
        """Keepalive de la sesión (GET_PARAMETER, OPTIONS...): renueva sus aperturas."""
        keys = [k for k in self._by_session.get(session, ()) if k in self._expiry]
        for key in keys:
            self._expiry[key] = self._clock() + self.idle_timeout
        return len(keys)

    def remove(self, key: PinholeKey) -> bool:
        for keys in self._by_session.values():
            keys.discard(key)
        return self._expiry.pop(key, None) is not None

    def remove_session(self, session: str) -> list[PinholeKey]:
        """TEARDOWN: cierra todas las aperturas de una sesión RTSP."""
        removed = []
        for key in self._by_session.pop(session, set()):
            if self._expiry.pop(key, None) is not None:
                removed.append(key)
        return removed

    def expire(self) -> list[PinholeKey]:
        now = self._clock()
        dead = [k for k, t in self._expiry.items() if t <= now]
        for key in dead:
            self.remove(key)
        return dead

    def active(self) -> list[tuple[PinholeKey, float]]:
        now = self._clock()
        return [(k, max(0.0, t - now)) for k, t in sorted(self._expiry.items(), key=lambda i: i[1])]
