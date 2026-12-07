"""Production entry point.

Default is the public "try it" site: each visitor gets a private, temporary copy of the
synthetic demo and may upload their own files. DEMO_MODE=1 makes it read-only instead."""
import os
import shutil
import tempfile

if os.environ.get("DEMO_MODE") != "1":
    os.environ["TRY_MODE"] = "1"

root = os.path.dirname(os.path.abspath(__file__))
target = os.path.join(tempfile.mkdtemp(prefix="dealsmart-"), "demo.db")
shutil.copy(os.path.join(root, "seed", "demo.db"), target)
os.environ["DEALSMART_DB"] = target

from app import app  # noqa: E402
