"""OS-owned game page actions. Never accept a command line or Steam URI from the Web."""
from datetime import date
import os
import steam_requirements


def command(launcher, data):
    action = data.get("action")
    app = data.get("id")
    if (not launcher.steam_id(app) or action not in ("store","install")
            or data != {"action":action,"id":app,"confirm":"yes"}):
        raise ValueError("Prüfe die Steam-App-ID und bestätige die Aktion.")
    client = launcher.native_command("app_steam")
    if not client:
        raise ValueError("Richte zuerst den Steam-Client auf diesem Gerät ein.")
    if action=="install":
        item = steam_requirements.read(app) or {}
        if item.get("free") is not True or item.get("date") != date.today().isoformat():
            raise ValueError("Prüfe zuerst bei Steam, ob das Spiel kostenlos ist.")
        if launcher.steam_games(client,app):
            raise ValueError("Das Spiel ist bereits installiert. Lade die Bibliothek neu.")
    return client + ["steam://"+action+"/"+app]


def forward(argv):
    """Reuse an ARM client only after validation by command() or steam_command()."""
    if os.uname().machine != "aarch64":
        return False
    import arm_steam
    import game_sessions
    if argv[-1] == "-bigpicture":
        sent = arm_steam.open_big_picture()
    elif argv[-2:-1]==["-applaunch"]:
        sent = arm_steam.forward_uri("steam://run/"+argv[-1],installed_id=argv[-1])
    else:
        sent = arm_steam.forward_uri(argv[-1])
    if not sent and game_sessions.steam_running():
        # Also covers client updates and the interval before the FIFO opens.
        raise ValueError("Steam läuft bereits und ist noch nicht bereit. Versuche es gleich erneut.")
    return sent
