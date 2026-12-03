import copy
import io
import json
import os
import tempfile
import unittest
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

from collector.evidence import family, labels, window_status
from collector.media import archive, matrix
from collector.providers import configured_access
from collector.publish import publish
from collector.replay import FIXTURE
from collector.rpc import check
from collector.schedule import FIRST, SLOTS, calendar
from collector.store import connect, insert
from collector.tick import freeze, instant, record_batch
from collector.verify_audit import verify


def make_ledger(directory, values=(1500, 0, None, 800), bases=(500, 0, 1500, 2000)):
    # Private test database only. Never use as a live publication source.
    fixture = json.loads(FIXTURE.read_bytes())["events"][0]
    rows = copy.deepcopy(fixture["rows"][: len(bases)])
    for r, b, venue in zip(rows, bases, ("pumpswap", "pump-fun", "new-id", None)):
        r["attributes"]["reserve_in_usd"] = b
        r["relationships"] = {"dex": {"data": {"id": venue}}}
    db = connect(directory)
    e = fixture["event"]
    insert(db, "fetch_event", e)
    freeze(db, "test", e["request_at"], e, rows)
    t = instant(e["response_at"]) + timedelta(hours=1)
    event = dict(
        e, id=2, kind="multi", response_at=(t + timedelta(seconds=5)).isoformat()
    )
    insert(db, "fetch_event", event)
    addrs = [r["attributes"]["address"] for r in rows]
    response = [
        dict(attributes=dict(address=a, reserve_in_usd=v))
        for a, v in zip(addrs, values)
    ]
    record_batch(db, "test", 1, t, event, response, addrs, t + timedelta(minutes=10))
    return db, (t + timedelta(minutes=11)).isoformat()


class Reports(unittest.TestCase):
    def test_release_and_one_byte_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d)
            db, stamp = make_ledger(state)
            public = state / "public" / "data" / "v1"
            publish(db, state, public, stamp)

            def blobs():
                return {
                    p.relative_to(public): p.read_bytes()
                    for p in public.rglob("*")
                    if p.is_file()
                }

            original = blobs()
            publish(db, state, public, stamp)
            self.assertEqual(original, blobs())
            manifest = json.loads((public / "manifest.json").read_bytes())
            entries = manifest["phase2"]["cohorts"]["test"]["cards"]
            self.assertEqual(len(entries), 6)
            for entry in entries.values():
                path = public / entry["archive"]
                card = verify(path)
                self.assertEqual(
                    card, json.loads((public / entry["path"]).read_bytes())
                )
                self.assertTrue(
                    (
                        public.parent.parent
                        / "embed/cohort/test"
                        / card["revision"]
                        / "index.html"
                    ).exists()
                )
                self.assertEqual(sum(v["N"] for v in card["venues"]), card["N"])
                if card["T"] == 1000 and card["universe"] == "all":
                    self.assertEqual(
                        [
                            card[k]
                            for k in (
                                "A",
                                "B",
                                "U",
                                "lower",
                                "upper",
                                "width_pp",
                                "known_only",
                            )
                        ],
                        [1, 2, 1, 0.25, 0.5, 25, 1 / 3],
                    )
                with zipfile.ZipFile(path) as z:
                    files = {n: z.read(n) for n in z.namelist()}
                files["cohort_t0.csv"] = b"X" + files["cohort_t0.csv"][1:]
                with self.assertRaisesRegex(ValueError, "digest"):
                    verify(io.BytesIO(archive(files)))
            db.close()

    def test_all_unknown_all_known_and_empty(self):
        for values, bases, want in [
            ([None] * 3, [1] * 3, (0, 1, 100)),
            ([0, 500, 500], [1] * 3, (2 / 3, 2 / 3, 0)),
            ([], [], (None, None, None)),
            ([None, 1, 1], [1] * 3, (0, 1 / 3, 100 / 3)),
        ]:
            with self.subTest(values=values), tempfile.TemporaryDirectory() as d:
                state = Path(d)
                db, stamp = make_ledger(state, values, bases)
                public = state / "public"
                publish(db, state, public, stamp)
                zip_path = next(public.glob("releases/test-1-500-all-*/audit.zip"))
                card = verify(zip_path)
                self.assertEqual(
                    tuple(card[k] for k in ("lower", "upper", "width_pp")), want
                )
                db.close()

    def test_schedule_and_states(self):
        self.assertEqual(len(matrix({}, FIRST.isoformat())), 8)
        self.assertEqual(len(SLOTS), 7)
        self.assertFalse(
            any(
                FIRST + timedelta(hours=1) <= t < FIRST + timedelta(hours=2)
                for t in calendar()
            )
        )
        w = dict(target_at=FIRST.isoformat(), status="pending")
        self.assertEqual(window_status([], w, FIRST.isoformat()), "collecting")
        self.assertEqual(
            window_status([], w, (FIRST - timedelta(seconds=1)).isoformat()), "not_due"
        )
        self.assertEqual(
            window_status([{"obs": {}}], dict(w, status="mature"), FIRST.isoformat()),
            "missed",
        )

    def test_families_and_flags(self):
        self.assertEqual(
            [
                family(x)
                for x in (
                    "pumpswap",
                    "pump-fun",
                    "unexpected",
                    None,
                    "raydium-clmm",
                    "meteora-dbc",
                    "orca",
                )
            ],
            ["PumpSwap", "Other", "Other", "Unknown DEX", "Raydium", "Meteora", "Orca"],
        )
        obs = dict(reserve_usd=1000, buys_h1=2, sells_h1=3, volume_h1=100)
        self.assertEqual(labels(5000, obs, 1)["decline"], "flagged")
        self.assertEqual(labels(4999, obs, 1)["decline"], "clear")
        self.assertEqual(labels(None, obs, 1)["decline"], "not assessed")
        self.assertEqual(labels(5000, obs, 6)["decline"], "not assessed")
        for buys, volume, want in [
            (2, 100, "clear"),
            (1, 100, "flagged"),
            (None, 99, "flagged"),
            (None, 100, "not assessed"),
            (1.5, 100, "not assessed"),
            (2, None, "not assessed"),
        ]:
            self.assertEqual(
                labels(5000, dict(obs, buys_h1=buys, volume_h1=volume), 1)["activity"],
                want,
            )

    def test_secret_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "token"
            path.write_text("  test-token\n")
            with patch.dict(
                os.environ,
                dict(
                    COINGECKO_ACCESS="",
                    COINGECKO_ACCESS_MODE="analyst",
                    COINGECKO_API_KEY_FILE=str(path),
                ),
            ):
                self.assertEqual(configured_access(), "analyst:test-token")
                path.unlink()
                with self.assertRaisesRegex(ValueError, "unavailable"):
                    configured_access()


class Rpc(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(
                address=f"address{i:02}",
                reserve_usd=None,
                reasons=["null"],
                reason="null",
                observed_at=FIRST.isoformat(),
            )
            for i in reversed(range(12))
        ]
        self.obj = dict(owner="1" * 32, lamports=0)

    def response(self, code, body):
        return httpx.Response(
            code,
            json=dict(jsonrpc="2.0", **body),
            request=httpx.Request("POST", "https://rpc.invalid"),
        )

    def test_result_mapping(self):
        values = [self.obj, None] * 5
        send = Mock(
            return_value=self.response(
                200, dict(id=1, result=dict(context=dict(slot=12), value=values))
            )
        )
        result = check(self.rows, send)
        self.assertEqual(
            (result["U"], result["eligible"], result["attempted"], result["checked"]),
            (12, 12, 10, 10),
        )
        self.assertEqual(
            result["rows"]["address00"]["status"], "account_present_at_check"
        )
        self.assertEqual(result["rows"]["address01"]["status"], "not_found_at_check")
        self.assertEqual(result["rows"]["address11"]["status"], "not_sampled")
        self.assertEqual(
            send.call_args.kwargs["json"]["params"][0],
            [f"address{i:02}" for i in range(10)],
        )

    def test_failure_is_observational(self):
        sends = [
            Mock(side_effect=httpx.ConnectError("offline")),
            Mock(side_effect=httpx.ReadTimeout("timeout")),
            Mock(return_value=self.response(429, {})),
            Mock(return_value=self.response(200, dict(id=1, error={}))),
            Mock(
                return_value=self.response(
                    200, dict(id=1, result=dict(context=dict(slot=9), value=[None]))
                )
            ),
        ]
        original = copy.deepcopy(self.rows)
        for send in sends:
            result = check(self.rows, send)
            self.assertEqual(
                (result["U"], result["checked"], result["status"]),
                (12, 0, "rpc_unavailable"),
            )
            self.assertEqual(result["rows"]["address00"]["status"], "rpc_unavailable")
            self.assertEqual(self.rows, original)
            send.assert_called_once()

    def test_no_eligible(self):
        send = Mock()
        rows = [dict(r, reasons=["http_429", "null"]) for r in self.rows]
        self.assertEqual(check(rows, send)["status"], "no_eligible_rows")
        send.assert_not_called()


class Operations(unittest.TestCase):
    def test_broken_rpc_does_not_block_publication(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            db, stamp = make_ledger(base)
            (base / "rpc").mkdir()
            (base / "rpc/test-1.json").write_text("truncated")
            publish(db, base, base / "public", stamp)
            card = verify(
                next((base / "public/releases").glob("test-1-1000-all-*/audit.zip"))
            )
            self.assertEqual((card["U"], card["rpc"]["status"]), (1, "rpc_unavailable"))
            db.close()

    def test_final_manifest_seal(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            db, _ = make_ledger(base)
            from collector.schedule import CUTOFF

            public = base / "public"
            publish(db, base, public, CUTOFF.isoformat())
            frozen = (public / "seals/20261213T1200Z.json").read_bytes()
            publish(db, base, public, (CUTOFF + timedelta(days=1)).isoformat())
            self.assertEqual(frozen, (public / "manifest.json").read_bytes())
            db.close()


class Campaign(unittest.TestCase):
    def test_pilot_followup_stays_keyless(self):
        from collector.schedule import PILOT
        from collector.tick import collect

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            fixture = json.loads(FIXTURE.read_bytes())["events"][0]
            event = fixture["event"]
            db = connect(base)
            insert(db, "fetch_event", event)
            freeze(db, PILOT, event["request_at"], event, fixture["rows"])
            with (
                patch("collector.tick.datetime", wraps=type(FIRST)) as clock,
                patch(
                    "collector.tick.configured_access",
                    side_effect=AssertionError("pilot requested credential"),
                ),
                patch("collector.tick.follow") as follow,
            ):
                clock.now.return_value = FIRST + timedelta(hours=1, seconds=16)
                self.assertTrue(collect(db, base, False))
                self.assertEqual(follow.call_args.args[1].mode, "keyless")
                self.assertEqual(follow.call_args.args[3], 1)
            db.close()

    def test_registered_key_file_discovery(self):
        from unittest.mock import patch

        from collector.schedule import cohort_id
        from collector.tick import collect

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            key = base / "key"
            key.write_text("test-only-token\n")
            db = connect(base)
            slot = SLOTS[0]
            fixture = json.loads(FIXTURE.read_bytes())["events"][0]
            event = dict(
                fixture["event"],
                provider="cg-analyst",
                request_at=slot.isoformat(),
                response_at=(slot + timedelta(seconds=30)).isoformat(),
            )

            def discovery(api, deadline):
                self.assertEqual(api.mode, "analyst")
                self.assertEqual(api.headers, {"x-cg-pro-api-key": "test-only-token"})
                insert(db, "fetch_event", event)
                return event, fixture["rows"]

            with (
                patch.dict(
                    os.environ,
                    dict(
                        COINGECKO_ACCESS="",
                        COINGECKO_ACCESS_MODE="analyst",
                        COINGECKO_API_KEY_FILE=str(key),
                    ),
                ),
                patch("collector.tick.datetime", wraps=type(FIRST)) as clock,
                patch("collector.providers.Provider.discover", discovery),
            ):
                clock.now.return_value = slot + timedelta(seconds=10)
                self.assertTrue(collect(db, base, False))
            public = base / "public"
            publish(db, base, public, event["response_at"])
            m = json.loads((public / "manifest.json").read_bytes())
            self.assertEqual(
                (m["cohorts"][0]["id"], m["source_mode"]), (cohort_id(slot), "analyst")
            )
            self.assertFalse(
                any(
                    b"test-only-token" in f.read_bytes()
                    or str(key).encode() in f.read_bytes()
                    for f in public.rglob("*")
                    if f.is_file()
                )
            )
            db.close()
