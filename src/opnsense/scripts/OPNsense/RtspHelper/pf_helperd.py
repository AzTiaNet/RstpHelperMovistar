#!/usr/local/bin/python3
"""Ayudante pf (root). Escucha en un socket unix y carga el ancla `rtsphelper`.

Por seguridad arranca en modo simulación (`apply = no`): solo registra en el
log las reglas que cargaría. Hay que activarlo explícitamente en la config.
"""
import asyncio
import configparser
import functools
import grp
import logging
import logging.handlers
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rtsphelper import pf_helper  # noqa: E402
from rtsphelper.helper_ipc import serve_helper  # noqa: E402

CONF = os.environ.get("RTSPHELPER_CONF", "/usr/local/etc/rtsphelper/rtsphelper.conf")
log = logging.getLogger("rtsphelper")


async def main() -> None:
    cfg = configparser.ConfigParser()
    cfg.read(CONF)
    section = cfg["helper"]
    handler = (
        logging.StreamHandler()
        if os.environ.get("RTSPHELPER_STDERR")
        else logging.handlers.SysLogHandler(address="/var/run/log", facility="daemon")
    )
    handler.setFormatter(logging.Formatter("rtsphelper-pf[%(process)d]: %(message)s"))
    log.addHandler(handler)
    log.setLevel("INFO")

    iface = section["iface"]
    server_nets = pf_helper.parse_nets(section.get("server_nets", "172.26.0.0/16"))
    deco_nets = pf_helper.parse_nets(section["deco_nets"])
    dry_run = not section.getboolean("apply", fallback=False)
    if dry_run:
        log.warning("modo simulación: no se cargará nada en pf (apply = no)")

    def apply(pinholes):
        rules = pf_helper.sync(iface, pinholes, server_nets, deco_nets, dry_run=dry_run)
        log.info("ancla %s: %d aperturas%s", pf_helper.ANCHOR, len(pinholes), " (simulado)" if dry_run else "")
        log.debug("reglas:\n%s", rules)

    gid = grp.getgrnam(section.get("group", "_rtsphelper")).gr_gid
    server = await serve_helper(section.get("socket", "/var/run/rtsphelper/helper.sock"), apply, gid)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
