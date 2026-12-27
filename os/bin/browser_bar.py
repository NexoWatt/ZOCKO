"""OS-only X11 return button. Never inspect a page, title or browser session."""
import re
import subprocess


def external_window(xid):
    """Only our external Chromium windows have these WM_CLASS values."""
    try:
        result = subprocess.run(["xprop", "-notype", "-id", str(xid), "WM_CLASS"],
                                capture_output=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and bool(re.fullmatch(
        rb'WM_CLASS = "[^"]*", "Zocko(?:Browser|Stream|Catalog)"', result.stdout.strip()))


def go_home(*_):
    """Activate the shell through Openbox. Do not close active games or downloads."""
    try:
        activated = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "^ZockoConsole$",
                                    "windowactivate"], timeout=3)
        if activated.returncode:
            subprocess.run(["xdotool", "key", "--clearmodifiers", "super+z"], timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        pass


def main():
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkX11", "3.0")
    from gi.repository import Gdk, GdkX11, GLib, Gtk

    bar = Gtk.Window(title="Zurück zu ZOCKO")
    bar.set_type_hint(Gdk.WindowTypeHint.DOCK)
    bar.set_decorated(False)
    bar.set_accept_focus(False)
    bar.set_focus_on_map(False)
    bar.set_keep_above(True)
    bar.set_skip_taskbar_hint(True)
    bar.set_skip_pager_hint(True)
    bar.set_resizable(False)
    bar.move(0, 0)
    style = Gtk.CssProvider()
    style.load_from_data(b"""
        window {background: #091525; color: #d3e4f6; font: bold 13px sans-serif;}
        button {background: #60efcb; color: #071b25; border: 0; border-radius: 9px;
                font: bold 15px sans-serif; padding: 0 16px; min-height: 36px;
                box-shadow: none; text-shadow: none;}
        button:hover {background: #a1ffe9;}
        button:active {background: #37c6ab;}
    """)
    screen = bar.get_screen()
    Gtk.StyleContext.add_provider_for_screen(screen, style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    box = Gtk.Box(spacing=10)
    box.set_border_width(4)
    button = Gtk.Button(label="←  Zurück zu ZOCKO")
    button.connect("clicked", go_home)
    box.pack_start(button, False, False, 4)
    if screen.get_width() >= 510:
        box.pack_end(Gtk.Label(label="Super + Z    ·    L1 + R1 + Start"), False, False, 10)
    bar.add(box)
    box.show_all()
    bar.realize()

    def reserve_space(*_):
        # EWMH struts keep the tab row and close button below the bar. Openbox
        # releases this space automatically as soon as the dock is hidden.
        bar.set_size_request(screen.get_width(), -1)
        height = max(44, box.get_preferred_height().natural_height) * bar.get_scale_factor()
        xid = GdkX11.X11Window.get_xid(bar.get_window())
        bar.get_display().sync()
        subprocess.run(["xprop", "-id", str(xid), "-f", "_NET_WM_STRUT", "32c",
                        "-set", "_NET_WM_STRUT", f"0, 0, {height}, 0"], check=True, timeout=2)

    reserve_space()
    screen.connect("size-changed", reserve_space)
    active = None

    def refresh():
        nonlocal active
        focused = screen.get_active_window()
        xid = GdkX11.X11Window.get_xid(focused) if focused else None
        if active != xid:
            active = xid
            bar.set_visible(bool(xid and external_window(xid)))
        # A foreign X11 window does not report fullscreen via get_state().
        # F11 and site-initiated fullscreen both bypass Openbox's top strut.
        # Request removal of fullscreen only for the active browser class.
        if focused and bar.get_visible() and focused.get_root_origin()[1] == 0:
            focused.unfullscreen()
        return True

    GLib.timeout_add(250, refresh)
    Gtk.main()


if __name__ == "__main__":
    main()
