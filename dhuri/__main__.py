"""Commands: python -m dhuri <command>. Every one writes a run report to data/runs.json."""
import argparse
import hashlib
import io
import sys
import tarfile

from . import discover, ops
from .core import Run, http, load
from .voice import CACHE

FONTS = ("https://registry.npmjs.org/@expo-google-fonts/poppins/-/poppins-0.4.1.tgz", "de5ee7515fec3f68ce73aea4ceec8dee1d51434a3791bcdf1b994e76385a3c89")
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODELS = {"kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5", "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"}


def setup(run):
    """Download fonts (SIL OFL) and the voice model (Apache-2.0), checking each file's fingerprint."""
    def get(url, digest):
        data = http("GET", url, timeout=600, ok_json=False).content
        if hashlib.sha256(data).hexdigest() != digest:
            raise RuntimeError(f"unexpected contents from {url}")
        return data
    (CACHE / "fonts").mkdir(parents=True, exist_ok=True)
    (CACHE / "models").mkdir(parents=True, exist_ok=True)
    if not (CACHE / "fonts/Poppins-SemiBold.ttf").exists():
        with tarfile.open(fileobj=io.BytesIO(get(*FONTS))) as t:
            for m, w in (("700Bold/Poppins_700Bold.ttf", "Bold"), ("600SemiBold/Poppins_600SemiBold.ttf", "SemiBold")):
                (CACHE / f"fonts/Poppins-{w}.ttf").write_bytes(t.extractfile(f"package/{m}").read())
    for name, digest in MODELS.items():
        if not (CACHE / "models" / name).exists():
            (CACHE / "models" / name).write_bytes(get(KOKORO + name, digest))
    run.r["processed"] = 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dhuri")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup", help="download the voice model")
    sub.add_parser("discover", help="read all RSS feeds")
    sub.add_parser("check-feeds", help="show which feeds work")
    r = sub.add_parser("run", help="make and post one reel")
    r.add_argument("--slot", default="auto", choices=["auto", "morning", "evening", "breaking"])
    r.add_argument("--dry-run", action="store_true", help="make the video but do not post")
    r.add_argument("--force", action="store_true", help="make it even if this slot is already done")
    r.add_argument("--topic", help="use this topic id from config/facts.yml")
    sub.add_parser("pending", help="is there new breaking news?")
    rp = sub.add_parser("repost-instagram", help="send a reel that Instagram rejected, again")
    rp.add_argument("folder", help="where the reel's video file is")
    sub.add_parser("check-meta", help="test the Instagram connection")
    sub.add_parser("analytics", help="update performance numbers")
    sub.add_parser("maintain", help="weekly health check")
    a = ap.parse_args(argv)
    with Run(a.cmd.replace("-", "_")) as run:
        if a.cmd == "setup":
            setup(run)
        elif a.cmd == "discover":
            discover.discover(run)
        elif a.cmd == "check-feeds":
            discover.discover(run)
            for k, v in load("feed-health.json", {}).items():
                print(("OK  " if v["ok"] else "FAIL"), k, v.get("items", ""), v.get("error", ""))
        elif a.cmd == "pending":
            ops.pending(run)
        elif a.cmd == "repost-instagram":
            ops.repost_instagram(run, a.folder)
        elif a.cmd == "run":
            ops.run_slot(run, a.slot, a.dry_run, a.force, a.topic)
        elif a.cmd == "check-meta":
            from .meta import Meta
            m = Meta()
            if m.missing():
                run.error(f"missing: {', '.join(m.missing())}")
            else:
                page, user = m.check_accounts()
                run.note(f"token works for @{user}" + (f" and page {page}" if page else ""))
                run.r["processed"] = 1
        elif a.cmd == "analytics":
            ops.analytics(run)
        elif a.cmd == "maintain":
            ops.maintain(run)
    return 1 if run.r["status"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
