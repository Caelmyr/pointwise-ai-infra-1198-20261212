"""Small standard-library HTTP interface over the shared workbench."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import parse_qs, urlparse


ROUTES = (
    ("GET", "/healthz"),
    ("GET", "/routes"),
    ("POST", "/v1/lots"),
    ("POST", "/v1/observations"),
    ("GET", "/v1/report"),
    ("POST", "/v1/close"),
    ("GET", "/v1/closure"),
    ("POST", "/v1/release"),
    ("GET", "/v1/audit"),
    ("GET", "/v1/snapshot"),
)


def handler_for(workbench):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def send_json(self, status, payload):
            body = json.dumps(
                payload, ensure_ascii=False, sort_keys=True
            ).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def request_payload(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1_048_576:
                raise ValueError("request body is too large")
            value = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(value, dict):
                raise ValueError("request must be an object")
            return value

        def lot_from_query(self):
            query = parse_qs(urlparse(self.path).query)
            values = query.get("lot")
            if not values or not values[0].strip():
                raise ValueError("lot query parameter is required")
            return values[0].strip()

        def do_GET(self):
            try:
                if self.path == "/healthz":
                    return self.send_json(200, {"status": "ok"})
                if self.path == "/routes":
                    return self.send_json(200, {"routes": [
                        {"method": method, "path": path}
                        for method, path in ROUTES
                    ]})
                if self.path.startswith("/v1/report"):
                    lot = self.lot_from_query()
                    return self.send_json(200, workbench.report(lot).payload())
                if self.path.startswith("/v1/closure"):
                    lot = self.lot_from_query()
                    return self.send_json(
                        200, {"lot": lot, "closure": workbench.closure(lot)}
                    )
                if self.path.startswith("/v1/audit"):
                    lot = self.lot_from_query()
                    return self.send_json(200, workbench.audit(lot))
                if self.path.startswith("/v1/snapshot"):
                    lot = self.lot_from_query()
                    return self.send_json(200, workbench.snapshot(lot))
                return self.send_json(404, {"error": "not found"})
            except Exception as error:
                return self.send_json(400, {"error": str(error)})

        def do_POST(self):
            try:
                data = self.request_payload()
                if self.path == "/v1/lots":
                    result = workbench.configure(
                        data["lot"],
                        data["expected_vessels"],
                        data.get("recipe_version", 9),
                        data.get("minimum_samples", 2),
                        data.get("settlement", "whole"),
                    )
                elif self.path == "/v1/observations":
                    result = workbench.ingest(data["observations"])
                elif self.path == "/v1/close":
                    result = workbench.close_lot(data["lot"])
                elif self.path == "/v1/release":
                    result = workbench.release(
                        data["claim_id"],
                        data["target_lot"],
                        data["recipe_version"],
                    )
                else:
                    return self.send_json(404, {"error": "not found"})
                return self.send_json(200, result)
            except Exception as error:
                return self.send_json(400, {"error": str(error)})

    return Handler


def serve(workbench, host="127.0.0.1", port=24362):
    server = ThreadingHTTPServer((host, port), handler_for(workbench))
    try:
        server.serve_forever()
    finally:
        server.server_close()

