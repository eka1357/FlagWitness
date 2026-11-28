"""Reset disposable FlagWitness demo environment(s) back to clean seeded baseline."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    seed_script = Path(__file__).resolve().parent / "seed_demo.py"
    args = sys.argv[1:] or ["--env", "both", "--verify-baseline"]
    return subprocess.call([sys.executable, str(seed_script), *args])


if __name__ == "__main__":
    raise SystemExit(main())
