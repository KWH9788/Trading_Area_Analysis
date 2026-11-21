import os
import shutil
import subprocess
import threading
import time
from datetime import datetime
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


PUBLIC_PATHS = frozenset({
    "/dongs.html",
    "/dashboard.css",
    "/dongs.css",
    "/dongs.js",
    "/dong-map.mjs",
    "/dong-industry-metrics.mjs",
    "/api/dongs/catalog",
    "/api/dongs/boundaries",
    "/api/dongs/population",
    "/api/dongs/industry-detail",
})


class DemoProxy(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        super().end_headers()

    def log_request(self, code="-", size="-"):
        pass

    def do_GET(self):
        if time.time() >= self.server.ends_at:
            self.send_error(410, "Demo has ended")
            return
        if self.path.partition("?")[0] not in PUBLIC_PATHS:
            self.send_error(404)
            return

        upstream = HTTPConnection("dashboard", 8080, timeout=20)
        try:
            try:
                upstream.request(self.command, self.path)
                response = upstream.getresponse()
            except (HTTPException, OSError):
                self.send_error(502, "Demo dashboard unavailable")
                return

            self.send_response(response.status)
            for name in ("Content-Type", "Content-Length"):
                value = response.getheader(name)
                if value is not None:
                    self.send_header(name, value)
            self.end_headers()
            if self.command == "GET":
                shutil.copyfileobj(response, self.wfile)
        finally:
            upstream.close()

    do_HEAD = do_GET


def main():
    deadline = datetime.fromisoformat(os.environ["DEMO_ENDS_AT"])
    if deadline.utcoffset() is None:
        raise ValueError("DEMO_ENDS_AT must include a UTC offset")
    ends_at = deadline.timestamp()
    if time.time() >= ends_at:
        print(f"Public demo ended at {deadline.isoformat()}")
        return

    with ThreadingHTTPServer(("127.0.0.1", 8080), DemoProxy) as server:
        server.ends_at = ends_at
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            subprocess.run([
                "cloudflared", "tunnel", "--no-autoupdate", "--protocol", "http2",
                "--metrics", "127.0.0.1:0", "--url", "http://127.0.0.1:8080",
            ], timeout=max(0, ends_at - time.time()), check=True)
        except subprocess.TimeoutExpired:
            print(f"Public demo ended at {deadline.isoformat()}")
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
