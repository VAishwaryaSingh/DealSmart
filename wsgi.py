"""Production entry point. Always read-only unless DEMO_MODE=0 is set explicitly,
and serves a throwaway copy of the synthetic demo database."""
import os
import shutil
import tempfile

os.environ.setdefault("DEMO_MODE", "1")
if os.environ["DEMO_MODE"] == "1":
    source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed", "demo.db")
    target = os.path.join(tempfile.mkdtemp(prefix="dealsmart-"), "demo.db")
    shutil.copy(source, target)
    os.environ["DEALSMART_DB"] = target

from app import app  # noqa: E402
