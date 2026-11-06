"""Proxy RTSP asíncrono.

pf redirige aquí todo el RTSP (TCP/554) de las LAN; el destino original lo da el
ayudante consultando la tabla de estados (o getsockname() si se usa divert-to).
No hay lista de servidores ni de decos: se detectan solos. Reenvía los bytes sin
modificarlos e interpreta SETUP/TEARDOWN para abrir y cerrar aperturas mínimas.
"""
from __future__ import annotations

import asyncio
import logging

from .policy import PinholeKey, PinholeTable
from .rtsp import RtspError, RtspParser, Transport, parse_transport

log = logging.getLogger("rtsphelper")

CONNECT_TIMEOUT = 5.0


class NullPf:
    """Sustituto sin ayudante (desarrollo)."""

    def sync(self, table: PinholeTable) -> None:
        log.info("pf sync (simulado): %d aperturas", len(table.active()))

    async def lookup(self, client_ip, client_port):
        return None


class Connection:
    def __init__(self, deco_ip: str, server_ip: str, table: PinholeTable, pf, allowed: bool = True) -> None:
        self.deco_ip, self.server_ip, self.table, self.pf = deco_ip, server_ip, table, pf
        self.allowed = allowed  # deco aprobado: si no, se reenvía pero no se abren puertos
        self.pending: dict[int, list[Transport]] = {}  # CSeq -> Transport de la petición
        self.req_parser, self.resp_parser = RtspParser(), RtspParser()
        self.broken = False

    def on_client_data(self, data: bytes) -> None:
        if self.broken:
            return
        try:
            for msg in self.req_parser.feed(data):
                if msg.session_id and msg.method != "TEARDOWN":
                    self.table.renew_session(msg.session_id)  # keepalive del deco
                if msg.method == "SETUP" and msg.cseq is not None and "transport" in msg.headers:
                    self.pending[msg.cseq] = parse_transport(msg.headers["transport"])
                elif msg.method == "TEARDOWN" and msg.session_id:
                    for key in self.table.remove_session(msg.session_id):
                        log.info("TEARDOWN cierra %s", key)
                    self.pf.sync(self.table)
        except RtspError as exc:
            self._give_up(exc)

    def on_server_data(self, data: bytes) -> None:
        if self.broken:
            return
        try:
            for msg in self.resp_parser.feed(data):
                if msg.is_request or msg.status != 200 or msg.cseq not in self.pending:
                    continue
                requested = self.pending.pop(msg.cseq)
                if not self.allowed:
                    log.info("deco %s pendiente de aprobar: SETUP sin aperturas", self.deco_ip)
                    continue
                answered = parse_transport(msg.headers.get("transport", ""))
                for spec in answered or requested:
                    # Puertos UDP del deco; origen: IP del servidor (o `source` si lo indica).
                    ports = spec.client_port or next(
                        (r.client_port for r in requested if r.client_port), None
                    )
                    if not ports:
                        continue
                    for port in range(ports[0], ports[1] + 1):
                        key = PinholeKey(spec.source or self.server_ip, self.deco_ip, port)
                        clash = self.table.conflict(key)
                        if clash:
                            log.warning("choque de puertos: %s ya usado por %s", key, clash.deco_ip)
                            continue
                        if self.table.touch(key, msg.session_id):
                            log.info("apertura %s", key)
                self.pf.sync(self.table)
        except RtspError as exc:
            self._give_up(exc)

    def _give_up(self, exc: Exception) -> None:
        # Se sigue reenviando, pero ya no se abren pinholes en esta conexión.
        self.broken = True
        log.warning("RTSP ilegible, sin nuevas aperturas en esta conexión: %s", exc)


async def _pipe(reader, writer, on_data) -> None:
    try:
        while data := await reader.read(65536):
            on_data(data)
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        writer.close()


async def handle(reader, writer, table: PinholeTable, pf, upstream=None, decos=None) -> None:
    # `upstream` solo se usa en pruebas.
    deco_ip, deco_port = writer.get_extra_info("peername")[:2]
    target = upstream or await pf.lookup(deco_ip, deco_port)
    if target is None:  # sin rdr encontrada: puede ser divert-to (destino = socket local)
        local = writer.get_extra_info("socket").getsockname()[:2]
        if local[0].startswith("127."):
            log.warning("sin destino original para %s:%s; se cierra", deco_ip, deco_port)
            writer.close()
            return
        target = local
    server_ip, server_port = target
    allowed = decos.seen(deco_ip) if decos else True
    try:
        up_reader, up_writer = await asyncio.wait_for(
            asyncio.open_connection(server_ip, server_port), CONNECT_TIMEOUT
        )
    except (OSError, asyncio.TimeoutError) as exc:
        log.warning("no se pudo conectar con %s:%s: %s", server_ip, server_port, exc)
        writer.close()
        return
    conn = Connection(deco_ip, server_ip, table, pf, allowed)
    await asyncio.gather(
        _pipe(reader, up_writer, conn.on_client_data),
        _pipe(up_reader, writer, conn.on_server_data),
    )


async def reaper(table: PinholeTable, pf, every: float = 5.0) -> None:
    while True:
        await asyncio.sleep(every)
        if table.expire():
            pf.sync(table)


async def serve(host: str, port: int, idle_timeout: float, pf=None, decos=None) -> None:
    table, pf = PinholeTable(idle_timeout), pf or NullPf()
    server = await asyncio.start_server(lambda r, w: handle(r, w, table, pf, decos=decos), host, port)
    log.info("escuchando en %s:%s", host, port)
    async with server:
        await asyncio.gather(server.serve_forever(), reaper(table, pf))
