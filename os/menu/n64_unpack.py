"""Bound the cost of reading one local N64 archive. No member is ever extracted by name."""
from pathlib import Path
import os
import resource
import sys


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("zip", "7z"):
        return 2
    for limit, value in ((resource.RLIMIT_AS, 320 << 20), (resource.RLIMIT_CPU, 12),
                         (resource.RLIMIT_FSIZE, 64 << 20), (resource.RLIMIT_CORE, 0)):
        soft, hard = resource.getrlimit(limit)
        maximum = min(value, hard) if hard >= 0 else value
        resource.setrlimit(limit, (min(soft, maximum) if soft >= 0 else maximum, maximum))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if sys.argv[1] == "7z":
        from n64_archive import unpack
    else:
        from n64_zip import unpack
    try:
        with os.fdopen(int(sys.argv[2]), "rb") as source, os.fdopen(int(sys.argv[3]), "w+b") as output:
            unpack(source, output)
        return 0
    except (OSError, ValueError, MemoryError, RuntimeError):
        return 1


if __name__ == "__main__":
    sys.exit(main())
