"""Exercise the real HTTP parser and SQLite transactions without a network port."""
import io
import json
import math
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from vigil import model, store
from vigil.server import Handler

SAMPLE = dict(user="u01", device="Windows", country="Brazil", failures=5, hour=0)


class TestDetector(unittest.TestCase):
    def test_zero_logit_is_half(self):
        self.assertEqual(model.probability([0]*5, (1, 1, 1, 0)), 0.5)

    def test_no_predicted_positive(self):
        r = model.metrics([(0, 1), (0, 0)], 50)
        self.assertEqual((r["precision"], r["recall"], r["f1"]), (0, 0, 0))

    def test_threshold_equality_counts(self):
        r = model.metrics([(50, 1), (50, 0), (30, 0), (20, 1)], 50)
        self.assertEqual((r["tp"], r["fp"], r["tn"], r["fn"]), (1, 1, 1, 1))

    def test_midnight_and_saturation(self):
        profile = dict(model.PROFILES["u01"], hour=23)
        with patch.dict(model.PROFILES, u01=profile):
            event = store.validate(dict(SAMPLE, hour=1, failures=90))
            self.assertEqual(model.features(event)[2:], (0, 1))
            self.assertEqual(model.features(store.validate(dict(SAMPLE, hour=5)))[2], 1)

    def test_generator_has_no_label_feature(self):
        rows = list(model.generate())
        self.assertEqual(len(rows), 4906)
        self.assertEqual(set(rows[0][1]), {"at", "country", "device", "failures", "user"})
        self.assertTrue(all(0 <= d < 42 for d, _, _ in rows))

    def test_training_is_reproducible(self):
        rows = [((1, 0, 1, 0), 1), ((0, 0, 0, 0), 0)]
        self.assertEqual(model.fit(rows), model.fit(rows))
        self.assertGreater(model.fit(rows)[1], 0)


class MemoryConnection:
    def __init__(self, raw):
        self.raw = io.BytesIO(raw)
        self.output = bytearray()

    def makefile(self, *args, **kwargs):
        return self.raw

    def sendall(self, raw):
        self.output.extend(raw)


class TestApplication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "test.db"
        cls.report = store.initialize(cls.path)
        cls.server = SimpleNamespace(server_port=8765, db=cls.path, report=cls.report)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def call(self, url, data=None, *, raw=None, media="application/json", origin=None):
        method = "GET" if data is None and raw is None else "POST"
        body = raw if raw is not None else (b"" if data is None else json.dumps(data).encode())
        headers = [f"{method} {url} HTTP/1.1", "Host: 127.0.0.1:8765",
                   f"Content-Type: {media}", f"Content-Length: {len(body)}"]
        if origin:
            headers.append(f"Origin: {origin}")
        req = MemoryConnection(("\r\n".join(headers)+"\r\n\r\n").encode()+body)
        with patch.object(Handler, "log_message"):
            Handler(req, ("127.0.0.1", 1), self.server)
        head, payload = bytes(req.output).split(b"\r\n\r\n", 1)
        if b"application/json" in head:
            payload = json.loads(payload)
        return int(head.split()[1]), payload

    def test_static_assets(self):
        for p in ["/", "/app.css", "/app.js", "/favicon.svg"]:
            status, body = self.call(p)
            self.assertEqual(status, 200)
            self.assertTrue(body)
        self.assertEqual(self.call("/vigil.db")[0], 404)

    def test_health_and_options(self):
        self.assertEqual(self.call("/api/health"), (200, {"ok": True}))
        self.assertEqual(len(self.call("/api/options")[1]["users"]), 48)

    def test_report(self):
        r = self.call("/api/report")[1]
        self.assertEqual(r["sizes"], [3323, 797, 786])
        self.assertEqual(r["test"], r["curve"][r["threshold"]-1])
        self.assertGreater(r["test"]["f1"], r["baseline"]["f1"])
        self.assertTrue(all(math.isfinite(w) for w in r["weights"]))
        self.assertEqual(r["test"]["tp"]+r["test"]["fn"], 54)

    def test_validation_threshold_and_holdout(self):
        val = [(model.score(self.report["weights"], e), y)
               for d, e, y in model.generate() if 28 <= d < 35]
        self.assertEqual(self.report["validation"]["f1"],
                         max(model.metrics(val, t)["f1"] for t in range(1, 100)))
        test = [e for e in self.call("/api/events")[1] if e["source"] == "test"]
        self.assertEqual(len(test), 786)
        self.assertTrue(all("2026-12-10" <= e["at"] < "2026-12-17" for e in test))

    def test_invalid_events(self):
        for data in [dict(SAMPLE, failures=True), dict(SAMPLE, hour=-1), dict(SAMPLE, password="x"),
                     dict(SAMPLE, country=[]), [], {}, dict(SAMPLE, user="unknown"),
                     dict(SAMPLE, failures=101), dict(SAMPLE, hour=24)]:
            with self.subTest(data=data):
                self.assertEqual(self.call("/api/events", data)[0], 400)

    def test_rejects_bad_requests(self):
        self.assertEqual(self.call("/api/events", raw=b"{")[0], 400)
        self.assertEqual(self.call("/api/events", raw=b"a"*4100)[0], 413)
        self.assertEqual(self.call("/api/events", SAMPLE, media="text/plain")[0], 415)
        self.assertEqual(self.call("/api/events", SAMPLE, origin="https://example.org")[0], 403)

    def test_missing_event(self):
        self.assertEqual(self.call("/api/events/999999")[0], 404)
        self.assertEqual(self.call("/api/events/999999/review", {"status":"confirmed","version":0})[0], 404)

    def test_score_and_reopen(self):
        code, row = self.call("/api/events", SAMPLE)
        self.assertEqual(code, 201)
        self.assertEqual(row["score"], model.score(self.report["weights"], row))
        self.assertEqual(row["source"], "simulation")
        url = f"/api/events/{row['id']}"
        for i, state in enumerate(["dismissed", "open", "confirmed"]):
            code, changed = self.call(url+"/review", {"status":state,"version":i})
            self.assertEqual(code, 200)
            self.assertEqual(changed["status"], state)
        self.assertEqual(len(self.call(url)[1]["history"]), 3)
        self.assertEqual(self.call(url+"/review", {"status":"open","version":0})[0], 409)

    def test_invalid_review(self):
        url = "/api/events/1/review"
        self.assertEqual(self.call(url, {"status":"changed","version":0})[0], 400)
        self.assertEqual(self.call(url, {"status":"open","version":0})[0], 409)

    def test_initialize_twice_preserves_records(self):
        row = store.simulate(self.path, SAMPLE, self.report)
        before = len(store.events(self.path, self.report))
        loaded = store.initialize(self.path)
        self.assertEqual(len(store.events(self.path, loaded)), before)
        self.assertEqual(store.details(self.path, row["id"], loaded), row)

    def test_two_reviewers_only_one_wins(self):
        row = store.simulate(self.path, SAMPLE, self.report)

        def attempt(status):
            try:
                store.review(self.path, row["id"], {"status":status,"version":0}, self.report)
                return 200
            except store.Problem as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, ["confirmed","dismissed"])), [200,409])
        self.assertEqual(len(store.details(self.path, row["id"], self.report)["history"]), 1)
