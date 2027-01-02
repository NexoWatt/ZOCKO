#!/usr/bin/env python3
"""Install or remove GALAXIO OS for the current desktop user."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1]
DEST = Path.home() / ".local/share/zocko"
MENU = Path.home() / ".local/share/applications/zocko.desktop"
AUTOSTART = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart/zocko.desktop"
MARKER = ".zocko-managed"
TAG = "X-Zocko-Managed=true"


def desktop():
    script = str(DEST / "linux/launcher.py")
    if any(c in script for c in '\n\r"$`\\%'):
        raise SystemExit("Ungeeignete Sonderzeichen im Installationspfad.")
    return f"""[Desktop Entry]
Type=Application
Name=GALAXIO OS
Comment=Spielbibliothek öffnen
Exec=/usr/bin/python3 "{script}"
Icon={str(DEST / "linux/mark.svg") if (SOURCE / "linux/mark.svg").exists() else "applications-games"}
Terminal=false
Categories=Game;
{TAG}
"""


def update_files():
    if SOURCE == DEST.resolve():
        return
    if not (SOURCE / "web/index.html").is_file():
        raise SystemExit("Bitte den vollständigen Projektordner entpacken. web/index.html fehlt.")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEST.parent) as tmp:
        new = Path(tmp) / "new"
        old = Path(tmp) / "old"
        for part in ("web", "linux"):
            src = SOURCE / part
            if any(path.is_symlink() for path in src.rglob("*")):
                raise SystemExit("Verknüpfungen im Quellordner werden nicht installiert.")
            shutil.copytree(src, new / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (new / MARKER).touch()
        if DEST.exists():
            DEST.rename(old)
        try:
            new.rename(DEST)
        except OSError:
            if old.exists():
                old.rename(DEST)
            raise


def install_entry(entry, data):
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(data, encoding="utf-8")
    entry.chmod(0o644)


def main():
    parser = argparse.ArgumentParser(description="GALAXIO OS für diesen Benutzer einrichten")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--autostart", action="store_true", help="Bei Desktop-Anmeldung starten")
    options.add_argument("--no-autostart", action="store_true", help="Autostart entfernen")
    options.add_argument("--uninstall", action="store_true", help="Entfernen und Profil behalten")
    args = parser.parse_args()
    if os.getuid() == 0:
        sys.exit("Bitte ohne sudo als normaler Benutzer ausführen.")
    for path in (MENU, AUTOSTART):
        if path.is_symlink() or (path.exists() and TAG not in path.read_text().splitlines()):
            sys.exit(f"Fremde Datei bleibt unverändert: {path}")
    if DEST.is_symlink() or (DEST.exists() and not (DEST / MARKER).is_file()):
        sys.exit(f"Fremder Ordner bleibt unverändert: {DEST}")
    if args.uninstall:
        AUTOSTART.unlink(missing_ok=True)
        MENU.unlink(missing_ok=True)
        if DEST.exists():
            shutil.rmtree(DEST)
        print("GALAXIO OS entfernt. Dein Chromium-Profil bleibt erhalten.")
        return
    entry = desktop()
    update_files()
    install_entry(MENU, entry)
    if args.autostart or (AUTOSTART.exists() and not args.no_autostart):
        install_entry(AUTOSTART, entry)
    elif args.no_autostart:
        AUTOSTART.unlink(missing_ok=True)
    print(f"GALAXIO OS installiert unter {DEST}")
    print("Autostart aktiv." if AUTOSTART.exists() else "Autostart aus.")


if __name__ == "__main__":
    main()
