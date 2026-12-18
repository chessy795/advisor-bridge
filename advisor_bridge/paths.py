"""The application directory is always separate from project files and package code."""

import os
import sys
from importlib.resources import files
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ASSETS = files("advisor_bridge")
ROOT = (
    Path(os.environ.get("ADVISOR_BRIDGE_HOME", Path.home() / ".advisor-bridge"))
    .expanduser()
    .resolve()
)
DATA = ROOT / "threads"
RUNTIME = ROOT / "bin" / "advisor-bridge.pyz"


def pack(destination):
    """Deterministic archive from the package only, never from a user's workspace."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    contents = {"__main__.py": b"from advisor_bridge.__main__ import main\nmain()\n"}
    for file in ASSETS.iterdir():
        if file.is_file() and file.name.endswith((".py", ".html", ".json", ".md")):
            contents["advisor_bridge/" + file.name] = file.read_bytes()
    with NamedTemporaryFile(dir=destination.parent, delete=False) as tmp:
        with ZipFile(tmp, "w") as z:
            for name, body in sorted(contents.items()):
                entry = ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                z.writestr(entry, body, compress_type=ZIP_DEFLATED)
    os.replace(tmp.name, destination)


def child_command(*args):
    archive = getattr(globals().get("__loader__"), "archive", None)
    if archive:
        return [sys.executable, "-I", "-X", "utf8", archive, *args]
    # -I omits cwd. Restore only the package parent from the running application.
    return [
        sys.executable,
        "-I",
        "-X",
        "utf8",
        "-c",
        "import sys;sys.path.insert(0,sys.argv.pop(1));from advisor_bridge.__main__ import main;main()",
        str(Path(__file__).resolve().parents[1]),
        *args,
    ]
