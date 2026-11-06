"""Parser RTSP incremental (peticiones y respuestas) para RTSP Helper Movistar.

Diseñado para corregir los fallos del plugin original:
- Nunca falla por decodificación: las cabeceras se leen como latin-1.
- Soporta mensajes partidos en varios paquetes TCP (buffer interno).
- Soporta varios mensajes en un mismo paquete.
- Descarta tramas interleaved binarias ('$' + canal + longitud).
- Límites de tamaño para no consumir memoria con datos hostiles.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_HEAD = 16 * 1024
MAX_BODY = 64 * 1024

_RESPONSE_RE = re.compile(r"^RTSP/\d\.\d (\d{3})(?: (.*))?$")
_REQUEST_RE = re.compile(r"^([A-Z_]+) (\S+) RTSP/\d\.\d$")


class RtspError(ValueError):
    """Mensaje RTSP mal formado o fuera de límites."""


@dataclass
class RtspMessage:
    start_line: str
    headers: dict[str, str]
    body: bytes = b""
    is_request: bool = True
    method: str = ""
    uri: str = ""
    status: int = 0
    reason: str = ""

    @property
    def cseq(self) -> int | None:
        value = self.headers.get("cseq", "").strip()
        return int(value) if value.isdigit() else None

    @property
    def session_id(self) -> str | None:
        value = self.headers.get("session")
        return value.split(";")[0].strip() if value else None


@dataclass
class Transport:
    protocol: str = ""
    client_port: tuple[int, int] | None = None
    server_port: tuple[int, int] | None = None
    source: str | None = None
    destination: str | None = None
    interleaved: tuple[int, int] | None = None
    params: dict[str, str] = field(default_factory=dict)


_SKIP = object()


class RtspParser:
    """Alimentar con `feed()`; devuelve los mensajes completos disponibles."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> list[RtspMessage]:
        self._buf += data
        messages: list[RtspMessage] = []
        while True:
            item = self._next()
            if item is None:
                break
            if item is _SKIP:
                continue
            messages.append(item)  # type: ignore[arg-type]
        return messages

    def _next(self):
        buf = self._buf
        while buf[:2] == b"\r\n":  # tolerar CRLF sueltos entre mensajes
            del buf[:2]
        if not buf:
            return None
        if buf[0] == 0x24:  # '$' -> trama interleaved binaria
            if len(buf) < 4:
                return None
            size = int.from_bytes(buf[2:4], "big")
            if len(buf) < 4 + size:
                return None
            del buf[: 4 + size]
            return _SKIP
        end = buf.find(b"\r\n\r\n")
        if end < 0:
            if len(buf) > MAX_HEAD:
                raise RtspError("cabecera RTSP demasiado larga")
            return None
        if end > MAX_HEAD:
            raise RtspError("cabecera RTSP demasiado larga")
        lines = bytes(buf[:end]).decode("latin-1").split("\r\n")
        headers: dict[str, str] = {}
        for line in lines[1:]:
            name, sep, value = line.partition(":")
            if not sep:
                raise RtspError(f"cabecera sin ':' -> {line[:40]!r}")
            headers[name.strip().lower()] = value.strip()
        length = headers.get("content-length", "0")
        if not length.isdigit() or int(length) > MAX_BODY:
            raise RtspError("Content-Length inválido o excesivo")
        total = end + 4 + int(length)
        if len(buf) < total:
            return None
        body = bytes(buf[end + 4 : total])
        del buf[:total]
        return _build(lines[0], headers, body)


def _build(start: str, headers: dict[str, str], body: bytes) -> RtspMessage:
    match = _RESPONSE_RE.match(start)
    if match:
        return RtspMessage(
            start_line=start, headers=headers, body=body, is_request=False,
            status=int(match.group(1)), reason=match.group(2) or "",
        )
    match = _REQUEST_RE.match(start)
    if match:
        return RtspMessage(
            start_line=start, headers=headers, body=body, is_request=True,
            method=match.group(1), uri=match.group(2),
        )
    raise RtspError(f"línea inicial RTSP no válida: {start[:60]!r}")


def _ports(value: str) -> tuple[int, int]:
    first, _, second = value.partition("-")
    low = int(first)
    high = int(second) if second else low
    if not (0 <= low <= 65535 and 0 <= high <= 65535 and low <= high):
        raise RtspError(f"rango de puertos fuera de límites: {value}")
    return low, high


def parse_transport(value: str) -> list[Transport]:
    """Interpreta una cabecera Transport (puede traer varias alternativas)."""
    result: list[Transport] = []
    for alternative in value.split(","):
        parts = [p.strip() for p in alternative.split(";") if p.strip()]
        if not parts:
            continue
        spec = Transport(protocol=parts[0])
        for part in parts[1:]:
            key, _, val = part.partition("=")
            key = key.lower()
            try:
                if key == "client_port":
                    spec.client_port = _ports(val)
                elif key == "server_port":
                    spec.server_port = _ports(val)
                elif key == "interleaved":
                    spec.interleaved = _ports(val)
                elif key == "source":
                    spec.source = val
                elif key == "destination":
                    spec.destination = val
                else:
                    spec.params[key] = val
            except ValueError as exc:
                raise RtspError(f"Transport inválido: {part}") from exc
        result.append(spec)
    return result
