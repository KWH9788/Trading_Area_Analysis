import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest

from scripts.benchmark_dashboard import local_address, measure


class BenchmarkTests(unittest.TestCase):
    def test_rejects_nonlocal_origins_and_secret_bearing_urls(self):
        for value in ("https://127.0.0.1", "http://example.com", "http://key@localhost", "http://localhost/api", "http://localhost?key=secret"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                local_address(value)

    def test_http_and_semantic_errors_are_counted(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(self.server.status)
                self.end_headers()
                self.wfile.write(json.dumps(self.server.payload).encode())
            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for status, payload, failures in (
                (200, {"placeCode": "POI009", "status": "stale", "observation": {
                    "observedAt": "2025-01-01T00:00:00Z", "min": 0, "max": 5,
                }}, 0),
                (200, {"placeCode": "POI009", "status": "stale", "observation": {}}, 3),
                (200, {"placeCode": "POI009", "status": "missing", "observation": None}, 3),
                (503, {"status": "database_unavailable"}, 3),
                (200, [], 3),
            ):
                with self.subTest(status=status, payload=payload):
                    server.status, server.payload = status, payload
                    result = measure(server.server_address, "population", 3, 1, 1, 2)
                    self.assertEqual(result["failures"], failures)
                    self.assertEqual(result["warmup_failures"], int(failures > 0))
                    self.assertEqual(result["http_counts"], {str(status): 3})
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_unavailable_server_is_a_failure(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        address = server.server_address
        server.server_close()
        result = measure(address, "population", 2, 0, 1, .2)
        self.assertEqual(result["failures"], 2)
        self.assertEqual(result["http_counts"], {"network_error": 2})


if __name__ == "__main__":
    unittest.main()
