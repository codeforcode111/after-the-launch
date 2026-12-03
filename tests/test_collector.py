import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
from collector.metrics import summarize
from collector.normalize import number, reading
from collector.providers import GT, Provider
from collector.publish import publish
from collector.replay import FIXTURE, main as replay
from collector.store import connect, insert
from collector.tick import freeze, instant, record_batch


class Metrics(unittest.TestCase):
    def test_four_pool_contract(self):
        pairs = list(zip([500, 0, 1500, 2000], [1500, 0, None, 800]))
        result = summarize(pairs, 1000)
        self.assertEqual(
            [
                result[k]
                for k in (
                    "A",
                    "B",
                    "U",
                    "N",
                    "lower",
                    "upper",
                    "known_only",
                    "coverage",
                    "pair_count",
                )
            ],
            [1, 2, 1, 4, 0.25, 0.5, 1 / 3, 0.75, 2],
        )
        result = summarize(pairs, 1000, "baseline_above")
        self.assertEqual(
            [result[k] for k in ("A", "B", "U", "N", "lower", "upper")],
            [0, 1, 1, 2, 0, 0.5],
        )

    def test_unknown_and_empty(self):
        self.assertIsNone(summarize([], 500)["upper"])
        self.assertIsNone(summarize([(1, None)], 500)["known_only"])
        self.assertEqual(summarize([(0, 500)], 500)["pair_count"], 0)

    def test_normalization(self):
        for v in (None, "", True, False, "NaN", "-0.1", "inf", {}, []):
            self.assertIsNone(number(v))
        self.assertEqual(number("0.0"), 0)
        self.assertEqual(reading(None)["read_status"], "missing_row")
        self.assertEqual(
            reading({"attributes": {"reserve_in_usd": None}})["read_status"], "null"
        )
        self.assertEqual(
            reading({"attributes": {"reserve_in_usd": "bad"}})["read_status"], "invalid"
        )


class Transport(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raw = Path(self.temp.name) / "raw"
        self.events = []

    def record(self, e):
        self.events.append(e)
        return len(self.events)

    def test_modes(self):
        for access, host, headers in (
            ("", "api.", {}),
            ("demo:mock", "api.", {"x-cg-demo-api-key": "mock"}),
            ("analyst:mock", "pro-api.", {"x-cg-pro-api-key": "mock"}),
        ):
            p = Provider(access, self.raw, self.record)
            with patch(
                "collector.providers.httpx.get",
                return_value=httpx.Response(200, json={"data": []}),
            ) as get:
                p.discover(None)
            self.assertEqual(get.call_args.kwargs["headers"], headers)
            self.assertTrue(get.call_args.args[0].startswith("https://" + host))
            self.assertNotIn("mock", str(self.events))
        with self.assertRaises(ValueError):
            Provider("foo:mock", self.raw, self.record)

    def test_auth_fallback(self):
        p = Provider("", self.raw, self.record)
        with (
            patch("collector.providers.time.sleep"),
            patch(
                "collector.providers.httpx.get",
                side_effect=[
                    httpx.Response(401),
                    httpx.Response(200, json={"data": []}),
                ],
            ),
        ):
            event, rows = p.discover(None)
        self.assertEqual((event["provider"], rows), ("gt-keyless", []))
        self.assertEqual(self.events[0]["error_class"], "http_401")

    def test_rate_limit(self):
        import time

        p = Provider("", self.raw, self.record)
        with patch(
            "collector.providers.httpx.get",
            return_value=httpx.Response(429, headers={"Retry-After": "120"}),
        ) as get:
            event, rows = p.discover(time.time() + 10)
        self.assertEqual(get.call_count, 1)
        self.assertIsNone(rows)
        self.assertEqual(event["error_class"], "http_429")
        self.assertGreater(
            Provider("", self.raw, self.record).next_at, time.time() + 115
        )
        body = gzip.decompress(
            (self.raw / (event["body_sha256"] + ".json.gz")).read_bytes()
        )
        self.assertEqual(hashlib.sha256(body).hexdigest(), event["body_sha256"])

    def test_missing_and_size(self):
        p = Provider("", self.raw, self.record)
        with self.assertRaises(ValueError):
            p.multi(["a"] * 21, None)
        with patch("collector.providers.httpx.get", return_value=httpx.Response(404)):
            e, _ = p.multi(["a"], None)
        self.assertTrue(e["sanitized_url"].startswith(GT))
        self.assertEqual(e["error_class"], "http_404")


class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.db = connect(self.base)
        self.addCleanup(self.db.close)
        f = json.loads(FIXTURE.read_bytes())
        e = f["events"][0]["event"]
        self.rows = f["events"][0]["rows"][:4]
        self.e = e
        self.t = instant(e["response_at"])
        insert(self.db, "fetch_event", e)
        freeze(self.db, "test", e["request_at"], e, self.rows + [self.rows[0], {}])

    def test_fixed_membership(self):
        c = self.db.execute("SELECT * FROM cohort").fetchone()
        self.assertEqual((c["N"], c["duplicate_count"], c["invalid_count"]), (4, 1, 1))
        freeze(self.db, "next", self.e["request_at"], self.e, self.rows)
        self.assertEqual(
            self.db.execute("SELECT N FROM cohort WHERE id='next'").fetchone()[0], 0
        )

    def test_first_valid_late_and_missing(self):
        target = self.t + timedelta(hours=1)
        end = target + timedelta(minutes=10)
        addresses = [r["attributes"]["address"] for r in self.rows]
        for i, (minutes, values) in enumerate(
            [(0, [1500, 0, None]), (3, [200, None, None]), (11, [800, 800, 800, 800])],
            2,
        ):
            rows = [
                {"attributes": {"address": addr, "reserve_in_usd": value}}
                for addr, value in zip(addresses, values)
            ]
            e = dict(
                self.e,
                id=i,
                response_at=(target + timedelta(minutes=minutes)).isoformat(),
            )
            insert(self.db, "fetch_event", e)
            record_batch(self.db, "test", 1, target, e, rows[::-1], addresses, end)
        publish(
            self.db,
            self.base,
            self.base / "public",
            (end + timedelta(seconds=1)).isoformat(),
        )
        summary = self.db.execute(
            "SELECT A,B,U FROM summary WHERE h=1 AND T=1000 AND universe='all'"
        ).fetchone()
        self.assertEqual(tuple(summary), (1, 1, 2))
        reasons = set(
            r[0] for r in self.db.execute("SELECT read_status FROM observation")
        )
        self.assertTrue({"missing_row", "late", "null", "ok"}.issubset(reasons))

    def test_real_replay(self):
        replay()
