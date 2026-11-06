import asyncio
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src", "opnsense", "scripts", "OPNsense", "RtspHelper"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fake_rtsp_server  # noqa: E402
from rtsphelper.policy import PinholeKey, PinholeTable  # noqa: E402
from rtsphelper.proxy import handle  # noqa: E402


class RecordingPf:
    def __init__(self):
        self.syncs = 0

    def sync(self, table):
        self.syncs += 1


class ProxyE2E(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fake = await asyncio.start_server(fake_rtsp_server.handle, "127.0.0.1", 0)
        fake_port = self.fake.sockets[0].getsockname()[1]
        self.table, self.pf = PinholeTable(60), RecordingPf()
        self.proxy = await asyncio.start_server(
            lambda r, w: handle(r, w, self.table, self.pf, ("127.0.0.1", fake_port)), "127.0.0.1", 0
        )
        port = self.proxy.sockets[0].getsockname()[1]
        self.reader, self.writer = await asyncio.open_connection("127.0.0.1", port)

    async def asyncTearDown(self):
        self.writer.close()
        for server in (self.proxy, self.fake):
            server.close()
            await server.wait_closed()

    async def request(self, text: str) -> str:
        self.writer.write(text.replace("\n", "\r\n").encode())
        return (await asyncio.wait_for(self.reader.readuntil(b"\r\n\r\n"), 5)).decode()

    async def test_setup_opens_and_teardown_closes(self):
        reply = await self.request(
            "SETUP rtsp://x/trackID=1 RTSP/1.0\nCSeq: 1\nTransport: RTP/AVP;unicast;client_port=5000-5001\n\n"
        )
        self.assertIn("200 OK", reply)
        self.assertIn("server_port=6970-6971", reply)  # el proxy reenvía sin modificar
        keys = {k for k, _ in self.table.active()}
        self.assertEqual(
            keys, {PinholeKey("127.0.0.1", "127.0.0.1", 5000), PinholeKey("127.0.0.1", "127.0.0.1", 5001)}
        )

        session = [l for l in reply.split("\r\n") if l.startswith("Session:")][0].split(":")[1].split(";")[0].strip()
        await self.request(f"TEARDOWN rtsp://x/ RTSP/1.0\nCSeq: 2\nSession: {session}\n\n")
        self.assertEqual(self.table.active(), [])
        self.assertGreaterEqual(self.pf.syncs, 2)

    async def test_garbage_is_forwarded_without_pinholes(self):
        reply = await self.request("OPTIONS rtsp://x/ RTSP/1.0\nCSeq: 1\nX-Bin: ÿþ\n\n")
        self.assertIn("200 OK", reply)
        self.assertEqual(self.table.active(), [])


if __name__ == "__main__":
    unittest.main()
