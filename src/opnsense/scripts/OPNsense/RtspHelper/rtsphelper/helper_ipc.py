"""Transporte proxy (sin root) ⇄ ayudante pf (root) por socket unix.

Protocolo: una línea JSON por petición, p. ej.
  {"op": "sync", "pinholes": [{"server_ip": "...", "deco_ip": "...", "port": 5000}]}
y una línea JSON de respuesta: {"ok": true} o {"ok": false, "error": "..."}.
Cada petición sustituye por completo las aperturas del ancla.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os

from .pf_helper import HelperError

log = logging.getLogger("rtsphelper")

MAX_REQUEST = 128 * 1024


async def serve_helper(path, apply, group_gid=None, mode=0o660):
    """Servidor del ayudante. `apply(pinholes)` valida y carga; lanza HelperError."""

    async def handle(reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 5)
            if not line or len(line) > MAX_REQUEST:
                raise HelperError("petición vacía o demasiado grande")
            try:
                request = json.loads(line)
            except ValueError as exc:
                raise HelperError("JSON inválido") from exc
            if not isinstance(request, dict) or request.get("op") != "sync":
                raise HelperError("operación no soportada")
            pinholes = request.get("pinholes")
            if not isinstance(pinholes, list):
                raise HelperError("pinholes debe ser una lista")
            await asyncio.get_running_loop().run_in_executor(None, apply, pinholes)
            reply = {"ok": True}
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

    async def _send(self, pinholes) -> bool:
        reader, writer = await asyncio.open_unix_connection(self.path)
        try:
            writer.write(json.dumps({"op": "sync", "pinholes": pinholes}).encode() + b"\n")
            await writer.drain()
            reply = json.loads(await reader.readline())
        finally:
            writer.close()
        if not reply.get("ok"):
            log.error("el ayudante rechazó la sincronización: %s", reply.get("error"))
        return bool(reply.get("ok"))
