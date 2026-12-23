"""Local dashboard API for UI work: the spreadsheet imported into in-memory tables, no auth, localhost only.

  .venv/bin/python -m scripts.dev_api "Step Challenge 2025.xlsx"          # → http://127.0.0.1:8787/api/...
  (cd web && VITE_API_TARGET=http://127.0.0.1:8787 VITE_DEV_FAKE_AUTH=1 npm run dev)
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scripts.import_sheet import read_sheet


def load(path: str) -> None:
    from stepchallenge import people
    from stepchallenge.domain import ledger

    data = read_sheet(path)
    first = next(iter(data.values()))
    for i, (n, d) in enumerate(zip(first["names"], first["divisors"], strict=True)):
        people.put(people.Person(key=n.lower(), name=n, divisor=d, order=i, emails=(f"{n.lower()}@dev",)))
    for year, sheet in data.items():
        keys = [n.lower() for n in sheet["names"]]
        ledger.set_divisors(year, dict(zip(keys, sheet["divisors"], strict=True)))
        for row in sheet["rows"]:
            for k, steps in zip(keys, row["steps"], strict=True):
                if steps is not None:
                    ledger.set_entry(k, row["week_end"], steps, source="sheet", by="import", op=f"i/{row['week_end']}/{k}")


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        from stepchallenge import people
        from stepchallenge.handlers import web_api

        try:
            body, status = web_api.route("GET", self.path.split("?")[0], people.all_people()[0]), 200
        except web_api.HttpError as e:
            body, status = {"error": str(e)}, e.status
        raw = json.dumps(body, default=str).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    load(sys.argv[1])
    print("dev api on http://127.0.0.1:8787")
    ThreadingHTTPServer(("127.0.0.1", 8787), H).serve_forever()
