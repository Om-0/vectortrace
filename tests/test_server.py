import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from vectortrace.server import Handler


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def post(self, payload, path="/api/analyze", content_type="application/json"):
        data = json.dumps(payload).encode()
        return urlopen(Request(self.url + path, data=data, headers={"Content-Type": content_type}))

    def test_static_and_security_headers(self):
        with urlopen(self.url + "/") as response:
            self.assertIn(b"VectorTrace", response.read())
            self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])

    def test_demo_endpoint(self):
        with urlopen(self.url + "/api/demo") as response:
            report = json.load(response)
            self.assertEqual(report["summary"]["event_count"], 4)
            self.assertEqual(report["source"], "synthetic demo")

    def test_valid_upload(self):
        with self.post({"csv": "timestamp_s,speed_kph\n0,36\n1,36\n"}) as response:
            report = json.load(response)
            self.assertEqual(report["summary"]["distance_km"], .01)

    def test_invalid_upload(self):
        for payload in ({"csv": "invalid"}, {"csv": 1}, {"csv": "timestamp_s,speed_kph\n0,1\n1,2", "config": {"max_gap_s": 0}}):
            with self.subTest(payload=payload), self.assertRaises(HTTPError) as context:
                self.post(payload)
            self.assertEqual(context.exception.code, 400)

    def test_reject_non_json(self):
        with self.assertRaises(HTTPError) as context:
            self.post({"csv": ""},content_type="text/plain")
        self.assertEqual(context.exception.code, 415)

    def test_not_found(self):
        with self.assertRaises(HTTPError) as context:
            urlopen(self.url + "/missing")
        self.assertEqual(context.exception.code, 404)
