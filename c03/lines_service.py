"""The shop team's lines service. It serves the source lines to this machine only.

Usage: python lines_service.py [port] [certificate.pem key.pem]
With a certificate and a key it speaks HTTPS. Ctrl+C stops it.
"""
import http.server
import os
import ssl
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "service" / "lines.csv"


class Lines(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            self.reply(200, "text/plain", b"ok\n")
        elif self.path == "/lines.csv":
            self.reply(200, "text/csv", DATA.read_bytes())
        else:
            self.reply(404, "text/plain", b"no such file\n")

    def reply(self, status, kind, body):
        self.send_response_only(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.log_message("%s %s -> %s", self.command, self.path, status)

    def log_message(self, pattern, *values):
        print(pattern % values, flush=True)


class Server(http.server.ThreadingHTTPServer):
    # On Windows, address reuse would let a second program take a port that is already busy.
    allow_reuse_address = os.name != "nt"


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8750
    with Server(("127.0.0.1", port), Lines) as server:
        if len(sys.argv) > 3:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(sys.argv[2], sys.argv[3])
            server.socket = context.wrap_socket(server.socket, server_side=True)
        print(f"lines service on 127.0.0.1:{port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("stopped")


if __name__ == "__main__":
    main()
