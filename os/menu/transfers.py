"""Combine on-disk files with optional browser byte counts in the OS session."""
import re
import time
from downloads import Downloads
from download_progress import browser_progress


def combined(snapshot, records):
    # Browser metadata is advisory. Only the independent file importer can
    # ever mark a game as available. Never expose source URLs or file paths.
    history = {rec["name"]: rec for rec in records}
    items = []
    for entry in snapshot["items"]:
        row = dict(entry)
        if row["state"] in ("running", "partial"):
            row["name"] = row["name"].removesuffix(".crdownload")
        rec = history.pop(row["name"], None)
        if rec and row["state"] in ("running", "partial"):
            if rec["state"] in ("partial", "cancelled") and rec["time"] + 3 >= row.get("time", 0):
                row.update(state=rec["state"], detail="")
            if rec["total"] >= row["received"]:
                row["total"] = rec["total"]
        items.append(row)
    for rec in history.values():
        if rec["state"] == "complete":
            continue
        row = dict(rec, system="", detail="")
        if row["state"] == "running" and row["time"] < time.time() - 120:
            row["state"] = "partial"
        items.append(row)
    items.sort(key=lambda i: (i["state"] == "running", i.get("time", 0)), reverse=True)
    return dict(snapshot, items=items[:48])


class Transfers:
    def __init__(self, library, systems, profile, apps):
        self.inbox = library.parent / "Downloads"
        self.files = Downloads(self.inbox, library, systems)
        names = {"web", "browser", "xbox"}
        names.update(k for k, item in apps.items() if item.get("kind") == "Cloud"
                     and re.fullmatch(r"[a-z0-9_-]+", k))
        self.profiles = [profile.with_name("zocko-" + name) for name in sorted(names, key=lambda n: (n not in ("web","browser","xbox"), n))]
        self.files.start()

    def status(self, details=False):
        data = self.files.snapshot()
        if details:
            return combined(data, browser_progress(self.inbox, self.profiles))
        return {"revision": data["revision"], "running": sum(
            i["state"] == "running" for i in data["items"])}

    def close(self):
        self.files.close()
