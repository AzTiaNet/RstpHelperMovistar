import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "opnsense", "scripts", "OPNsense", "RtspHelper"))

from rtsphelper import pf_helper  # noqa: E402
from rtsphelper.pf_helper import HelperError  # noqa: E402
from rtsphelper.policy import PinholeKey, PinholeTable  # noqa: E402

KEY = PinholeKey("172.26.23.3", "10.0.5.20", 5000)


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class PolicyTests(unittest.TestCase):
    def test_expiry_and_renewal(self):
        clock = Clock()
        table = PinholeTable(60, clock)
        self.assertTrue(table.touch(KEY))
        clock.now = 50
        self.assertFalse(table.touch(KEY))  # renueva
        clock.now = 100
        self.assertEqual(table.expire(), [])
        clock.now = 111
        self.assertEqual(table.expire(), [KEY])
        self.assertEqual(table.active(), [])

    def test_keepalive_renews_session(self):
        clock = Clock()
        table = PinholeTable(60, clock)
        table.touch(KEY, "S1")
        for t in (50, 100, 150):  # keepalive cada 50 s: no caduca
            clock.now = t
            self.assertEqual(table.renew_session("S1"), 1)
            self.assertEqual(table.expire(), [])
        clock.now = 211
        self.assertEqual(table.expire(), [KEY])

    def test_teardown_removes_session(self):
        table = PinholeTable(60, Clock())
        table.touch(KEY, "S1")
        self.assertEqual(table.remove_session("S1"), [KEY])
        self.assertEqual(table.active(), [])


def render_rules(iface, pinholes):
    return pf_helper.render_rules(pf_helper.Topology(iface, ("vtnet0",), 8554, tuple(pf_helper.parse_nets("172.16.0.0/12")), None), pinholes)


class PfHelperTests(unittest.TestCase):
    def test_render(self):
        rules = render_rules("igb1", [{"server_ip": "172.26.23.3", "deco_ip": "10.0.5.20", "port": 5000}])
        self.assertIn("from 172.26.23.3 to 10.0.5.20 port 5000", rules)

    def test_rejects_injection(self):
        with self.assertRaises(HelperError):
            render_rules("igb1", [{"server_ip": "1.1.1.1; pass all", "deco_ip": "10.0.5.20", "port": 5000}])
        with self.assertRaises(HelperError):
            render_rules("igb1 any", [])

    def test_rejects_privileged_port(self):
        with self.assertRaises(HelperError):
            render_rules("igb1", [{"server_ip": "1.1.1.1", "deco_ip": "10.0.5.20", "port": 22}])


if __name__ == "__main__":
    unittest.main()
