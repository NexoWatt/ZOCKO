"""Keep feh's exact root pixmap above the unpainted X11 kiosk, once at boot."""
import ctypes as c
import os
import struct
import time

from pad import HomeWindows


class Cover(HomeWindows):
    def show(self):
        self.title, self.utf8 = self.atoms((b"_NET_WM_NAME", b"UTF8_STRING"))
        x = self.x
        x.xcb_get_geometry_reply.restype = c.c_void_p
        reply = x.xcb_get_geometry_reply(self.conn, x.xcb_get_geometry(self.conn, self.root), None)
        if not reply:
            raise OSError("No X11 geometry")
        try:
            width, height = struct.unpack("=HH", c.string_at(reply + 16, 4))
        finally:
            self.free(reply)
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
        return bool(title and title.rstrip(b"\0") in (b"ZOCKO", b"ZOCKO - Chromium"))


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
        hold(Cover(), os.getppid())
    except (OSError, AttributeError):
        pass  # The root wallpaper remains the fallback.
