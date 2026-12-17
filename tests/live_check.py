"""Optional live smoke test. Requires a machine that permits loopback connections."""
import json
import sys
import tempfile
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vigil.server import create_server


def run():
    with tempfile.TemporaryDirectory() as tmp:
        with create_server(Path(tmp) / "check.db", port=0) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"

            def call(path, body=None):
                raw = json.dumps(body).encode() if body is not None else None
                req = Request(url + path, data=raw, headers={"Content-Type": "application/json"})
                with urlopen(req, timeout=4) as result:
                    return json.load(result)

            try:
                assert call("/api/health")["ok"]
                event = call("/api/events", dict(user="u01", hour=0, failures=5,
                                                 country="Brazil", device="Windows"))
                assert event["score"] == 91.43
                target = "/api/events/" + str(event["id"])
                call(target + "/review", {"version": 0, "status": "confirmed"})
                assert call(target)["history"][0]["status"] == "confirmed"
                print("Live check passed.")
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    run()
