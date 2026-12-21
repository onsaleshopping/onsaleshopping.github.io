"""Runs the website at http://localhost:8000 and refreshes deals every hour."""
import functools
import gzip
import http.server
import os
import threading
import time

import collector

PORT = int(os.environ.get("PORT", "8000"))
REFRESH_SECONDS = 3600
PUBLIC = os.path.join(os.path.dirname(collector.ROOT), "Mockup Websites")


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] != "/deals.json":
            return super().do_GET()
        try:
            with open(collector.DEALS_FILE, "rb") as f:
                body = f.read()
        except FileNotFoundError:
            body = b'{"updated":0,"stores":[],"deals":[]}'
        zipped = "gzip" in self.headers.get("Accept-Encoding", "")
        if zipped:
            body = gzip.compress(body, 5)
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


def keep_fresh():
    while True:
        wait = collector.load_deals()["updated"] + REFRESH_SECONDS - time.time()
        if wait > 0:
            time.sleep(min(wait, 60))
            continue
        print("Checking stores for sales...", flush=True)
        try:
            data = collector.refresh()
            print("Found %d deals." % len(data["deals"]), flush=True)
        except Exception as e:
            print("Refresh failed, trying again in 5 minutes:", e, flush=True)
            time.sleep(300)


if __name__ == "__main__":
    handler = functools.partial(Handler, directory=PUBLIC)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=keep_fresh, daemon=True).start()
    print("On Sale Shopping is running at http://localhost:%d" % PORT, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
