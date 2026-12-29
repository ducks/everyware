from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from build import OUT


class Preview(SimpleHTTPRequestHandler):
    def send_error(self, code, message=None, explain=None):
        if code != 404:
            return super().send_error(code, message, explain)
        data = (OUT / "404.html").read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def list_directory(self, path):
        self.send_error(404)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8731"))
    with ThreadingHTTPServer(("127.0.0.1", port), partial(Preview, directory=OUT)) as http:
        print(f"http://127.0.0.1:{http.server_port}/", flush=True)
        http.serve_forever()
