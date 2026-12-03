"""Offline publication gate. Run with python3 -m collector.verify_site web/dist."""
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

from .verify_audit import verify

SECRET = re.compile(rb"CG-[A-Za-z0-9_-]{18,}|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|"
                    rb"(?:gh[pousr]_|github_pat_)[a-zA-Z0-9_]{20,}|"
                    rb"(?i:Bearer\s+[a-z0-9_./+=-]{12,}|(?:api[_-]?key|access_token)=[^ &\"'<>]{8,})")


def inspect_public(name, blob):
    path = Path(name)
    if (path.is_absolute() or any(p.startswith(".") or p in {"state", "node_modules"} for p in path.parts)
            or path.suffix not in {".html", ".js", ".css", ".zip", ".json", ".csv", ".svg", ".png"}):
        raise ValueError("Unexpected public file")
    if SECRET.search(blob):
        raise ValueError("Credential pattern found")
    if path.suffix == ".zip":
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for entry in archive.namelist():
                inspect_public(entry, archive.read(entry))


def verify_site(dist):
    public = dist / "data/v1"
    m = json.loads((public / "manifest.json").read_bytes())
    for name, digest in m["hashes"].items():
        if hashlib.sha256((public / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Publication digest mismatch")
    count = 0
    for cohort, info in m["phase2"]["cohorts"].items():
        for entry in info["cards"].values():
            path = public / entry["archive"]
            with zipfile.ZipFile(path) as archive:
                manifest_hash = hashlib.sha256(archive.read("manifest.json")).hexdigest()
            if (hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]
                    or manifest_hash != entry["manifest_sha256"]
                    or verify(path) != json.loads((public / entry["path"]).read_bytes())
                    or not (dist / "embed/cohort" / cohort / entry["revision"] / "index.html").is_file()):
                raise ValueError("Audit and release disagree")
            count += 1
    for file in dist.rglob("*"):
        if file.is_symlink():
            raise ValueError("Unexpected symbolic link")
        if file.is_file():
            inspect_public(str(file.relative_to(dist)), file.read_bytes())
    print(f"Verified {len(m['hashes'])} hashes, {count} audit revisions and public file scan")


if __name__ == "__main__":
    verify_site(Path(sys.argv[1]))
