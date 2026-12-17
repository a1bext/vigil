"""Run with python3 app.py, then open the address printed below."""
import argparse
import json
import webbrowser
from pathlib import Path
from vigil.model import train
from vigil.server import create_server


def main():
    parser = argparse.ArgumentParser(description="Vigil • local sign-in anomaly lab")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--database", type=Path, default=Path(__file__).with_name("vigil.db"))
    parser.add_argument("--open", action="store_true", help="Open a browser after starting")
    parser.add_argument("--evaluate", action="store_true", help="Refit, report and exit without writing")
    args = parser.parse_args()
    if args.evaluate:
        report, _ = train()
        report.pop("curve")
        print(json.dumps(report, indent=2))
        return
    with create_server(args.database, args.port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Vigil is running at {url}   Press Ctrl+C to stop.", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
