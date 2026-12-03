"""HTTP adapters. Only request headers carry credentials."""

import gzip
import hashlib
import os
import random
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx

GT = "https://api.geckoterminal.com/api/v2/networks/solana"


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def configured_access():
    access = os.getenv("COINGECKO_ACCESS", "")
    mode = os.getenv("COINGECKO_ACCESS_MODE", "")
    path = os.getenv("COINGECKO_API_KEY_FILE", "")
    if not (mode or path):
        return access
    if access or mode not in ("analyst", "demo") or not path:
        raise ValueError("Invalid collector credential configuration")
    try:
        key = Path(path).read_text().strip()
    except (OSError, UnicodeError):
        raise ValueError("Collector credential file unavailable") from None
    if not key or any(c.isspace() for c in key) or not key.isascii():
        raise ValueError("Invalid collector credential file")
    return mode + ":" + key


class Provider:
    def __init__(self, access, raw, record, latest=None):
        self.mode, _, key = access.partition(":")
        if access and (
            self.mode not in ("demo", "analyst") or not key or key.strip() != key
        ):
            raise ValueError("Invalid COINGECKO_ACCESS format")
        self.mode = self.mode or "keyless"
        host = "pro-api" if self.mode == "analyst" else "api"
        self.cg = f"https://{host}.coingecko.com/api/v3/onchain/networks/solana"
        self.headers = {}
        if key:
            name = "pro" if self.mode == "analyst" else "demo"
            self.headers[f"x-cg-{name}-api-key"] = key
        self.raw, self.record = Path(raw), record
        self.raw.mkdir(parents=True, exist_ok=True)
        self.throttle_file = self.raw.parent / "throttle-until"
        self.multi_forbidden = False
        self.next_at = datetime.fromisoformat(latest).timestamp() + 10 if latest else 0

        if self.throttle_file.exists():
            self.next_at = max(self.next_at, float(self.throttle_file.read_text()))

    def get(self, kind, url, requested=0, deadline=None):
        gt = url.startswith(GT + "/")
        if not gt and not url.startswith(self.cg + "/"):
            raise ValueError("Unsupported endpoint")
        for attempt in range(3):
            if deadline and max(time.time(), self.next_at) >= deadline:
                return None, None
            time.sleep(max(0, self.next_at - time.time()))
            start = now()
            status = digest = err = data = None
            retry = 0
            try:
                response = httpx.get(
                    url, headers={} if gt else self.headers, timeout=10
                )
                end = now()
                status = response.status_code
                body = response.content
                digest = hashlib.sha256(body).hexdigest()
                target = self.raw / (digest + ".json.gz")
                if not target.exists():
                    tmp = target.with_suffix(".tmp")
                    tmp.write_bytes(gzip.compress(body, mtime=0))
                    tmp.replace(target)
                if status == 200:
                    data = response.json()["data"]
                    if kind == "ohlcv":
                        data = data["attributes"]["ohlcv_list"]
                    if not isinstance(data, list):
                        raise ValueError()
                else:
                    err = f"http_{status}"
                if status == 429:
                    header = response.headers.get("Retry-After", "0")
                    try:
                        retry = float(header)
                    except ValueError:
                        try:
                            retry = (
                                parsedate_to_datetime(header).timestamp() - time.time()
                            )
                        except (TypeError, ValueError):
                            pass
                    retry = max(60 * 2**attempt, retry) + random.random() * 3
            except httpx.RequestError as exc:
                end, err = now(), type(exc).__name__
            except (ValueError, KeyError, TypeError):
                data, err = None, "invalid_schema"
            event = dict(
                kind=kind,
                provider="gt-keyless" if gt else "cg-" + self.mode,
                sanitized_url=url,
                request_at=start,
                response_at=end,
                http_status=status,
                body_sha256=digest,
                error_class=err,
                requested_n=requested,
                returned_n=len(data) if data is not None else 0,
            )
            if status in (500, 502, 503, 504) or status is None:
                retry = 10 * 2**attempt + random.random() * 3
            event["id"] = self.record(event.copy())
            self.next_at = time.time() + max(10, retry)
            if status == 429:
                path = self.throttle_file.with_suffix(".tmp")
                path.write_text(str(self.next_at))
                path.replace(self.throttle_file)
            if not (status == 429 or status in (500, 502, 503, 504) or status is None):
                break
            if deadline and self.next_at >= deadline:
                break
        return event, data

    def discover(self, deadline):
        event, rows = self.get(
            "discovery", self.cg + "/new_pools?page=1", deadline=deadline
        )
        if (
            rows is None
            and event
            and event["http_status"] in (401, 403)
            and self.mode == "keyless"
        ):
            return self.get("discovery", GT + "/new_pools?page=1", deadline=deadline)
        return event, rows

    def multi(self, addresses, deadline):
        if not 0 < len(addresses) <= 20:
            raise ValueError("Expected 1–20 addresses")
        root = GT if self.mode == "keyless" or self.multi_forbidden else self.cg
        route = "/pools/multi/" + ",".join(addresses)
        if self.mode == "analyst" and root != GT:
            route += "?include_composition=true"
        event, rows = self.get("multi", root + route, len(addresses), deadline)
        if root != GT and event and event["http_status"] in (401, 403):
            self.multi_forbidden = True
            return self.get("multi", GT + route.split("?")[0], len(addresses), deadline)
        return event, rows
