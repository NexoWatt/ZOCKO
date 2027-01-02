"""Hide temporary X11 windows during boot and verified native game starts."""
import ctypes as c
import os
import select
import signal
import struct
import sys
import time

from pad import HomeWindows


class Cover(HomeWindows):
    def size(self, xid):
        x = self.x
        x.xcb_get_geometry_reply.restype = c.c_void_p
        reply = x.xcb_get_geometry_reply(self.conn, x.xcb_get_geometry(self.conn, xid), None)
        if not reply:
            return None  # The first window can disappear between two requests.
        try:
            return struct.unpack("=HH", c.string_at(reply + 16, 4))
        finally:
            self.free(reply)

    def show(self):
        self.title, self.utf8 = self.atoms((b"_NET_WM_NAME", b"UTF8_STRING"))
        x = self.x
        width, height = self.size(self.root) or (0, 0)
        if not width or not height:
            raise OSError("Empty X11 screen")
        # ParentRelative reuses the already scaled wallpaper even in static
        # mode. Override-redirect keeps this surface outside Openbox and Alt+Tab.
        self.window = x.xcb_generate_id(self.conn)
        attributes = (c.c_uint32 * 2)(1, 1)
        x.xcb_create_window(self.conn, 0, self.window, self.root, 0, 0, width, height,
                            0, 1, 0, (1 << 0) | (1 << 9), attributes)
        x.xcb_map_window(self.conn, self.window)
        x.xcb_flush(self.conn)

    def ready(self):
        xid = self.active()
        if not xid or xid != self.console():
            return False
        state = self.value(self.query(xid, self.state), 4, 32)
        if not state or (self.fullscreen,) not in struct.iter_unpack("=I", state):
            return False
        # Chromium publishes the EWMH title as UTF8_STRING. Read it only
        # from the identified local kiosk. The page drops its start
        # suffix after layout, font loading and the first visible frame.
        title = self.value(self.query(xid, self.title), self.utf8, 8)
        return bool(title and title.rstrip(b"\0") in (b"GALAXIO", b"GALAXIO - Chromium",
                                                        b"GALAXIO OS", b"GALAXIO OS - Chromium",
                                                        b"ZOCKO", b"ZOCKO - Chromium"))


class GameCover(Cover):
    """Keep the existing ZOCKO wallpaper above the game's setup windows."""

    def prepare(self):
        self.launcher = self.console()
        screen = self.size(self.root)
        if (not self.launcher or self.active() != self.launcher or not screen
                or self.size(self.launcher) != screen):
            return False  # Never cover another app or an adjacent monitor.
        self.pid, self.splash = self.atoms((b"_NET_WM_PID", b"_NET_WM_WINDOW_TYPE_SPLASH"))
        self.candidate = None
        self.last_game = None
        self.show()
        # A round trip after MapWindow, before the parent may spawn the game.
        return self.size(self.window) == screen and self.active() == self.launcher

    def finished(self, session, now):
        xid = self.active()
        if not xid or xid == self.launcher:
            self.candidate = None
            # A brief return to the launcher is normal between two windows.
            # A deliberate Home switch must not leave the menu covered.
            return bool(xid and self.last_game is not None and now - self.last_game >= .25)
        kind = self.value(self.query(xid, self.kind), 4, 32)
        transient = self.value(self.query(xid, 68), 33, 32)  # WM_TRANSIENT_FOR
        if kind == struct.pack("=I", self.splash):
            self.candidate = None
            self.last_game = now
            return False
        if transient or kind not in (None, b"", struct.pack("=I", self.normal)):
            return True  # Leave error and confirmation dialogs accessible.
        owner = self.value(self.query(xid, self.pid), 6, 32)  # CARDINAL
        # This PID only decides when to *drop* the cover. Never activate,
        # resize or signal any window or process based on a client property.
        # A renderer without _NET_WM_PID still has to reach stable fullscreen.
        if owner and len(owner) == 4:
            pid, = struct.unpack("=I", owner)
            try:
                if pid <= 1 or pid > 0x7fffffff or os.getsid(pid) != session:
                    return True
            except ProcessLookupError:
                self.candidate = None
                return False
        self.last_game = now
        state = self.value(self.query(xid, self.state), 4, 32)
        # SDL can change the video mode during startup. Compare to the
        # current desktop without writing any output settings ourselves.
        screen = self.size(self.root)
        if (not state or (self.fullscreen,) not in struct.iter_unpack("=I", state)
                or not screen or self.size(xid) != screen):
            self.candidate = None
            return False
        if self.candidate is None or self.candidate[:2] != (xid, screen):
            self.candidate = xid, screen, now
        return now - self.candidate[2] >= .20  # Let the first frames arrive.


def hold_game(cover):
    # Private launcher socket. No paths, commands or window IDs from the UI.
    # The parent closes the channel on a failed launch or early game exit.
    try:
        if not cover.prepare():
            return
        os.write(1, b"+")
        packet = os.read(0, 4)
        if len(packet) != 4:
            return
        session, = struct.unpack("=I", packet)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline and not select.select([0], [], [], .04)[0]:
            if cover.finished(session, time.monotonic()):
                return
    finally:
        cover.close()


def hold(cover, parent):
    try:
        cover.show()
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline and os.getppid() == parent:
            if cover.ready():
                return
            time.sleep(.05)
    finally:
        # Disconnect unmaps the window, including if the helper is killed.
        cover.close()


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--game"]:
            signal.alarm(14)  # Also bound a blocked XCB call or handshake.
            hold_game(GameCover())
        elif len(sys.argv) == 1:
            hold(Cover(), os.getppid())
    except (OSError, AttributeError):
        pass  # The root wallpaper remains the fallback.
