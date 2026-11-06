#!/usr/local/bin/python3
"""Demonio del proxy RTSP. Lee /usr/local/etc/rtsphelper/rtsphelper.conf."""
import asyncio
import configparser
import logging
import logging.handlers
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rtsphelper.helper_ipc import HelperPf  # noqa: E402
from rtsphelper.proxy import serve  # noqa: E402

CONF = os.environ.get("RTSPHELPER_CONF", "/usr/local/etc/rtsphelper/rtsphelper.conf")


def main() -> None:
    cfg = configparser.ConfigParser()
    cfg.read(CONF)
    handler = (
        logging.StreamHandler()
        if os.environ.get("RTSPHELPER_STDERR")
        else logging.handlers.SysLogHandler(address="/var/run/log", facility="daemon")
    )
    handler.setFormatter(logging.Formatter("rtsphelper[%(process)d]: %(message)s"))
    logging.getLogger("rtsphelper").addHandler(handler)
    logging.getLogger("rtsphelper").setLevel(cfg.get("general", "log_level", fallback="INFO"))
    asyncio.run(
        serve(
            cfg.get("general", "listen", fallback="127.0.0.1"),
            cfg.getint("general", "port", fallback=8554),
            cfg.getfloat("general", "idle_timeout", fallback=60.0),
            pf=HelperPf(cfg.get("helper", "socket", fallback="/var/run/rtsphelper/helper.sock")),
        )
    )


if __name__ == "__main__":
    main()
