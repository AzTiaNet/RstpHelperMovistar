import importlib.util
import ipaddress
import os
import socket
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, '..', 'src', 'opnsense', 'scripts', 'OPNsense', 'RTSPHelper', 'rtsphelper.py')
spec = importlib.util.spec_from_file_location('rtsphelper', SCRIPT)
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)
rh.Log.to_stderr = True

CONF = """
[general]
interface = vlan0.2
max_hosts = 4096
rtp_source = server

[hosts]
h1 = 172.26.85.0/24 554
h2 = 172.26.86.5 554

[permissions]
p1 = 10.0.5.0/24 1024-65535
p2 = 192.168.1.10 554
"""


class FakePf:
    def __init__(self):
        self.loaded = {}
        self.killed = []
        self.flushed = []

    def load(self, anchor, rules):
        self.loaded[anchor] = rules

    def flush(self, anchor):
        self.flushed.append(anchor)

    def flush_all(self):
        self.flushed.append('*')

    def kill_label(self, label):
        self.killed.append(label)


class TestConfig(unittest.TestCase):
    def test_parse(self):
        cfg = rh.Config.from_string(CONF)
        self.assertEqual(cfg.interface, 'vlan0.2')
        self.assertEqual(len(cfg.hosts), 2)
        self.assertEqual(cfg.permissions[1][1], (554, 554))   # puerto único (fallo original)

    def test_port_ranges_numeric(self):
        self.assertEqual(rh.parse_port_range('999-1024'), (999, 1024))
        self.assertEqual(rh.parse_port_range('1024-999'), (999, 1024))
        with self.assertRaises(ValueError):
            rh.parse_port_range('70000')

    def test_permissions(self):
        cfg = rh.Config.from_string(CONF)
        self.assertTrue(cfg.allowed_client('10.0.5.20'))
        self.assertFalse(cfg.allowed_client('10.0.6.20'))
        self.assertTrue(cfg.allowed_port('10.0.5.20', 5000))
        self.assertFalse(cfg.allowed_port('10.0.5.20', 80))
        self.assertTrue(cfg.allowed_port('192.168.1.10', 554))

    def test_no_permissions_allows_internal(self):
        cfg = rh.Config.from_string('[general]\ninterface=igb0\n[hosts]\nh=1.2.3.4 554\n')
        self.assertTrue(cfg.allowed_client('10.1.2.3'))
        self.assertTrue(cfg.allowed_port('10.1.2.3', 30000))
        self.assertFalse(cfg.allowed_port('10.1.2.3', 22))
        self.assertFalse(cfg.allowed_client('8.8.8.8'))

    def test_bad_lines_ignored(self):
        cfg = rh.Config.from_string('[general]\ninterface=igb0\n\n[hosts]\nh=nonsense\nh2=1.2.3.4 554\n')
        self.assertEqual(len(cfg.hosts), 1)

    def test_expand_limit(self):
        hosts = [(ipaddress.IPv4Network('10.0.0.0/22'), 554), (ipaddress.IPv4Network('10.1.0.0/30'), 554)]
        out = rh.expand_hosts(hosts, 1100)
        self.assertEqual(len(out), 1022 + 2)
        out = rh.expand_hosts(hosts, 100)
        self.assertEqual(len(out), 2)   # la /22 se descarta entera


class TestParser(unittest.TestCase):
    SETUP = (b'SETUP rtsp://172.26.85.1/x/track1 RTSP/1.0\r\nCSeq: 3\r\n'
             b'transport: RTP/AVP;unicast;client_port=5000-5001\r\n\r\n')

    def test_split_and_binary(self):
        p = rh.RtspStreamParser()
        data = b'$\x00\x00\x04\xff\xfe\xfd\xfc' + self.SETUP + b'$\x01\x00\x02\x80\x81'
        reqs = []
        for i in range(0, len(data), 7):          # trozos pequeños
            reqs += p.feed(data[i:i + 7])
        self.assertEqual([r.method for r in reqs], ['SETUP'])
        ports = rh.transport_client_ports(reqs[0].transports()[0])
        self.assertEqual(ports, [5000, 5001])

    def test_body_skipped(self):
        p = rh.RtspStreamParser()
        body = b'SETUP fake RTSP/1.0\r\n\r\n'
        msg = (b'SET_PARAMETER rtsp://x RTSP/1.0\r\nContent-Length: %d\r\n\r\n' % len(body)) + body
        reqs = p.feed(msg + self.SETUP)
        self.assertEqual([r.method for r in reqs], ['SET_PARAMETER', 'SETUP'])

    def test_multiple_transports_and_tcp(self):
        t = [rh.parse_transport(s) for s in
             'RTP/AVP/TCP;interleaved=0-1,RTP/AVP;unicast;client_port=6000'.split(',')]
        self.assertEqual(rh.transport_client_ports(t[0]), [])
        self.assertEqual(rh.transport_client_ports(t[1]), [6000])

    def test_invalid_utf8_does_not_crash(self):
        p = rh.RtspStreamParser()
        reqs = p.feed(b'OPTIONS rtsp://x RTSP/1.0\r\nX-Foo: \xff\xfe\r\n\r\n')
        self.assertEqual(reqs[0].method, 'OPTIONS')


class TestRules(unittest.TestCase):
    def test_render(self):
        cfg = rh.Config.from_string(CONF)
        groups = [(0, ipaddress.IPv4Network('172.26.85.0/24'), 554)]
        bindings = [{'group': 0, 'ip': '172.26.85.1', 'port': 554, 'local_port': 40000}]
        rules = rh.render_main_anchor(groups, bindings, {5000: ('10.0.5.20', '172.26.85.0/24')}, cfg)
        self.assertIn('rdr-anchor "h0" inet proto tcp from any to 172.26.85.0/24 port 554', rules)
        self.assertIn('rdr on vlan0.2 inet proto udp from 172.26.85.0/24 to any port 5000 -> 10.0.5.20', rules)
        self.assertIn('block in quick on vlan0.2 tagged RTSPHELPER', rules)
        self.assertIn('pass in quick inet proto tcp from { 10.0.5.0/24 192.168.1.10/32 } to 127.0.0.1 tagged RTSPHELPER keep state', rules)
        self.assertIn('label "RTSPHELPER 10.0.5.20 5000"', rules)
        host = rh.render_host_anchor(bindings, 'vlan0.2')
        self.assertEqual(host.strip(),
                         'rdr on ! vlan0.2 inet proto tcp from any to 172.26.85.1 port 554 tag RTSPHELPER -> 127.0.0.1 port 40000')


NETSTAT = """Routing tables

Internet:
Destination        Gateway            Flags     Netif Expire
default            192.168.1.1        UGS        igb0
10.0.5.0/24        link#2             U        vtnet0
10.14.2.0/24       10.0.5.254         UGS      vtnet0
10.64.0.0/10       link#5             U       vlan0.2
10.64.0.1          link#5             UHS     vlan0.2
127.0.0.1          link#1             UH          lo0
172.26/16          10.64.0.1          UGS     vlan0.2
172.26.22.5        10.64.0.1          UGHS    vlan0.2
"""


class TestAutoDetect(unittest.TestCase):
    def test_parse_routes(self):
        nets = rh.parse_routes(NETSTAT, 'vlan0.2')
        # sólo rutas con gateway por la interfaz: ni la subred propia ni la default ni las cámaras
        self.assertEqual([str(n) for n in nets], ['172.26.0.0/16', '172.26.22.5/32'])
        self.assertEqual(rh.parse_routes(NETSTAT, 'igb0'), [])

    def test_config(self):
        cfg = rh.Config.from_string('[general]\ninterface=vlan0.2\nauto_detect=yes\n')
        self.assertTrue(cfg.auto_detect)
        self.assertEqual(cfg.auto_port, 554)

    def test_render(self):
        cfg = rh.Config.from_string('[general]\ninterface=vlan0.2\n[permissions]\np=10.0.5.0/24\n')
        nets = [ipaddress.IPv4Network('172.26.0.0/16')]
        rules = rh.render_main_anchor([], [], {}, cfg, (nets, 554, 40001))
        self.assertIn('rdr on ! vlan0.2 inet proto tcp from any to { 172.26.0.0/16 } port 554 '
                      'tag RTSPHELPER -> 127.0.0.1 port 40001', rules)
        self.assertIn('pass in quick inet proto tcp from { 10.0.5.0/24 } to 127.0.0.1 tagged RTSPHELPER', rules)
        # sin redes detectadas no se intercepta nada
        self.assertNotIn('rdr', rh.render_main_anchor([], [], {}, cfg, ([], 554, 40001)))

    def test_natlook_struct(self):
        self.assertEqual(rh.struct.calcsize(rh.NatLook.FMT), 75)   # + relleno = 76 (DIOCNATLOOK)
        self.assertEqual((rh.DIOCNATLOOK >> 16) & 0x1fff, 76)


class FakeServer(threading.Thread):
    """Servidor RTSP mínimo: responde 200 OK a cada petición."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.received = b''

    def run(self):
        conn, _ = self.sock.accept()
        buf = b''
        while True:
            data = conn.recv(65536)
            if not data:
                break
            self.received += data
            buf += data
            while b'\r\n\r\n' in buf:
                head, buf = buf.split(b'\r\n\r\n', 1)
                conn.sendall(b'RTSP/1.0 200 OK\r\nCSeq: 1\r\n\r\n')
        conn.close()


class TestEndToEnd(unittest.TestCase):
    def test_proxy(self):
        server = FakeServer()
        server.start()
        cfg = rh.Config.from_string(
            '[general]\ninterface=vlan0.2\n[hosts]\nh=127.0.0.1 %d\n[permissions]\np=127.0.0.0/8 1024-65535\n' % server.port)
        pf = FakePf()
        engine = rh.Engine(cfg, pf, state_file=None)
        engine.setup()
        local_port = engine.bindings[0]['local_port']
        self.assertIn('rtsphelper/h0', pf.loaded)

        stop = threading.Event()

        def loop():
            while not stop.is_set():
                engine.run_once(0.05)

        t = threading.Thread(target=loop, daemon=True)
        t.start()
        try:
            c = socket.create_connection(('127.0.0.1', local_port))
            c.sendall(b'SETUP rtsp://x/1 RTSP/1.0\r\nCSeq: 1\r\nTransport: RTP/AVP;unicast;client_port=5000-5001\r\n\r\n')
            self.assertTrue(c.recv(100).startswith(b'RTSP/1.0 200'))
            c.sendall(b'SETUP rtsp://x/2 RTSP/1.0\r\nCSeq: 2\r\nTransport: RTP/AVP;unicast;client_port=5002-5003\r\n\r\n')
            self.assertTrue(c.recv(100).startswith(b'RTSP/1.0 200'))
            time.sleep(0.1)
            self.assertEqual(sorted(engine.forwards), [5000, 5001, 5002, 5003])   # se acumulan
            self.assertIn('port 5002 -> 127.0.0.1', pf.loaded['rtsphelper'])
            c.sendall(b'TEARDOWN rtsp://x RTSP/1.0\r\nCSeq: 3\r\n\r\n')
            c.recv(100)
            time.sleep(0.1)
            self.assertEqual(engine.forwards, {})
            self.assertIn('RTSPHELPER 127.0.0.1 5000', pf.killed)
            c.close()
            time.sleep(0.1)
            self.assertEqual(engine.sessions, set())
        finally:
            stop.set()
            t.join()
            engine.shutdown()
        self.assertIn(b'client_port=5002-5003', server.received)

    def test_unreachable_server_does_not_block(self):
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        dead_port = s.getsockname()[1]
        s.close()
        cfg = rh.Config.from_string('[general]\ninterface=x\n[hosts]\nh=127.0.0.1 %d\n[permissions]\np=127.0.0.0/8\n' % dead_port)
        engine = rh.Engine(cfg, FakePf(), state_file=None)
        engine.setup()
        c = socket.create_connection(('127.0.0.1', engine.bindings[0]['local_port']))
        t0 = time.time()
        for _ in range(10):
            engine.run_once(0.05)
        self.assertLess(time.time() - t0, 2)
        self.assertEqual(engine.sessions, set())
        c.close()
        engine.shutdown()

    def test_proxy_auto_detect(self):
        server = FakeServer()
        server.start()
        cfg = rh.Config.from_string('[general]\ninterface=vlan0.2\nauto_detect=yes\n'
                                    '[hosts]\nh=10.9.9.9 554\n[permissions]\np=127.0.0.0/8\n')
        pf = FakePf()
        engine = rh.Engine(cfg, pf, state_file=None)
        routes = [[ipaddress.IPv4Network('127.0.0.0/8')]]
        engine.detect = lambda iface: routes[0]

        class FakeNat:
            def lookup(self, client, local):
                return '127.0.0.1', server.port

            def close(self):
                pass

        engine.natlook = FakeNat()
        engine.setup()
        self.assertEqual(engine.bindings, [])          # la lista manual no se usa
        local_port = engine.auto_binding['local_port']
        self.assertIn('to { 127.0.0.0/8 } port 554', pf.loaded['rtsphelper'])
        try:
            c = socket.create_connection(('127.0.0.1', local_port))
            c.sendall(b'SETUP rtsp://x/1 RTSP/1.0\r\nCSeq: 1\r\nTransport: RTP/AVP;unicast;client_port=5000-5001\r\n\r\n')
            for _ in range(20):
                engine.run_once(0.05)
                if engine.forwards:
                    break
            self.assertEqual(sorted(engine.forwards), [5000, 5001])
            self.assertIn('rdr on vlan0.2 inet proto udp from 127.0.0.0/8 to any port 5000', pf.loaded['rtsphelper'])
            # cambia la tabla de rutas: se vuelve a cargar el anchor
            routes[0] = [ipaddress.IPv4Network('127.0.0.0/8'), ipaddress.IPv4Network('172.26.0.0/16')]
            self.assertTrue(engine.refresh_routes(force=True))
            self.assertIn('{ 127.0.0.0/8 172.26.0.0/16 }', pf.loaded['rtsphelper'])
            c.close()
            for _ in range(10):
                engine.run_once(0.05)
        finally:
            engine.shutdown()

    def test_auto_detect_unknown_destination_closed(self):
        cfg = rh.Config.from_string('[general]\ninterface=x\nauto_detect=yes\n[permissions]\np=127.0.0.0/8\n')
        engine = rh.Engine(cfg, FakePf(), state_file=None)
        engine.detect = lambda iface: [ipaddress.IPv4Network('172.26.0.0/16')]

        class FakeNat:
            def lookup(self, client, local):
                return '8.8.8.8', 554

            def close(self):
                pass

        engine.natlook = FakeNat()
        engine.setup()
        c = socket.create_connection(('127.0.0.1', engine.auto_binding['local_port']))
        for _ in range(5):
            engine.run_once(0.05)
        self.assertEqual(engine.sessions, set())
        c.close()
        engine.shutdown()


if __name__ == '__main__':
    unittest.main()
