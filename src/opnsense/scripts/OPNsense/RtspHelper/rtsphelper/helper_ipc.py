"""Transporte proxy (sin root) ⇄ ayudante pf (root) por socket unix.

Protocolo: una línea JSON por petición y una de respuesta.
  {"op": "sync", "pinholes": [{"server_ip": "...", "deco_ip": "...", "port": 5000}]}
      -> {"ok": true}   (sustituye por completo las aperturas del ancla)
  {"op": "lookup", "client_ip": "10.0.5.20", "client_port": 43935}
      -> {"ok": true, "dst": ["172.26.85.9", 554]}   (destino original; null si no hay)
Errores: {"ok": false, "error": "..."}.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os

from .pf_helper import HelperError

log = logging.getLogger("rtsphelper")

MAX_REQUEST = 128 * 1024


async def serve_helper(path, apply, lookup=None, group_gid=None, mode=0o660):
    """Servidor del ayudante. `apply(pinholes)` valida y carga; `lookup(ip, port)`
    devuelve el destino original. Ambos lanzan HelperError si algo no es válido."""

    async def handle(reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 5)
            if not line or len(line) > MAX_REQUEST:
                raise HelperError("petición vacía o demasiado grande")
            try:
                request = json.loads(line)
            except ValueError as exc:
                raise HelperError("JSON inválido") from exc
            op = request.get("op") if isinstance(request, dict) else None
            loop = asyncio.get_running_loop()
            if op == "sync":
                pinholes = request.get("pinholes")
                if not isinstance(pinholes, list):
                    raise HelperError("pinholes debe ser una lista")
                await loop.run_in_executor(None, apply, pinholes)
                reply = {"ok": True}
            elif op == "lookup" and lookup is not None:
                try:
                    ip, port = str(request["client_ip"]), int(request["client_port"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise HelperError("lookup mal formado") from exc
                dst = await loop.run_in_executor(None, lookup, ip, port)
                reply = {"ok": True, "dst": list(dst) if dst else None}
            else:
                raise HelperError("operación no soportada")
        except (HelperError, asyncio.TimeoutError) as exc:
            log.warning("ayudante rechaza petición: %s", exc or "timeout")
            reply = {"ok": False, "error": str(exc) or "timeout"}
        except Exception:  # pfctl falló u otro error: no tumbar el servidor
            log.exception("error aplicando reglas")
            reply = {"ok": False, "error": "error interno"}
        writer.write(json.dumps(reply).encode() + b"\n")
        await writer.drain()
        writer.close()

    if os.path.exists(path):
        os.unlink(path)
    server = await asyncio.start_unix_server(handle, path)
    os.chmod(path, mode)
    if group_gid is not None:
        os.chown(path, 0 if os.geteuid() == 0 else -1, group_gid)
    return server


class HelperPf:
    """Cliente usado por el proxy: sustituye a NullPf. Fusiona envíos seguidos."""

    def __init__(self, path, timeout=3.0):
        self.path, self.timeout = path, timeout
        self.last_ok: bool | None = None
        self._latest: list[dict] | None = None
        self._task: asyncio.Task | None = None

    def sync(self, table) -> None:
        self._latest = [
            {"server_ip": k.server_ip, "deco_ip": k.deco_ip, "port": k.port} for k, _ in table.active()
        ]
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def flush(self) -> None:
        if self._task:
            await self._task

    async def _run(self) -> None:
        while self._latest is not None:
            payload, self._latest = self._latest, None
            try:
                self.last_ok = await asyncio.wait_for(self._send(payload), self.timeout)
            except (OSError, asyncio.TimeoutError, ValueError) as exc:
                self.last_ok = False
                log.error("no se pudo hablar con el ayudante pf: %s", exc)

    async def lookup(self, client_ip, client_port):
        """Destino original (ip, puerto) de una conexión interceptada, o None."""
        try:
            reply = await asyncio.wait_for(
                self._request({"op": "lookup", "client_ip": client_ip, "client_port": client_port}),
                self.timeout,
            )
        except (OSError, asyncio.TimeoutError, ValueError) as exc:
            log.error("lookup al ayudante falló: %s", exc)
            return None
        dst = reply.get("dst") if reply.get("ok") else None
        return (dst[0], int(dst[1])) if dst else None

    async def _request(self, payload) -> dict:
        reader, writer = await asyncio.open_unix_connection(self.path)
        try:
            writer.write(json.dumps(payload).encode() + b"\n")
            await writer.drain()
            return json.loads(await reader.readline())
        finally:
            writer.close()

    async def _send(self, pinholes) -> bool:
        reply = await self._request({"op": "sync", "pinholes": pinholes})
        if not reply.get("ok"):
            log.error("el ayudante rechazó la sincronización: %s", reply.get("error"))
        return bool(reply.get("ok"))
