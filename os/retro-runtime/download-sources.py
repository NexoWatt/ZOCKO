"""Retrieve, check and save Debian source packages for this particular build."""
from hashlib import file_digest
from pathlib import Path
import subprocess
import sys


def main(directory, names):
    directory.mkdir(parents=True, exist_ok=True)
    records = [line.split("\t") for line in Path(__file__).with_name("Sources.tsv").read_text().splitlines()]
    unknown = names - {r[0] for r in records}
    if unknown:
        raise SystemExit(f"Unknown source packages: {sorted(unknown)}")
    for package, version, digest, size, url in records:
        if names and package not in names:
            continue
        if not url.startswith("https://deb.debian.org/debian/pool/main/"):
            raise ValueError(url)
        path = directory / url.rsplit("/", 1)[1]
        if path.name in ("", ".", ".."):
            raise ValueError(url)
        print(package, version, path.name, flush=True)
        if path.exists():
            with path.open("rb") as file:
                if file_digest(file, "sha256").hexdigest() == digest:
                    continue
            raise ValueError(f"Refusing to overwrite {path}")
        tmp = path.with_suffix(path.suffix + ".part")
        subprocess.run(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                        "--retry", "4", "-o", tmp, url], check=True)
        with tmp.open("rb") as file:
            if tmp.stat().st_size != int(size) or file_digest(file, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected source archive: {url}")
        tmp.replace(path)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("python3 download-sources.py OUTPUT_DIR [retroarch glibc ...]")
    main(Path(sys.argv[1]), set(sys.argv[2:]))
