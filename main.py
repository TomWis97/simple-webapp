#!/usr/bin/env python3
import html
import os
import signal
import socket
import sys
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# Global request counter and lock for thread safety
REQUEST_COUNT = 0
REQUEST_LOCK = threading.Lock()


def wants_plain_text(handler: "HelloHandler") -> bool:
    """
    Prefer text/plain if:
      1) The client explicitly accepts text/plain and not text/html, or
      2) The client user agent looks like curl.
    Otherwise default to HTML for a nicer browser view.
    """
    accept = (handler.headers.get("Accept") or "").lower()
    agent = (handler.headers.get("User-Agent") or "").lower()

    # If Accept header clearly prefers plain text (and not HTML)
    if "text/plain" in accept and "text/html" not in accept:
        return True

    # Common CLI client heuristic
    if "curl/" in agent or "wget/" in agent or "httpie/" in agent:
        return True

    return False


class HelloHandler(BaseHTTPRequestHandler):
    # Optional: keep concise logs
    def log_message(self, format, *args):
        sys.stderr.write("%s - - [%s] %s\n" % (self.client_address[0],
                                               self.log_date_time_string(),
                                               format % args))

    def _increment_counter(self) -> int:
        global REQUEST_COUNT
        with REQUEST_LOCK:
            REQUEST_COUNT += 1
            return REQUEST_COUNT

    def _respond(self, code: int, content_type: str, body_bytes: bytes):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body_bytes)

    def do_GET(self):
        current_count = self._increment_counter()
        escaped_path = html.escape(self.path, quote=True)

        if wants_plain_text(self):
            # Plain text response for curl/CLI
            body = (
                "Hello world\n"
                f"Path: {self.path}\n"
                f"Total requests: {current_count}\n"
            )
            self._respond(200, "text/plain; charset=utf-8", body.encode("utf-8"))
            return

        # HTML response for browsers
        body = f"""\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Hello</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
      body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif; margin: 2rem; }}
      code {{ background: #f5f5f5; padding: 0.1rem 0.3rem; border-radius: 4px; }}
      .box {{ border: 1px solid #ddd; border-radius: 8px; padding: 1rem; max-width: 42rem; }}
    </style>
  </head>
  <body>
    <div class="box">
      <h1>Hello world ??</h1>
      <p>Requested path: <code>{escaped_path}</code></p>
      <p>Total requests handled (this process): <strong>{current_count}</strong></p>
    </div>
  </body>
</html>
"""
        self._respond(200, "text/html; charset=utf-8", body.encode("utf-8"))

    def do_HEAD(self):
        # HEAD should mirror GET's headers; choose a conservative default
        if wants_plain_text(self):
            payload = b""
            self._respond(200, "text/plain; charset=utf-8", payload)
        else:
            payload = b""
            self._respond(200, "text/html; charset=utf-8", payload)

    def do_POST(self):
        # Drain request body if present to avoid client resets
        length = int(self.headers.get("Content-Length", 0))
        if length:
            _ = self.rfile.read(length)
        # Reuse GET logic for response
        self.do_GET()


def serve(host: str = "0.0.0.0", port: int = 8000):
    httpd = ThreadingHTTPServer((host, port), HelloHandler)

    # Graceful shutdown on SIGINT/SIGTERM
    def _graceful_shutdown(signum, frame):
        sys.stderr.write("\nShutting down...\n")
        httpd.shutdown()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _graceful_shutdown)
        except (ValueError, AttributeError):
            pass

    try:
        hostname = socket.gethostname()
        sys.stderr.write(f"Serving on http://{host}:{port} (host: {hostname})\n")
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        sys.stderr.write("Server closed.\n")


if __name__ == "__main__":
    port_str = os.environ.get("PORT", "8000")
    try:
        port = int(port_str)
    except ValueError:
        sys.stderr.write(f"Invalid PORT '{port_str}', falling back to 8000\n")
        port = 8000

    serve(port=port)

