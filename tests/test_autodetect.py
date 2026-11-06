import asyncio
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src", "opnsense", "scripts", "OPNsense", "RtspHelper"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fake_rtsp_server  # noqa: E402
from rtsphelper import pf_helper  # noqa: E402
from rtsphelper.decos import DecoRegistry  # noqa: E402
from rtsphelper.helper_ipc import HelperPf, serve_helper  # noqa: E402
from rtsphelper.policy import PinholeKey, PinholeTable  # noqa: E402
from rtsphelper.proxy import handle  # noqa: E402

IFCONFIG = """\
vtnet0: flags=1008843<UP,BROADCAST,RUNNING> metric 0 mtu 1500
\tinet 10.0.5.1 netmask 0xffffff00 broadcast 10.0.5.255
vtnet1.2: flags=1008843<UP,BROADCAST,RUNNING> metric 0 mtu 1500
\tinet 10.64.12.34 netmask 0xffc00000 broadcast 10.127.255.255
pppoe0: flags=1008851<UP,POINTOPOINT,RUNNING> metric 0 mtu 1492
\tinet 81.40.1.2 --> 81.40.0.1 netmask 0xffffffff
"""
STATES = """\
all tcp 10.0.5.1:53 <- 10.0.5.20:40000       ESTABLISHED:ESTABLISHED
all tcp 127.0.0.1:8554 (172.26.85.9:554) <- 10.0.5.20:43935       ESTABLISHED:ESTABLISHED
all tcp 127.0.0.1:8554 (172.26.83.4:554) <- 10.0.5.21:51000       ESTABLISHED:ESTABLISHED
"""


def topo():
    ifaces = pf_helper.parse_ifconfig(IFCONFIG)
    return pf_helper.Topology(
        iptv_if=pf_helper.detect_iptv_iface(ifaces), lan_ifs=("vtnet0",), proxy_port=8554,
        server_nets=tuple(pf_helper.parse_nets("172.16.0.0/12")),
        deco_nets=tuple(pf_helper.nets_of(ifaces, ["vtnet0"])),
    )


class DetectionTests(unittest.TestCase):
    def test_iptv_interface_and_lan_net(self):
        t = topo()
        self.assertEqual(t.iptv_if, "vtnet1.2")
        self.assertEqual([str(n) for n in t.deco_nets], ["10.0.5.0/24"])

    def test_original_destination_from_states(self):
        self.assertEqual(pf_helper.parse_states(STATES, "10.0.5.20", 43935, 8554), ("172.26.85.9", 554))
        self.assertEqual(pf_helper.lookup("10.0.5.21", 51000, 8554, run=lambda: STATES), ("172.26.83.4", 554))
        self.assertIsNone(pf_helper.parse_states(STATES, "10.0.5.20", 40000, 8554))

    def test_rules_without_routes(self):
        rules = pf_helper.render_rules(topo(), [{"server_ip": "172.26.85.9", "deco_ip": "10.0.5.20", "port": 5000}])
        # Interceptación genérica: ningún servidor escrito a mano.
        self.assertIn("rdr on vtnet0 inet proto tcp from (vtnet0:network) to { 172.16.0.0/12 } port 554 -> 127.0.0.1 port 8554", rules)
        # Apertura: rdr desde ese servidor hacia ese deco + pass restringido.
        self.assertIn("rdr on vtnet1.2 inet proto udp from 172.26.85.9 to any port 5000 -> 10.0.5.20", rules)
        self.assertIn("pass in quick on vtnet1.2 inet proto udp from 172.26.85.9 to 10.0.5.20 port 5000 keep state", rules)
        self.assertNotIn("from any", rules)

    def test_opnsense_vlan_names(self):
        for name in ("vtnet1_vlan2", "vlan0.2", "igb0.2", "pppoe0"):
            self.assertEqual(pf_helper._iface(name), name)
        for bad in ("igb0 any", "em0;", "(lan)", "", "a" * 20):
            with self.assertRaises(pf_helper.HelperError):
                pf_helper._iface(bad)

    def test_helper_rejects_port_clash(self):
        with self.assertRaises(pf_helper.HelperError):
            pf_helper.render_rules(topo(), [
                {"server_ip": "172.26.85.9", "deco_ip": "10.0.5.20", "port": 5000},
                {"server_ip": "172.26.85.9", "deco_ip": "10.0.5.21", "port": 5000},
            ])


class DecoTests(unittest.TestCase):
    def test_pending_mode(self):
        reg = DecoRegistry("pending")
        self.assertFalse(reg.seen("10.0.5.20"))
        self.assertIn("10.0.5.20", reg.decos)

    def test_approved_by_config(self):
        self.assertTrue(DecoRegistry("pending", {"10.0.5.20": "aa:bb:cc:00:00:01"}).seen("10.0.5.20"))

    def test_approval_not_inherited_by_other_mac(self):
        reg = DecoRegistry("pending", {"10.0.5.20": "aa:bb:cc:00:00:01"}, mac_of=lambda ip: "de:ad:be:ef:00:00")
        self.assertFalse(reg.seen("10.0.5.20"))

    def test_auto_mode_only_on_chosen_nets(self):
        reg = DecoRegistry("auto", auto_nets=["10.0.5.0/24"])
        self.assertTrue(reg.seen("10.0.5.20"))
        self.assertFalse(reg.seen("10.0.9.20"))

    def test_state_dump(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "decos.json")
            DecoRegistry("pending", state_path=path).seen("10.0.5.20")
            self.assertIn("10.0.5.20", open(path).read())


class PortClashTests(unittest.TestCase):
    def test_conflict(self):
        t = PinholeTable(60)
        t.touch(PinholeKey("172.26.85.9", "10.0.5.20", 5000))
        self.assertIsNotNone(t.conflict(PinholeKey("172.26.85.9", "10.0.5.21", 5000)))
        self.assertIsNone(t.conflict(PinholeKey("172.26.85.9", "10.0.5.20", 5000)))


class LookupE2E(unittest.IsolatedAsyncioTestCase):
    """Proxy sin `upstream`: el destino sale del ayudante (tabla de estados)."""

    async def test_proxy_uses_helper_lookup_and_pending_deco(self):
        fake = await asyncio.start_server(fake_rtsp_server.handle, "127.0.0.1", 0)
        fake_port = fake.sockets[0].getsockname()[1]
        d = tempfile.TemporaryDirectory()
        sock = os.path.join(d.name, "h.sock")
        helper = await serve_helper(sock, lambda p: None, lambda ip, port: ("127.0.0.1", fake_port))
        table, pf = PinholeTable(60), HelperPf(sock)
        decos = DecoRegistry("pending")
        proxy = await asyncio.start_server(lambda r, w: handle(r, w, table, pf, decos=decos), "127.0.0.1", 0)
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy.sockets[0].getsockname()[1])
        writer.write(b"SETUP rtsp://x/ RTSP/1.0\r\nCSeq: 1\r\nTransport: RTP/AVP;client_port=5000-5001\r\n\r\n")
        reply = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        self.assertIn(b"200 OK", reply)          # llegó al servidor correcto sin rutas
        self.assertEqual(table.active(), [])     # deco pendiente: sin aperturas
        self.assertIn("127.0.0.1", decos.decos)  # pero ya aparece para aprobar
        writer.close()
        for s in (proxy, helper, fake):
            s.close()
            await s.wait_closed()
        d.cleanup()


DATA = os.path.join(os.path.dirname(__file__), "data")


class RealRouterSamples(unittest.TestCase):
    """Salidas reales de `ifconfig` y `pfctl -ss` del OPNsense del usuario."""

    def setUp(self):
        self.ifaces = pf_helper.parse_ifconfig(open(os.path.join(DATA, "ifconfig_aztia.txt")).read())
        self.states = open(os.path.join(DATA, "pfctl_ss_aztia.txt")).read()

    def test_detects_iptv_vlan(self):
        self.assertEqual(pf_helper.detect_iptv_iface(self.ifaces), "vlan0.2")
        self.assertEqual([str(n) for n in pf_helper.nets_of(self.ifaces, ["vtnet0"])], ["10.0.5.0/24"])

    def test_camera_rtsp_never_intercepted(self):
        local = pf_helper.local_nets(self.ifaces, exclude=("vlan0.2",))
        self.assertIn(pf_helper.ipaddress.IPv4Network("10.14.2.0/24"), local)  # VLAN Camara
        self.assertNotIn(pf_helper.ipaddress.IPv4Network("10.64.0.0/10"), local)
        topo = pf_helper.Topology("vlan0.2", ("vtnet0",), 8554,
                                  tuple(pf_helper.parse_nets("172.16.0.0/12")),
                                  tuple(pf_helper.nets_of(self.ifaces, ["vtnet0"])), tuple(local))
        rules = pf_helper.render_rules(topo, [])
        no_rdr, rdr = rules.splitlines()[0], rules.splitlines()[1]
        self.assertTrue(no_rdr.startswith("no rdr on vtnet0") and "10.14.2.0/24" in no_rdr)
        self.assertIn("to { 172.16.0.0/12 }", rdr)
        self.assertIn("-> 127.0.0.1 port 8554", rdr)

    def test_real_states_have_no_false_lookup(self):
        # 10.0.5.243 -> cámara 10.14.2.5:554 no es una conexión interceptada.
        self.assertIsNone(pf_helper.parse_states(self.states, "10.0.5.243", 40716, 8554))

    def test_real_rtsp_rdr_state_from_deco(self):
        # Captura real con el plugin original reproduciendo carta en el deco 10.0.5.245.
        states = open(os.path.join(DATA, "pfctl_ss_rtsp_movistar.txt")).read()
        self.assertEqual(pf_helper.parse_states(states, "10.0.5.245", 34351, 15510), ("172.26.86.5", 554))
        self.assertEqual(pf_helper.parse_states(states, "10.0.5.245", 43683, 9069), ("172.26.86.12", 554))
        self.assertIsNone(pf_helper.parse_states(states, "10.0.5.245", 34351, 8554))  # otro puerto de proxy
        self.assertIsNone(pf_helper.parse_states(states, "10.0.5.245", 54096, 15510))  # no es RTSP

    def test_parser_matches_real_nat_line_format(self):
        # Misma forma "dir (orig) flecha otro" que usará la rdr; aquí en una NAT saliente.
        self.assertIn("203.0.113.10:45549 (10.0.5.38:64698) ->", self.states)


if __name__ == "__main__":
    unittest.main()
