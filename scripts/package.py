"""Build the standalone archive from a clean checkout. No third-party build dependencies."""

import hashlib
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from advisor_bridge.paths import pack

target = root / "dist" / "advisor-bridge.pyz"
pack(target)
print(hashlib.sha256(target.read_bytes()).hexdigest(), target.name)
