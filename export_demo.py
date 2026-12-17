"""Bundle a fresh synthetic run into a self-contained, offline HTML demo."""
import json
import sys
import tempfile
from pathlib import Path

from vigil import store
from vigil.server import ROOT


def export(path):
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "fresh.db"
        report = store.initialize(db)
        data = {"report": report, "events": store.events(db, report), "options": store.options()}
    read = lambda name: (ROOT / name).read_text(encoding="utf-8")
    html = read("index.html")
    import base64
    logo = base64.b64encode((ROOT / "favicon.svg").read_bytes()).decode()
    html = html.replace("/favicon.svg", "data:image/svg+xml;base64," + logo)
    html = html.replace('<link rel="stylesheet" href="/app.css">', '<style>'+read("app.css")+'</style>')
    data_json = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    script = "<script>window.VIGIL_DATA="+data_json+";</script><script>"+read("app.js")+"</script>"
    html = html.replace('<script src="/app.js"></script>', script)
    Path(path).write_text(html, encoding="utf-8")


if __name__ == "__main__":
    export(sys.argv[1] if len(sys.argv) > 1 else "Vigil.html")
