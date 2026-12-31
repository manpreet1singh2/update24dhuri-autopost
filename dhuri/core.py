"""Shared plumbing: config, JSON store, HTTP with retry, run reports."""
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import requests
import yaml

ROOT = Path(os.environ.get("DHURI_ROOT", Path(__file__).parent.parent))
DATA, OUT = ROOT / "data", ROOT / "out"
IST = timezone(timedelta(hours=5, minutes=30))
SECRET = re.compile(r"(EAA[\w-]{8,}|AIza[\w-]{20,}|sk-[\w-]{8,}|gh[pousr]_\w{8,}|(?<=access_token=)[^&\s\"']+)")


def now():
    return datetime.now(IST)


def iso(dt=None):
    return (dt or now()).isoformat(timespec="seconds")


def parse_dt(s):
    dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)


@lru_cache(maxsize=None)      # read once: the renderer asks on every frame
def config(name):
    return yaml.safe_load((Path(__file__).parent.parent / "config" / f"{name}.yml").read_text(encoding="utf-8"))


def load(path, default=None):
    path = DATA / path
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(path, obj):
    path = DATA / path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def redact(text):
    return SECRET.sub("[redacted]", str(text))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


class HttpError(RuntimeError):
    def __init__(self, msg, status=None, body=None):
        super().__init__(redact(msg))
        self.status, self.body = status, body or {}


UA = {"User-Agent": "Update24Dhuri/1.0"}


def http(method, url, retries=3, backoff=1.5, timeout=60, ok_json=True, **kw):
    """Retries connection errors, 429 and 5xx with exponential backoff. Other errors fail at once."""
    kw["headers"] = {**UA, **kw.get("headers", {})}
    err = None
    for i in range(retries + 1):
        try:
            r = requests.request(method, url, timeout=timeout, **kw)
            if r.status_code < 400:
                return r.json() if ok_json else r
            try:
                body = r.json()
            except ValueError:
                body = {}
            err = HttpError(f"{method} {url.split('?')[0]} -> HTTP {r.status_code} {json.dumps(body)[:300] or r.text[:200]}", r.status_code, body)
            if r.status_code != 429 and r.status_code < 500:
                raise err
            try:
                wait = float(r.headers.get("Retry-After") or 0)
            except ValueError:    # the header may also be a date
                wait = 0
        except (requests.ConnectionError, requests.Timeout) as e:
            err, wait = HttpError(f"{method} {url.split('?')[0]} -> {type(e).__name__}"), 0
        if i < retries:
            time.sleep(min(60, max(wait, backoff * 2 ** i)))
    raise err


class Run:
    """Records what a workflow did. A failure is written down and re-raised, never swallowed."""

    def __init__(self, name):
        self.r = {"workflow": name, "status": "started", "started": iso(), "processed": 0, "published": 0,
                  "cost_usd": 0.0, "notes": [], "errors": []}

    def __enter__(self):
        print(f"[{self.r['workflow']}] started")
        return self

    def note(self, msg):
        self.r["notes"].append(redact(msg))
        print(" -", redact(msg))

    def error(self, msg):
        self.r["errors"].append(redact(msg))
        print(" ! ", redact(msg))

    def skip(self, why):
        self.r["status"] = "skipped"
        self.note(f"skipped: {why}")

    def __exit__(self, kind, exc, tb):
        if exc:
            self.r["errors"].append(redact(f"{kind.__name__}: {exc}"))
        if exc or self.r["errors"]:
            self.r["status"] = "failed" if exc or not self.r["processed"] else "completed_with_errors"
        elif self.r["status"] == "started":
            self.r["status"] = "completed"
        self.r["finished"] = iso()
        log = load("runs.json", [])
        save("runs.json", (log + [self.r])[-200:])
        line = f"[{self.r['workflow']}] {self.r['status']}: {self.r['processed']} processed, {self.r['published']} published, ${self.r['cost_usd']:.4f}"
        print(line)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"### {line}\n" + "".join(f"- {n}\n" for n in self.r["notes"]) + "".join(f"- **error** {n}\n" for n in self.r["errors"]))
        return False
