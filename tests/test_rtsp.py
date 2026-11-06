import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "opnsense", "scripts", "OPNsense", "RtspHelper"))

from rtsphelper.rtsp import RtspError, RtspParser, parse_transport  # noqa: E402

SETUP = (
    b"SETUP rtsp://172.26.23.3:554/x/trackID=1 RTSP/1.0\r\n"
    b"CSeq: 3\r\nTransport: RTP/AVP;unicast;client_port=5000-5001\r\n\r\n"
)
RESPONSE = (
    b"RTSP/1.0 200 OK\r\nCSeq: 3\r\nSession: ABC123;timeout=60\r\n"
    b"Transport: RTP/AVP;unicast;client_port=5000-5001;server_port=6970-6971;source=172.26.23.3\r\n\r\n"
)


class ParserTests(unittest.TestCase):
    def test_request(self):
        (msg,) = RtspParser().feed(SETUP)
        self.assertTrue(msg.is_request)
        self.assertEqual((msg.method, msg.cseq), ("SETUP", 3))

    def test_response(self):
        (msg,) = RtspParser().feed(RESPONSE)
        self.assertFalse(msg.is_request)
        self.assertEqual((msg.status, msg.session_id), (200, "ABC123"))

    def test_split_message(self):
        parser = RtspParser()
        out = []
        for i in range(0, len(SETUP), 7):
            out += parser.feed(SETUP[i : i + 7])
        self.assertEqual(len(out), 1)

    def test_two_messages_one_chunk(self):
        self.assertEqual(len(RtspParser().feed(SETUP + SETUP)), 2)

    def test_body_by_content_length(self):
        data = b"GET_PARAMETER rtsp://h/ RTSP/1.0\r\nCSeq: 1\r\nContent-Length: 4\r\n\r\nabcd" + SETUP
        msgs = RtspParser().feed(data)
        self.assertEqual((msgs[0].body, msgs[1].method), (b"abcd", "SETUP"))

    def test_binary_in_headers_does_not_crash(self):
        data = b"OPTIONS rtsp://h/ RTSP/1.0\r\nCSeq: 1\r\nX-Bin: \xff\xfe\x80\r\n\r\n"
        self.assertEqual(len(RtspParser().feed(data)), 1)

    def test_interleaved_frame_skipped(self):
        frame = b"$\x00\x00\x03abc"
        self.assertEqual(len(RtspParser().feed(frame + SETUP)), 1)

    def test_garbage_raises(self):
        with self.assertRaises(RtspError):
            RtspParser().feed(b"NOT RTSP AT ALL\r\n\r\n")

    def test_oversized_header_raises(self):
        with self.assertRaises(RtspError):
            RtspParser().feed(b"A" * 20000)

    def test_bad_content_length(self):
        with self.assertRaises(RtspError):
            RtspParser().feed(b"OPTIONS rtsp://h/ RTSP/1.0\r\nContent-Length: 99999999\r\n\r\n")


class TransportTests(unittest.TestCase):
    def test_fields(self):
        (t,) = parse_transport("RTP/AVP;unicast;client_port=5000-5001;server_port=6970-6971;source=1.2.3.4")
        self.assertEqual((t.client_port, t.server_port, t.source), ((5000, 5001), (6970, 6971), "1.2.3.4"))

    def test_multiple_alternatives_and_single_port(self):
        specs = parse_transport("RTP/AVP;client_port=5000, RTP/AVP/TCP;interleaved=0-1")
        self.assertEqual((specs[0].client_port, specs[1].interleaved), ((5000, 5000), (0, 1)))

    def test_bad_port(self):
        with self.assertRaises(RtspError):
            parse_transport("RTP/AVP;client_port=99999-100000")


if __name__ == "__main__":
    unittest.main()
