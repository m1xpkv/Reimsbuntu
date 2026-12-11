"""Reimsbuntu application: stylesheet, model detection, window, tray.

The app owns the tray icon and, so the tray can act while no window exists, its
own small connection to the daemon. Lifetime is the fiddly part, because a trayed
app has no window to keep it alive and GApplication stops as soon as nothing holds
it. Two rules cover it:

* the app is **held** while a tray icon is showing, while still waiting to find
  out whether one will appear, and while nothing is on screen at all. A visible
  window needs no hold — it is its own.
* a window is offered only when no host has **ever** answered. One that answered
  and then vanished is waited out silently, because GNOME disables extensions at
  the lock screen and a window must not appear over it.

So while a tray is present, closing the window merely hides it and reopening is
instant; with no tray host at all, ``--tray`` shows the window instead of becoming
an invisible process, and closing it then really quits.
"""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk              

from . import model as model_mod              
from . import lifetime, profiles, tray_menu              
from .client import DaemonClient              
from .tray import TrayIcon              
from .window import OverviewWindow              

APP_ID = "io.github.m1xpkv.reimsbuntu"

_TRAY_GRACE_MS = 2500

_CSS = """

/* Power Buttons macOS Palette */
button.pwr-off { background-image: none; background-color: rgba(255, 69, 58, 0.28); color: #ff453a; border: 1px solid rgba(255, 69, 58, 0.65); }
button.pwr-off:hover { background-image: none; background-color: rgba(255, 69, 58, 0.45); }
button.pwr-reb { background-image: none; background-color: rgba(255, 159, 10, 0.28); color: #ff9f0a; border: 1px solid rgba(255, 159, 10, 0.65); }
button.pwr-reb:hover { background-image: none; background-color: rgba(255, 159, 10, 0.45); }
button.pwr-hib { background-image: none; background-color: rgba(48, 209, 88, 0.22); color: #30d158; border: 1px solid rgba(48, 209, 88, 0.55); }
button.pwr-hib:hover { background-image: none; background-color: rgba(48, 209, 88, 0.38); }

/* OLED Pitch-Black Theme Override */
window.background, .background {
    background-color: #000000;
}
headerbar {
    background-color: #030305;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}
.card {
    background-color: #0B0B0E;
    border: 1px solid rgba(255, 255, 255, 0.07);
}
button {
    background-color: #121216;
}
button:hover {
    background-color: #1A1A20;
}

.verbar { padding: 10px 14px; border-radius: 9px; font-weight: 700; }
.verbar.verified   { background-color: @success_bg_color; color: @success_fg_color; }
.verbar.expected   { background-color: @warning_bg_color; color: @warning_fg_color; }
.verbar.unsupported{ background-color: @error_bg_color;   color: @error_fg_color; }
.gauge-num { font-size: 32px; font-weight: 800; font-feature-settings: "tnum"; }
.gauge-label { font-size: 11px; font-weight: 800; letter-spacing: 0.06em; opacity: 0.55; }
.status-pill { padding: 5px 12px; border-radius: 99px; font-weight: 700; font-size: 12px; }
.status-pill.cool { background-color: alpha(@success_color, 0.16); color: @success_color; }
.status-pill.warm { background-color: alpha(@warning_color, 0.16); color: @warning_color; }
.status-pill.hot  { background-color: alpha(@error_color, 0.16);   color: @error_color; }
.rpm-value { font-size: 20px; font-weight: 800; font-feature-settings: "tnum"; }
.eyebrow { font-size: 11px; font-weight: 800; letter-spacing: 0.06em; opacity: 0.55; }
.metric-sub { font-size: 12px; opacity: 0.6; }
.row-label { font-size: 13.5px; font-weight: 600; }
.sec { font-size: 16px; font-weight: 800; }

/* Fan-profile row: the active profile fills with accent; Firmware fills
   neutral, because yielding to the hardware is a state, not a setting. */
.profile-btn { padding: 8px 10px; }
.profile-name { font-size: 13.5px; font-weight: 700; }
.profile-sub { font-size: 11px; opacity: 0.6; }
.profile-btn:checked { background-color: @accent_bg_color; color: @accent_fg_color; }
.profile-btn:checked .profile-sub { opacity: 0.85; }
.profile-btn.firmware:checked {
  background-color: alpha(@window_fg_color, 0.16); color: @window_fg_color;
}

/* Colour swatches: the button is just a frame — the circle inside is painted in
   the exact RGB that will be sent to the backlight. */
.swatch { padding: 3px; min-width: 26px; min-height: 26px; border-radius: 99px; }
.swatch.selected { outline: 2px solid @accent_color; outline-offset: 1px; }

/* Custom… is a plain button (it opens the curve editor), so it cannot be
   :checked — .chosen gives it the same fill when that curve is what is running. */
.profile-btn.chosen { background-color: @accent_bg_color; color: @accent_fg_color; }
.profile-btn.chosen .profile-sub { opacity: 0.85; }

/* Curve editor */
.curvebox {
  background-color: @card_bg_color; border-radius: 11px; padding: 14px;
}
.axis-tick { font-size: 10.5px; opacity: 0.55; font-feature-settings: "tnum"; }
/* the curve plot reads its own colour to paint with (see curve_view._accent) */
.curve-accent { color: @accent_color; }
"""

class ReimsbuntuApp(Adw.Application):
    def __init__(self, start_hidden: bool = False) -> None:
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self._window: OverviewWindow | None = None
        self._start_hidden = start_hidden
        self._tray: TrayIcon | None = None
        self._tray_client: DaemonClient | None = None
        self._held = False
        self._grace_source = 0

        self._tray_ever_registered = False

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        provider = Gtk.CssProvider()
        _apple_prov = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            _apple_prov,
            Gtk.STYLE_PROVIDER_PRIORITY_USER,
        )

        def _apply_apple_theme(*_args, alpha=None):
            import builtins
            if alpha is not None:
                builtins._reimsbuntu_glass_alpha = float(alpha)
            a = getattr(builtins, "_reimsbuntu_glass_alpha", 0.82)
            a_hb = min(1.0, a + 0.06)
            a_card = max(0.35, a * 0.78)
            dark = Adw.StyleManager.get_default().get_dark()
            if dark:
                bg = f"rgba(22, 22, 24, {a:.2f})"
                fg = "#F5F5F7"
                hb = f"rgba(28, 28, 30, {a_hb:.2f})"
                card = f"rgba(44, 44, 48, {a_card:.2f})"
                btn = "rgba(58, 58, 62, 0.72)"
                btn_h = "rgba(76, 76, 82, 0.88)"
                brd = "rgba(255, 255, 255, 0.10)"
                sep = "rgba(255, 255, 255, 0.08)"
                pop = "rgba(36, 36, 40, 0.92)"
                trough = "rgba(255, 255, 255, 0.14)"
            else:
                al = 0.76 + (a - 0.5) * 0.44
                bg = f"rgba(246, 246, 250, {al:.2f})"
                fg = "#1D1D1F"
                hb = f"rgba(252, 252, 255, {min(0.98, al + 0.06):.2f})"
                card = "rgba(255, 255, 255, 0.92)"
                btn = "rgba(255, 255, 255, 0.95)"
                btn_h = "rgba(235, 235, 240, 0.98)"
                brd = "rgba(0, 0, 0, 0.10)"
                sep = "rgba(0, 0, 0, 0.09)"
                pop = "rgba(255, 255, 255, 0.97)"
                trough = "rgba(0, 0, 0, 0.14)"

            css = f"""
            @define-color accent_color #0A84FF;
            @define-color accent_bg_color #0A84FF;
            @define-color accent_fg_color #FFFFFF;
            @define-color window_bg_color {bg};
            @define-color window_fg_color {fg};
            @define-color card_bg_color {card};
            @define-color card_fg_color {fg};

            window, window.csd, popover, popover.background {{
                background-color: transparent;
                background: none;
                color: {fg};
                font-family: "SF Pro Display", "SF Pro Text", "Inter", sans-serif;
            }}
            window > contents, toolbarview {{
                background-color: transparent;
                background: none;
            }}
            navigation-view {{
                background-color: {bg};
                border-radius: 0px;
            }}
            headerbar {{
                background: {hb};
                border-bottom: 1px solid {brd};
                box-shadow: none;
                padding: 4px 10px;
            }}
            headerbar windowcontrols {{
                spacing: 8px;
                margin-left: 2px;
            }}
            headerbar windowcontrols button {{
                min-width: 16px;
                min-height: 16px;
                padding: 0;
                margin-top: 7px;
                margin-bottom: 23px;
                border-radius: 999px;
                -gtk-icon-size: 0px;
                border: none;
                background-repeat: no-repeat;
                background-position: center;
                box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.25);
            }}
            headerbar windowcontrols button image {{
                opacity: 0;
                min-width: 0;
                min-height: 0;
            }}
            headerbar windowcontrols button.close {{ background-color: #FF5F57; }}
            headerbar windowcontrols button.minimize {{ background-color: #FEBC2E; }}
            headerbar windowcontrols button.maximize {{ background-color: #28C840; }}
            headerbar windowcontrols:hover button.close {{ background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><path d='M5.2 5.2 L10.8 10.8 M10.8 5.2 L5.2 10.8' stroke='rgba(77,0,0,0.85)' stroke-width='1.5' stroke-linecap='round'/></svg>"); }}
            headerbar windowcontrols:hover button.minimize {{ background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><path d='M4.5 8 L11.5 8' stroke='rgba(110,65,0,0.85)' stroke-width='1.5' stroke-linecap='round'/></svg>"); }}
            headerbar windowcontrols:hover button.maximize {{ background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><polygon points='4.8,11.2 4.8,7.0 9.0,11.2' fill='rgba(0,65,0,0.85)'/><polygon points='11.2,4.8 11.2,9.0 7.0,4.8' fill='rgba(0,65,0,0.85)'/></svg>"); }}

            .card, frame > border {{
                background-color: {card};
                border: 1px solid {brd};
                border-radius: 14px;
            }}
            button {{
                background-color: {btn};
                color: {fg};
                border: 1px solid {brd};
                border-radius: 10px;
                padding: 6px 12px;
                font-weight: 500;
                box-shadow: none;
            }}
            button:hover {{
                background-color: {btn_h};
            }}
            button.suggested-action, button:checked {{
                background: linear-gradient(180deg, #1E90FF 0%, #0A84FF 100%);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.2);
            }}
            button.destructive-action {{
                background: rgba(255, 69, 58, 0.18);
                color: #D70015;
                border: 1px solid rgba(215, 0, 21, 0.35);
            }}
            button.destructive-action:hover {{
                background: rgba(255, 69, 58, 0.30);
                color: #FFFFFF;
            }}
            checkbutton check {{
                border-radius: 6px;
                background-color: {btn};
                border: 1px solid {brd};
            }}
            checkbutton check:checked {{
                background-color: #0A84FF;
                border-color: #0A84FF;
                color: #FFFFFF;
            }}
            scale trough {{
                background-color: {trough};
                border-radius: 999px;
                min-height: 5px;
            }}
            scale highlight {{
                background-color: #0A84FF;
                border-radius: 999px;
            }}
            scale slider {{
                background-color: #FFFFFF;
                border-radius: 999px;
                min-width: 16px;
                min-height: 16px;
                box-shadow: 0 1px 4px rgba(0, 0, 0, 0.35);
            }}
            dropdown button, combobox button {{
                background-color: {btn};
                border-radius: 9px;
                border: 1px solid {brd};
            }}
            popover, popover.background {{
                background-color: transparent;
                background: none;
                box-shadow: none;
            }}
            popover > contents {{
                background-color: {pop};
                border: 1px solid {brd};
                border-radius: 12px;
                padding: 6px;
                box-shadow: none;
            }}
            popover > arrow {{
                min-width: 0;
                min-height: 0;
                opacity: 0;
                background: transparent;
                border: none;
            }}
            popover .background, popover scrolledwindow, popover listview, popover list, popover list.boxed-list, popover .boxed-list > row, popover frame, popover box {{
                background-color: transparent;
                background: none;
                border: none;
                box-shadow: none;
            }}
            popover modelbutton, popover row {{
                background-color: transparent;
                border: none;
                border-radius: 8px;
                padding: 5px 10px;
                box-shadow: none;
            }}
            popover modelbutton:hover, popover row:hover {{
                background-color: #0A84FF;
                color: #FFFFFF;
            }}
            separator {{
                background-color: {sep};
                min-height: 1px;
                margin: 6px 0;
            }}
            toast {{
                background-color: rgba(34, 34, 38, 0.92);
                color: #F5F5F7;
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 999px;
                box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
                padding: 4px 10px;
            }}
            toast button {{
                background-color: rgba(255, 255, 255, 0.12);
                color: #F5F5F7;
                border: none;
                border-radius: 999px;
                min-width: 22px;
                min-height: 22px;
                padding: 0;
                box-shadow: none;
            }}
            toast button:hover {{
                background-color: rgba(255, 255, 255, 0.24);
            }}
            """
            _apple_prov.load_from_data(css.encode("utf-8"))

        import builtins
        builtins._apply_apple_theme = _apply_apple_theme
        _apply_apple_theme()
        Adw.StyleManager.get_default().connect("notify::dark", _apply_apple_theme)

        provider.load_from_string(_CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.connect("window-removed", self._on_window_removed)
        self._start_tray()

    def do_activate(self) -> None:
        if self._window is None:
            self._window = OverviewWindow(self, model_mod.detect())
            self._apply_close_policy()
        if self._start_hidden:

            self._start_hidden = False
            self._sync_hold()
            return
        self._window.present()
        self._sync_hold()

    def do_shutdown(self) -> None:
        if self._grace_source:
            GLib.source_remove(self._grace_source)
            self._grace_source = 0
        if self._tray:
            self._tray.stop()
        Adw.Application.do_shutdown(self)

    def _start_tray(self) -> None:
        """The tray gets its own daemon connection: it has to work (and report
        failures) while the window is hidden or not yet built."""
        self._tray_client = DaemonClient(on_availability=lambda _a: self._refresh_tray(),
                                         on_state=self._refresh_tray,
                                         on_error=self._notify_error)
        self._tray = TrayIcon(APP_ID, on_action=self._on_tray_action,
                              on_available=self._on_tray_available)
        self._tray.start()
        self._tray_client.start()
        if self._start_hidden:

            self._await_tray()

    def _await_tray(self) -> None:
        """Give a tray host a moment to answer; if none ever does, the grace
        timer shows the window instead (see :mod:`lifetime`)."""
        if self._grace_source or not self._should_offer_window():
            self._sync_hold()
            return
        self._grace_source = GLib.timeout_add(_TRAY_GRACE_MS, self._grace_expired)
        self._sync_hold()

    def _should_offer_window(self) -> bool:
        return lifetime.should_offer_window(
            tray_ever_registered=self._tray_ever_registered,
            tray_available=self._tray_showing(),
            window_visible=self._window_visible())

    def _tray_showing(self) -> bool:
        return self._tray is not None and self._tray.available

    def _window_visible(self) -> bool:
        return self._window is not None and self._window.get_visible()

    def _grace_expired(self) -> bool:
        self._grace_source = 0
        if self._should_offer_window():
            print("reimsbuntu-gui: no tray host on this session, showing the window "
                  "instead", flush=True)
            self._start_hidden = False
            self.activate()
        self._sync_hold()
        return GLib.SOURCE_REMOVE

    def _sync_hold(self) -> None:
        wanted = lifetime.should_hold(tray_available=self._tray_showing(),
                                      waiting_for_tray=bool(self._grace_source),
                                      window_visible=self._window_visible())
        if wanted and not self._held:
            self.hold()
            self._held = True
        elif not wanted and self._held:
            self.release()
            self._held = False

    def _on_tray_available(self, available: bool) -> None:
        if available:
            self._tray_ever_registered = True
            if self._grace_source:
                GLib.source_remove(self._grace_source)
                self._grace_source = 0
        self._apply_close_policy()

        self._sync_hold()
        if available:
            self._refresh_tray()

    def _apply_close_policy(self) -> None:
        """With a tray to reopen from, closing the window only hides it."""
        if self._window is not None:
            self._window.set_hide_on_close(not lifetime.should_quit_on_close(
                tray_available=self._tray_showing()))

    def _on_window_removed(self, _app, window) -> None:
        if window is not self._window:
            return
        self._window = None
        if lifetime.should_quit_on_close(tray_available=self._tray_showing()):

            self.quit()
            return
        self._sync_hold()

    def _refresh_tray(self) -> None:
        if not self._tray or not self._tray_client:
            return
        client = self._tray_client
        keyboard = client.keyboard_state()
        profile = client.active_profile()
        self._tray.update(
            active_profile=profile,
            keyboard_on=None if keyboard is None else keyboard.enabled,
            available=client.available,
            detail=(f"Fan profile: {profiles.display_name(profile)}" if profile
                    else "Universal Kernel Hardware Mode"))

    def _on_tray_action(self, action: str) -> None:
        client = self._tray_client
        if action == tray_menu.ACTION_OPEN:
            self.activate()
            return
        if action == tray_menu.ACTION_QUIT:
            self.quit()
            return
        if client is None:
            return
        if action == tray_menu.ACTION_KEYBOARD:
            current = client.keyboard_state()
            client.set_keyboard_enabled(not (current.enabled if current else True))
            return
        profile = tray_menu.profile_of(action)
        if profile:
            client.set_profile(profile)

    def _notify_error(self, message: str) -> None:
        """A tray action can fail with no window on screen, so say it where the
        user will actually see it."""
        if self._window_visible():
            self._window.show_error(message)
            return
        notification = Gio.Notification.new("Reimsbuntu")
        notification.set_body(message)
        self.send_notification("reimsbuntu-error", notification)
