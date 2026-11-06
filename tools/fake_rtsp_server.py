#!/usr/bin/env python3
"""Servidor RTSP simulado para desarrollar y probar sin tocar Movistar ni OPNsense.

Responde OPTIONS/SETUP/PLAY/TEARDOWN con respuestas válidas. En SETUP devuelve
server_port y source, como haría el servidor real.

Uso: tools/fake_rtsp_server.py [--host 127.0.0.1] [--port 8555]
"""
import argparse
import asyncio
import itertools

_sessions = itertools.count(1000)


def reply(cseq: str, status: str = "200 OK", extra: str = "") -> bytes:
    return f"RTSP/1.0 {status}\r\nCSeq: {cseq}\r\n{extra}\r\n".encode()


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    session = None
    try:
        while True:
            head = await reader.readuntil(b"\r\n\r\n")
            lines = head.decode("latin-1").split("\r\n")
            method = lines[0].split(" ", 1)[0]
            headers = {k.lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:] if l)}
            cseq = headers.get("cseq", "0")
            if method == "SETUP":
                session = session or str(next(_sessions))
                client = next(
                    (p.split("=", 1)[1] for p in headers.get("transport", "").split(";") if p.startswith("client_port")),
                    "5000-5001",
                )
                extra = (
                    f"Session: {session};timeout=60\r\n"
                    f"Transport: RTP/AVP;unicast;client_port={client};server_port=6970-6971;source=127.0.0.1\r\n"
                )
                writer.write(reply(cseq, extra=extra))
            elif method == "TEARDOWN":
                writer.write(reply(cseq, extra=f"Session: {session}\r\n" if session else ""))
            else:  # OPTIONS, DESCRIBE, PLAY, ...
                writer.write(reply(cseq, extra=f"Session: {session}\r\n" if session else ""))
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        writer.close()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8555)
    args = parser.parse_args()
    server = await asyncio.start_server(handle, args.host, args.port)
    print(f"RTSP simulado en {args.host}:{args.port}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
