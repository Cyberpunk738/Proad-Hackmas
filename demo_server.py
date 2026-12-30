"""Public judge replay: fixed read-only files. Never imports the agent or connector."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import os
HERE=Path(__file__).resolve().parent
DEMO=Path(os.environ.get("PROAD_DEMO_DIR",HERE/"judge-demo"))
STATIC=HERE/"demo-web"
ROUTES={"/":(STATIC/"index.html","text/html; charset=utf-8"),
        "/app.js":(STATIC/"app.js","text/javascript; charset=utf-8"),
        "/style.css":(STATIC/"style.css","text/css; charset=utf-8"),
        "/run.json":(DEMO/"run.json","application/json"),
        "/before.svg":(DEMO/"before.svg","image/svg+xml"),
        "/after.svg":(DEMO/"after.svg","image/svg+xml"),
        "/design.zip":(DEMO/"design.zip","application/zip")}
class Handler(BaseHTTPRequestHandler):
    def respond(self, body, code, mime, head=False, download=False):
        self.send_response(code);self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","public, max-age=120" if code==200 else "no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if download:self.send_header("Content-Disposition",'attachment; filename="proad-verified-design.zip"')
        self.end_headers()
        if not head:self.wfile.write(body)
    def get(self,head=False):
        if self.path not in ROUTES:return self.respond(b"Not found",404,"text/plain",head)
        p,m=ROUTES[self.path]
        try:b=p.read_bytes()
        except OSError:return self.respond(b"Demo not available",503,"text/plain",head)
        self.respond(b,200,m,head,self.path=="/design.zip")
    def do_GET(self):self.get()
    def do_HEAD(self):self.get(True)
    def do_POST(self):self.respond(b"Read-only demo",405,"text/plain")
    def do_PUT(self):self.do_POST()
    def do_DELETE(self):self.do_POST()
    def do_PATCH(self):self.do_POST()
if __name__=="__main__":ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8081"))),Handler).serve_forever()
