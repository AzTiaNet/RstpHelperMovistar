#!/usr/local/bin/python3
"""Ayudante pf (root). Escucha en un socket unix, carga el ancla `rtsphelper`
y resuelve destinos originales en la tabla de estados.

Sin rutas: la interfaz IPTV se detecta por su dirección 10.64.0.0/10 y las redes
de decos son las de las interfaces LAN elegidas. Arranca en simulación
(`apply = no`): solo registra las reglas que cargaría.
"""
import asyncio
import configparser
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


def topology(cfg) -> pf_helper.Topology:
    section = cfg["helper"]
    ifaces = pf_helper.read_ifconfig()
    iptv = section.get("iptv_if", "auto").strip()
    if iptv in ("", "auto"):
        iptv = pf_helper.detect_iptv_iface(ifaces)
        if not iptv:
            raise SystemExit("no se encuentra la interfaz IPTV (10.64.0.0/10); indícala a mano")
        log.info("interfaz IPTV detectada: %s", iptv)
    lans = tuple(i.strip() for i in section.get("lan_ifs", "").split(",") if i.strip())
    if not lans:
        raise SystemExit("no hay interfaces de decos (LAN) configuradas")
    deco_nets = tuple(pf_helper.nets_of(ifaces, lans))
    log.info("redes de decos: %s", ", ".join(map(str, deco_nets)) or "ninguna")
    return pf_helper.Topology(
        iptv_if=iptv,
        lan_ifs=lans,
        proxy_port=cfg.getint("general", "port", fallback=8554),
        server_nets=tuple(pf_helper.parse_nets(section.get("server_nets", "172.16.0.0/12"))),
        deco_nets=deco_nets,
        local_nets=tuple(pf_helper.local_nets(ifaces, exclude=(iptv,))),
    )


async def main() -> None:
    cfg = configparser.ConfigParser()
    cfg.read(CONF)
    handler = (
        logging.StreamHandler()
        if os.environ.get("RTSPHELPER_STDERR")
        else logging.handlers.SysLogHandler(address="/var/run/log", facility="daemon")
    )
    handler.setFormatter(logging.Formatter("rtsphelper-pf[%(process)d]: %(message)s"))
    log.addHandler(handler)
    log.setLevel("INFO")

    topo = topology(cfg)
    dry_run = not cfg["helper"].getboolean("apply", fallback=False)
    if dry_run:
        log.warning("modo simulación: no se cargará nada en pf (apply = no)")

    def apply(pinholes):
        rules = pf_helper.sync(topo, pinholes, dry_run=dry_run)
        log.info("ancla %s: %d aperturas%s", pf_helper.ANCHOR, len(pinholes), " (simulado)" if dry_run else "")
        (log.info if dry_run else log.debug)("reglas:\n%s", rules)

    def lookup(ip, port):
        return pf_helper.lookup(ip, port, topo.proxy_port)

    apply([])  # carga la interceptación genérica sin aperturas
    gid = grp.getgrnam(cfg["helper"].get("group", "_rtsphelper")).gr_gid
    server = await serve_helper(cfg["helper"].get("socket", "/var/run/rtsphelper/helper.sock"), apply, lookup, gid)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
