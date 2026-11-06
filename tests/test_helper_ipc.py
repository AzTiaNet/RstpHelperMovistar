import asyncio
import functools
import os
import stat
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src", "opnsense", "scripts", "OPNsense", "RtspHelper"))

from rtsphelper import pf_helper  # noqa: E402
from rtsphelper.helper_ipc import HelperPf, serve_helper  # noqa: E402
from rtsphelper.policy import PinholeKey, PinholeTable  # noqa: E402

SERVER_NETS = pf_helper.parse_nets("172.26.0.0/16")
DECO_NETS = pf_helper.parse_nets("10.0.5.0/24")


class HelperIpcTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "helper.sock")
        self.loaded = []

        def apply(pinholes):
            topo = pf_helper.Topology("igb1", ("igb0",), 8554, tuple(SERVER_NETS), tuple(DECO_NETS))
            self.loaded.append(pf_helper.sync(topo, pinholes, dry_run=True))

        self.server = await serve_helper(self.path, apply)

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        self.dir.cleanup()

    def table(self, *keys):
        table = PinholeTable(60)
        for key in keys:
            table.touch(key)
        return table

    async def test_socket_permissions(self):
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o660)

    async def test_sync_loads_rules(self):
        pf = HelperPf(self.path)
        pf.sync(self.table(PinholeKey("172.26.23.3", "10.0.5.20", 5000)))
        await pf.flush()
        self.assertTrue(pf.last_ok)
        self.assertIn("from 172.26.23.3 to 10.0.5.20 port 5000", self.loaded[-1])

    async def test_empty_table_clears_anchor(self):
        pf = HelperPf(self.path)
        pf.sync(self.table())
        await pf.flush()
        self.assertNotIn("udp", self.loaded[-1])  # solo queda la interceptación genérica

    async def test_rejects_ips_outside_allowed_nets(self):
        pf = HelperPf(self.path)
        pf.sync(self.table(PinholeKey("8.8.8.8", "10.0.5.20", 5000)))
        await pf.flush()
        self.assertFalse(pf.last_ok)
        self.assertEqual(self.loaded, [])
        pf.sync(self.table(PinholeKey("172.26.23.3", "192.168.1.5", 5000)))
        await pf.flush()
        self.assertFalse(pf.last_ok)

    async def test_rejects_garbage_requests(self):
        for raw in (b"no es json\n", b'{"op": "rm -rf"}\n', b'{"op": "sync", "pinholes": "x"}\n', b"\n"):
            reader, writer = await asyncio.open_unix_connection(self.path)
            writer.write(raw)
            await writer.drain()
            self.assertIn(b'"ok": false', await reader.readline())
            writer.close()
        self.assertEqual(self.loaded, [])

    async def test_unavailable_helper_does_not_raise(self):
        pf = HelperPf(os.path.join(self.dir.name, "nope.sock"))
        pf.sync(self.table(PinholeKey("172.26.23.3", "10.0.5.20", 5000)))
        await pf.flush()
        self.assertFalse(pf.last_ok)


if __name__ == "__main__":
    unittest.main()
