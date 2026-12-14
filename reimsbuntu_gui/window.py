"""The main window: the Overview, and the navigation host for screen two.

Layout follows DESIGN.md, top-to-bottom, beginner-first: the verification
banner, the live-state hero, the fan-profile row, then the keyboard light.
``Custom…`` opens the curve editor (:mod:`curve_page`) through an
``Adw.NavigationView``, which supplies the "back to overview" affordance. A
``manual`` override has no button of its own, so it is named in the "Now:" label
rather than leaving the row silently blank.

Two rules the wiring depends on:

* every control reflects the **daemon's** state, not its own — user actions are
  echoed locally for instant feedback, then corrected by the property change the
  daemon broadcasts, so a refused write never leaves a lying UI;
* while applying daemon state we set ``_syncing``, because programmatically
  moving a switch or slider fires the same signal a click does and would bounce
  straight back to the daemon.
"""
from __future__ import annotations
import threading, shutil
import glob
import json
import time

import math

import os
import re
import subprocess
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from .i18n import tr, get_lang, set_lang
from gi.repository import Adw, Gdk, GLib, Gtk              

from . import hw_backend, palette, profiles, temperature, turbo              
from .client import DaemonClient, Telemetry              
from .curve_page import CurvePage              
from .gauge import TempGauge              
from .banner import banner as banner_for
from .model import Model, Support              
from .preview import KeyboardPreview
from . import tahoe_wallpaper
from .desktop_files import DesktopFilesCanvas
from .tahoe_dock import TahoeDockBar
from .left_hw_pane import build_left_hardware_pane
from .right_vm_pane import build_right_vm_pane
from .tahoe_panes import TahoePanesManager              

_BRIGHTNESS_DEBOUNCE_MS = 180

def _rpm(value: int) -> str:

    return f"{value:,}".replace(",", " ")

def _rgb_from_rgba(rgba: Gdk.RGBA) -> tuple[int, int, int]:
    return (round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255))

def _section_title(text: str) -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=0.0)
    label.add_css_class("sec")
    return label

class OverviewWindow(Adw.ApplicationWindow):
    __gtype_name__ = "ReimsbuntuOverviewWindow"

    def __init__(self, app: Adw.Application, model: Model) -> None:
        super().__init__(application=app)
        self.set_title("Reimsbuntu")
        self.set_resizable(True)
        try:
            disp = Gdk.Display.get_default()
            mons = disp.get_monitors() if disp else None
            if mons and mons.get_n_items() > 0:
                geo = mons.get_item(0).get_geometry()
                if geo.width > 0 and geo.height > 0:
                    self.set_default_size(geo.width, geo.height)
            else:
                self.set_default_size(1280, 800)
        except Exception:
            self.set_default_size(1280, 800)
        self.maximize()
        GLib.idle_add(self.maximize)

        self._model = model
        self._syncing = False
        self._brightness_source = 0
        self._pending_brightness: int | None = None

        self._last_profile: str | None = None
        self._resync_source = 0
        self._controls: list[Gtk.Widget] = []

        self._client = DaemonClient(on_telemetry=self._on_telemetry,
                                    on_availability=self._on_availability,
                                    on_state=self._sync_from_daemon,
                                    on_error=self.show_error)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        content.set_margin_top(20)
        content.set_margin_bottom(64)
        content.set_margin_start(20)
        content.set_margin_end(20)
        tahoe_wallpaper.generate_tahoe_wallpaper()

        _hybrid_css = Gtk.CssProvider()
        _hybrid_css.load_from_string("""
            window.reims-hybrid-win, window.reims-hybrid-win > box, .reims-hybrid-transparent {
                background-color: transparent;
                background-image: none;
            }
            .tahoe-widget-pane {
                background: linear-gradient(165deg, rgba(255, 255, 255, 0.15) 0%, rgba(28, 36, 52, 0.34) 45%, rgba(16, 22, 34, 0.44) 100%);
                border: 1px solid rgba(255, 255, 255, 0.32);
                border-radius: 22px;
                box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.46), inset 0 -1px 0 rgba(255, 255, 255, 0.12), 0 14px 36px rgba(0, 0, 0, 0.42);
            }
            .tahoe-glass-pill {
                background-color: rgba(16, 20, 29, 0.80);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 999px;
                padding: 3px 10px;
                box-shadow: 0 4px 16px rgba(0, 0, 0, 0.35);
            }
            .tahoe-dock-pill {
                background: linear-gradient(180deg, rgba(255, 255, 255, 0.24) 0%, rgba(255, 255, 255, 0.10) 100%);
                border: 1px solid rgba(255, 255, 255, 0.38);
                border-radius: 22px;
                padding: 6px 14px;
                box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.55), inset 0 -1px 0 rgba(255, 255, 255, 0.15), 0 12px 32px rgba(0, 0, 0, 0.48);
            }
            .tahoe-dock-btn {
                border-radius: 13px;
                padding: 6px;
                transition: all 130ms ease;
            }
            .tahoe-dock-btn:hover {
                background-color: rgba(255, 255, 255, 0.15);
            }
            .tahoe-dock-sep {
                background-color: rgba(255, 255, 255, 0.22);
                min-width: 1px;
                margin: 6px 4px;
            }
            .tahoe-desktop-item {
                border-radius: 14px;
                padding: 4px;
                border: 1px solid transparent;
                transition: all 140ms ease;
            }
            
            .tahoe-desktop-label {
                color: #ffffff;
                text-shadow: 0 1px 3px rgba(0, 0, 0, 0.95);
                font-size: 12px;
                font-weight: 500;
                padding: 1px 6px;
                border-radius: 5px;
            }
            .tahoe-desktop-lbl-sel {
                background-color: #0a84ff;
                text-shadow: none;
                font-weight: 600;
            }
            .tahoe-grab-pill {
                background-color: rgba(255, 255, 255, 0.28);
                border-radius: 999px;
                margin-bottom: 2px;
            }
            .tahoe-edge-tab {
                background: linear-gradient(180deg, rgba(255, 255, 255, 0.28) 0%, rgba(255, 255, 255, 0.11) 100%);
                border: 1px solid rgba(255, 255, 255, 0.46);
                border-radius: 999px;
                min-width: 24px;
                min-height: 86px;
                padding: 0px;
                color: rgba(255, 255, 255, 0.95);
                box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.62), inset 0 -1px 0 rgba(255, 255, 255, 0.18), 0 8px 26px rgba(0, 0, 0, 0.38);
            }
            .tahoe-edge-tab:hover {
                background: linear-gradient(180deg, rgba(255, 255, 255, 0.38) 0%, rgba(255, 255, 255, 0.18) 100%);
                border-color: rgba(255, 255, 255, 0.68);
            }
        """)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), _hybrid_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 8
        )
        self.add_css_class("reims-hybrid-win")

        left_scroll = build_left_hardware_pane(self, model)
        side_p = build_right_vm_pane(self)

        center_desktop = DesktopFilesCanvas(
            on_toggle_widgets=lambda: self._panes_mgr.toggle_all() if hasattr(self, "_panes_mgr") else None,
            toast_overlay=getattr(self, "_toasts", None),
        )

        stage_ov = Gtk.Overlay(child=center_desktop)
        stage_ov.add_css_class("reims-hybrid-transparent")
        stage_ov.set_hexpand(True)
        stage_ov.set_vexpand(True)
        self._panes_mgr = TahoePanesManager(stage_ov, left_scroll, side_p, pane_w=450)

        main_split = stage_ov
        scroller = main_split
        self._main_scroller = scroller

        bg_pic = Gtk.Picture.new_for_filename(tahoe_wallpaper.generate_tahoe_wallpaper())
        bg_pic.set_content_fit(Gtk.ContentFit.COVER)
        bg_pic.set_can_shrink(True)
        bg_pic.set_hexpand(True)
        bg_pic.set_vexpand(True)
        self._desktop_bg_pic = bg_pic

        root_ov = Gtk.Overlay(child=bg_pic)
        root_ov.add_overlay(scroller)
        overlay = root_ov
        self._tahoe_dock = TahoeDockBar(
            on_start_vm=lambda: self._on_start_vm_clicked(None) if hasattr(self, "_on_start_vm_clicked") else subprocess.Popen(["bash", "-c", f"{self._reims_bin()} start {self._selected_vm_name()} &"]),
            on_toggle_widgets=lambda: self._panes_mgr.toggle_all(),
            toast_overlay=getattr(self, "_toasts", None),
        )
        overlay.add_overlay(self._tahoe_dock)
        # Bottom-left power dock integrated into macOS Top Menu Bar
        toolbar = Adw.ToolbarView()
        hdr = Adw.HeaderBar()
        hdr.set_show_title(False)
        hdr.set_decoration_layout("close,minimize,maximize:")
        hdr.set_show_start_title_buttons(False)
        hdr.set_show_end_title_buttons(False)
        self._main_hdr = hdr
        brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        brand_box.set_margin_start(6)
        b_ico = Gtk.Image.new_from_icon_name("system-shutdown-symbolic")
        b_ico.set_pixel_size(14)
        lbl_brand = Gtk.Label(label="Reimsbuntu")
        lbl_brand.add_css_class("heading")
        brand_box.append(b_ico)
        brand_box.append(lbl_brand)

        sys_menu_btn = Gtk.MenuButton(child=brand_box, tooltip_text="System Power & Session Menu")
        sys_menu_btn.add_css_class("flat")
        sys_pop = Gtk.Popover()
        sys_v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sys_v.set_margin_top(6)
        sys_v.set_margin_bottom(6)
        sys_v.set_margin_start(6)
        sys_v.set_margin_end(6)
        sys_v.set_size_request(210, -1)

        en_m = get_lang() == "en"
        sys_items = [
            ("view-refresh-symbolic", "Restart Shell UI" if en_m else "Перезапустить Shell", "pkill -9 -f '/usr/bin/reimsbuntu-gui'; nohup /usr/bin/reimsbuntu-gui >/dev/null 2>&1 &"),
            ("weather-clear-night-symbolic", "Sleep" if en_m else "Спящий режим", "systemctl suspend || sudo -n systemctl suspend"),
            ("system-reboot-symbolic", "Restart..." if en_m else "Перезагрузить...", "systemctl reboot || sudo -n systemctl reboot || sudo -n reboot"),
            ("system-shutdown-symbolic", "Shut Down..." if en_m else "Выключить...", "systemctl poweroff || sudo -n systemctl poweroff || sudo -n poweroff"),
        ]
        for s_ico, s_lbl, s_cmd in sys_items:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            im = Gtk.Image.new_from_icon_name(s_ico)
            im.set_pixel_size(15)
            lb = Gtk.Label(label=s_lbl, xalign=0.0, hexpand=True)
            r.append(im)
            r.append(lb)
            b = Gtk.Button(child=r)
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, c=s_cmd: (sys_pop.popdown(), subprocess.Popen(["bash", "-c", c])))
            sys_v.append(b)
        sys_pop.set_child(sys_v)
        sys_menu_btn.set_popover(sys_pop)
        brand_box = sys_menu_btn
        hdr.pack_start(brand_box)

        self._lbl_sys_clock = Gtk.Label(label="")
        self._active_win_id = None
        app_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._active_app_icon = Gtk.Image.new_from_icon_name("computer-symbolic")
        self._active_app_icon.set_pixel_size(15)
        self._active_app_lbl = Gtk.Label(label="Reimsbuntu")
        self._active_app_lbl.add_css_class("heading")
        app_arrow = Gtk.Image.new_from_icon_name("pan-down-symbolic")
        app_arrow.set_pixel_size(12)
        app_btn_box.append(self._active_app_icon)
        app_btn_box.append(self._active_app_lbl)
        app_btn_box.append(app_arrow)

        self._btn_active_app = Gtk.MenuButton(
            child=app_btn_box,
            tooltip_text="Active application window menu (Always on Top / Fullscreen / Minimize / Close)" if get_lang() == "en" else "Меню активного окна (Поверх всех / Весь экран / Свернуть / Закрыть)"
        )
        self._btn_active_app.add_css_class("flat")
        self._btn_active_app.set_margin_start(12)
        self._btn_active_app.set_popover(self._build_active_app_popover())
        hdr.pack_start(self._btn_active_app)
        GLib.timeout_add(800, self._refresh_active_app_bar)

        self._tray_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._tray_box.set_margin_start(14)
        self._tray_box.set_valign(Gtk.Align.CENTER)
        hdr.pack_start(self._tray_box)
        self._services_updating = False
        self._top_tray_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._br_stat_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self._top_tray_box.append(self._br_stat_box)

        self._br_btn_lang = Gtk.Button(label="EN", tooltip_text=("Язык ввода (Alt+Shift)" if get_lang() == "ru" else "Input language (Alt+Shift)"))
        self._br_btn_lang.add_css_class("flat")
        self._br_btn_lang.connect("clicked", lambda _b: subprocess.Popen(["bash", "-c", "xkblayout-state set +1 2>/dev/null || xdotool key Alt_L+Shift_L 2>/dev/null || true"]))
        self._top_tray_box.append(self._br_btn_lang)

        hdr.pack_end(self._top_tray_box)
        hdr.pack_end(self._build_settings_btn())
        hdr.pack_end(self._build_ota_btn())
        hdr.pack_end(self._build_tahoe_cc_popover())
        hdr.set_valign(Gtk.Align.START)
        hdr.set_hexpand(True)
        main_split.set_margin_top(30)
        overlay.add_overlay(hdr)
        toolbar.set_content(overlay)

        overview = Adw.NavigationPage(title="Reimsbuntu", tag="overview",
                                      child=toolbar)
        self._curve_page = CurvePage(self._client)
        self._nav = Adw.NavigationView()
        self._nav.add(overview)
        self._nav.add(self._curve_page)

        self._root_overlay = Gtk.Overlay(child=self._nav)
        self._build_bottom_right_tray()
        self._toasts = Adw.ToastOverlay(child=self._root_overlay)
        self.set_content(self._toasts)
        self._apply_saved_ui_prefs()
        # Клик по пустой области оболочки -> Show Desktop (свернуть/вернуть сторонние окна, оставив Reimsbuntu Shell)
        self._hidden_wids = []
        bg_click = Gtk.GestureClick()
        bg_click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        def _on_bg_pressed(gesture, n_press, x, y):
            picked = self.pick(x, y, Gtk.PickFlags.DEFAULT)
            w = picked
            while w is not None:
                if isinstance(w, (Gtk.Button, Gtk.ToggleButton, Gtk.Scale, Gtk.Entry, Gtk.DropDown, Gtk.Switch, Gtk.CheckButton, Gtk.ListBoxRow, Gtk.DrawingArea)):
                    return
                w = w.get_parent()
            def _toggle_windows():
                try:
                    if not self._hidden_wids:
                        out = subprocess.check_output(["wmctrl", "-l"], stderr=subprocess.DEVNULL).decode()
                        wids = []
                        for line in out.splitlines():
                            parts = line.split(None, 3)
                            if len(parts) == 4:
                                wid, title = parts[0], parts[3]
                                if any(k in title for k in ("Reimsbuntu", "cpu-hud")):
                                    continue
                                wids.append(wid)
                        for wid in wids:
                            subprocess.call(["xdotool", "windowminimize", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        self._hidden_wids = wids
                    else:
                        for wid in self._hidden_wids:
                            subprocess.call(["wmctrl", "-i", "-a", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        self._hidden_wids = []
                except Exception:
                    pass
            threading.Thread(target=_toggle_windows, daemon=True).start()
        # Disabled Show-Desktop minimize on empty desktop click

        if os.environ.get("XDG_CURRENT_DESKTOP") == "Reimsbuntu" or os.path.exists("/etc/reimsbuntu/installed") or os.path.exists("/etc/reimsbuntu-release"):
            def _fit_monitor():
                try:
                    disp = Gdk.Display.get_default()
                    mon = disp.get_monitors()[0] if disp and disp.get_monitors() else None
                    if mon:
                        geo = mon.get_geometry()
                        self.set_default_size(geo.width, geo.height)
                except Exception:
                    pass
                self.maximize()
                return False
            GLib.timeout_add(120, _fit_monitor)

        self._update_sensitivity()
        self.connect("close-request", self._on_close)
        self._client.start()

    def _default_tdp_presets(self) -> list:
        stock_w = 30
        try:
            uw_p = "/sys/class/powercap/intel-rapl:0/constraint_0_power_limit_uw"
            if os.path.exists(uw_p):
                val = int(open(uw_p).read().strip()) // 1000000
                if 10 <= val <= 150:
                    stock_w = val
        except Exception:
            pass
        eco_w = max(12, stock_w // 2)
        boost_w = min(135, int(stock_w * 1.35))
        return [
            {"pl1": eco_w, "pl2": eco_w + 5, "name": "Eco"},
            {"pl1": stock_w, "pl2": stock_w + 5, "name": "Balanced"},
            {"pl1": boost_w, "pl2": boost_w + 10, "name": "Performance"},
        ]

    def _load_tdp_presets(self) -> list:
        import json
        cfg = os.path.expanduser("~/.config/reimsbuntu/tdp_presets.json")
        if os.path.exists(cfg):
            try:
                data = json.load(open(cfg, encoding="utf-8"))
                if isinstance(data, list) and data:
                    return data
            except Exception:
                pass
        items = self._default_tdp_presets()
        old_cfg = os.path.expanduser("~/.config/reimsbuntu/custom_tdp.json")
        if os.path.exists(old_cfg):
            try:
                for x in json.load(open(old_cfg, encoding="utf-8")):
                    if not any(int(i["pl1"]) == int(x["pl1"]) and int(i["pl2"]) == int(x["pl2"]) for i in items):
                        items.append({"pl1": int(x["pl1"]), "pl2": int(x["pl2"]), "name": x.get("name") or "Custom"})
            except Exception:
                pass
        self._save_tdp_presets(items)
        return items

    def _save_tdp_presets(self, items: list) -> None:
        import json
        cfg_dir = os.path.expanduser("~/.config/reimsbuntu")
        os.makedirs(cfg_dir, exist_ok=True)
        with open(f"{cfg_dir}/tdp_presets.json", "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)

    def _rebuild_tdp_grid(self) -> None:
        child = self._tdp_grid_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self._tdp_grid_box.remove(child)
            child = nxt

        self._tdp_btns = {}
        items = self._load_tdp_presets()
        edit_mode = getattr(self, "_tdp_edit_mode", False)

        for i in range(0, len(items), 2):
            btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
            for idx in range(i, min(i + 2, len(items))):
                it = items[idx]
                pl1, pl2 = int(it["pl1"]), int(it["pl2"])
                name = it.get("name") or "Custom"
                key = f"{pl1}/{pl2}"
                title = f"{name} ({pl1}/{pl2}W)"
                cmd = f"/usr/local/bin/tdp-{pl1}-{pl2}"

                btn = Gtk.Button(label=title, hexpand=True)
                btn.connect("clicked", self._on_tdp_clicked, key, cmd)
                self._tdp_btns[key] = btn

                if edit_mode:
                    ov = Gtk.Overlay(child=btn)
                    bdel = Gtk.Button(label="×", tooltip_text=f"Delete {title}" if get_lang() == "en" else f"Удалить {title}")
                    bdel.add_css_class("destructive-action")
                    bdel.set_halign(Gtk.Align.END)
                    bdel.set_valign(Gtk.Align.START)
                    bdel.set_margin_top(2)
                    bdel.set_margin_end(2)
                    bdel.set_size_request(20, 20)
                    def _on_del(_b, del_idx=idx):
                        cur = self._load_tdp_presets()
                        if 0 <= del_idx < len(cur):
                            cur.pop(del_idx)
                            self._save_tdp_presets(cur)
                            self._rebuild_tdp_grid()
                            self._refresh_tdp_ui()
                    bdel.connect("clicked", _on_del)
                    ov.add_overlay(bdel)
                    btn_box.append(ov)
                else:
                    btn_box.append(btn)
            self._tdp_grid_box.append(btn_box)

    def _build_add_tdp_btn(self) -> Gtk.MenuButton:
        pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pbox.set_margin_top(10)
        pbox.set_margin_bottom(10)
        pbox.set_margin_start(10)
        pbox.set_margin_end(10)

        pbox.append(Gtk.Label(label=tr("Новый профиль мощности"), xalign=0.0))

        ent_name = Gtk.Entry(placeholder_text=tr("Название (напр. Render)"))
        pbox.append(ent_name)

        row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row1.append(Gtk.Label(label=tr("PL1 (длительный, Вт):"), xalign=0.0, hexpand=True))
        sp_pl1 = Gtk.SpinButton.new_with_range(10, 90, 1)
        sp_pl1.set_value(38)
        row1.append(sp_pl1)
        pbox.append(row1)

        row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row2.append(Gtk.Label(label=tr("PL2 (буст, Вт):"), xalign=0.0, hexpand=True))
        sp_pl2 = Gtk.SpinButton.new_with_range(10, 100, 1)
        sp_pl2.set_value(50)
        row2.append(sp_pl2)
        pbox.append(row2)

        pop = Gtk.Popover(child=pbox)
        pop.set_has_arrow(False)

        def _on_create(_b):
            pl1 = int(sp_pl1.get_value())
            pl2 = int(sp_pl2.get_value())
            name = ent_name.get_text().strip() or "Custom"
            script_path = f"/usr/local/bin/tdp-{pl1}-{pl2}"
            if os.path.exists("/usr/local/bin/tdp-35-44"):
                py_mk = (
                    f"base=open('/usr/local/bin/tdp-35-44').read();"
                    f"out=base.replace('35','{pl1}').replace('44','{pl2}');"
                    f"open('{script_path}','w').write(out);"
                    f"import os; os.chmod('{script_path}', 0o755)"
                )
                subprocess.call(["sudo", "-n", "python3", "-c", py_mk])
            items = [x for x in self._load_tdp_presets() if not (int(x["pl1"]) == pl1 and int(x["pl2"]) == pl2)]
            items.insert(0, {"pl1": pl1, "pl2": pl2, "name": name})
            self._save_tdp_presets(items)
            self._rebuild_tdp_grid()
            self._on_tdp_clicked(None, f"{pl1}/{pl2}", script_path)
            pop.popdown()

        btn_create = Gtk.Button(label=tr("Создать и применить"))
        btn_create.add_css_class("suggested-action")
        btn_create.connect("clicked", _on_create)
        pbox.append(btn_create)

        btn_reset = Gtk.Button(label=tr("Сбросить стандартные"))
        def _on_reset(_b):
            self._save_tdp_presets(self._default_tdp_presets())
            self._rebuild_tdp_grid()
            self._refresh_tdp_ui()
            pop.popdown()
        btn_reset.connect("clicked", _on_reset)
        pbox.append(btn_reset)

        mbtn = Gtk.MenuButton(label=tr("+ Пресет"), popover=pop, tooltip_text=tr("Добавить свой лимит мощности PL1/PL2"))
        return mbtn

    def _load_hud_cfg(self) -> dict:
        import json
        cfg = os.path.expanduser("~/.config/reimsbuntu/hud_cfg.json")
        try:
            d = json.load(open(cfg, encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
        try:
            op = float(open(os.path.expanduser("~/.config/reimsbuntu/hud_opacity")).read().strip())
        except Exception:
            op = 0.60
        return {"opacity": op, "font_size": 12, "pos": "tl", "show_gpu": True, "show_cpu": True, "show_ram": True, "show_clk": True, "show_tdp": True, "show_fps": True}

    def _save_hud_cfg(self, d: dict) -> None:
        import json
        cdir = os.path.expanduser("~/.config/reimsbuntu")
        os.makedirs(cdir, exist_ok=True)
        with open(f"{cdir}/hud_cfg.json", "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        with open(f"{cdir}/hud_opacity", "w", encoding="utf-8") as f:
            f.write(f"{float(d.get('opacity', 0.60)):.2f}")

    def _make_collapsible_header(self, key: str, title_text: str, target_widget: Gtk.Widget, extra_widgets: list | None = None) -> Gtk.Button:
        prefs = self._load_ui_prefs()
        collapsed = prefs.get("collapsed", {})
        is_open = not bool(collapsed.get(key, False))
        state = {"open": is_open}
        target_widget.set_visible(is_open)
        for ew in (extra_widgets or []):
            ew.set_visible(is_open)

        lbl = _section_title(f"{'▾' if is_open else '▸'}  {title_text}")
        btn = Gtk.Button(child=lbl)
        btn.add_css_class("flat")
        btn.set_halign(Gtk.Align.START)
        btn.set_focus_on_click(False)
        btn.set_can_target(True)
        btn.set_tooltip_text("Click to collapse / expand section" if get_lang() == "en" else "Нажмите, чтобы свернуть или развернуть блок")

        def _toggle(_b):
            nxt = not state["open"]
            state["open"] = nxt
            target_widget.set_visible(nxt)
            target_widget.queue_resize()
            for ew in (extra_widgets or []):
                ew.set_visible(nxt)
            lbl.set_text(f"{'▾' if nxt else '▸'}  {title_text}")
            pr = self._load_ui_prefs()
            col = pr.get("collapsed", {})
            col[key] = not nxt
            pr["collapsed"] = col
            fp = os.path.expanduser("~/.config/reimsbuntu/ui.json")
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            open(fp, "w", encoding="utf-8").write(json.dumps(pr))

        btn.connect("clicked", _toggle)
        return btn

    def _build_hud_config_panel(self) -> Gtk.Box:
        en = get_lang() == "en"
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cfg = self._load_hud_cfg()

        lbl_op = Gtk.Label(label=f"{int(round(cfg.get('opacity', 0.6) * 100))}%", halign=Gtk.Align.END, hexpand=True)
        lbl_op.add_css_class("dim-label")

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.append(self._make_collapsible_header("corner_hud", "Corner HUD Overlay" if en else "Настройка углового HUD", card, [lbl_op]))
        header.append(lbl_op)
        box.append(header)
        card.add_css_class("card")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        inner.set_margin_top(10)
        inner.set_margin_bottom(10)
        inner.set_margin_start(12)
        inner.set_margin_end(12)

        row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row1.append(Gtk.Label(label="Position:" if en else "Угол:"))
        pos_keys = ["tl", "tr", "bl", "br"]
        pos_names = ["↖ Top-Left", "↗ Top-Right", "↙ Bottom-Left", "↘ Bottom-Right"] if en else ["↖ Верх-Лево", "↗ Верх-Право", "↙ Низ-Лево", "↘ Низ-Право"]
        dd_pos = Gtk.DropDown.new_from_strings(pos_names)
        cur_pos = cfg.get("pos", "tl")
        dd_pos.set_selected(pos_keys.index(cur_pos) if cur_pos in pos_keys else 0)
        def _on_pos(dd, _ps):
            d = self._load_hud_cfg()
            d["pos"] = pos_keys[dd.get_selected()]
            self._save_hud_cfg(d)
        dd_pos.connect("notify::selected", _on_pos)
        row1.append(dd_pos)
        inner.append(row1)
        row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        row1.append(Gtk.Label(label="X:"))
        sp_ox = Gtk.SpinButton.new_with_range(-500, 500, 5)
        sp_ox.set_value(int(cfg.get("offset_x", 0)))
        def _on_ox(sp):
            d = self._load_hud_cfg()
            d["offset_x"] = int(sp.get_value())
            self._save_hud_cfg(d)
        sp_ox.connect("value-changed", _on_ox)
        row1.append(sp_ox)

        inner.append(row1)
        row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row2.append(Gtk.Label(label="Y:"))
        sp_oy = Gtk.SpinButton.new_with_range(-500, 500, 5)
        sp_oy.set_value(int(cfg.get("offset_y", 0)))
        def _on_oy(sp):
            d = self._load_hud_cfg()
            d["offset_y"] = int(sp.get_value())
            self._save_hud_cfg(d)
        sp_oy.connect("value-changed", _on_oy)
        row2.append(sp_oy)

        row2.append(Gtk.Label(label="Size:" if en else "Шрифт:"))
        sp_sz = Gtk.SpinButton.new_with_range(9, 20, 1)
        sp_sz.set_value(int(cfg.get("font_size", 12)))
        def _on_sz(sp):
            d = self._load_hud_cfg()
            d["font_size"] = int(sp.get_value())
            self._save_hud_cfg(d)
        sp_sz.connect("value-changed", _on_sz)
        row2.append(sp_sz)
        inner.append(row2)

        row3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row3.append(Gtk.Label(label="Opacity:" if en else "Яркость:"))
        sc_op = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.15, 1.00, 0.05)
        sc_op.set_hexpand(True)
        sc_op.set_draw_value(False)
        sc_op.set_value(float(cfg.get("opacity", 0.60)))
        def _on_op(sc):
            v = sc.get_value()
            lbl_op.set_text(f"{int(round(v * 100))}%")
            d = self._load_hud_cfg()
            d["opacity"] = round(v, 2)
            self._save_hud_cfg(d)
        sc_op.connect("value-changed", _on_op)
        row3.append(sc_op)
        inner.append(row3)

        all_metrics = [
            ("show_gpu", "GPU", True),
            ("show_cpu", "CPU", True),
            ("show_ram", "RAM", True),
            ("show_clk", "CLK", True),
            ("show_tdp", "TDP", True),
            ("show_fps", "FPS", True),
            ("show_fan_cpu", "FAN CPU", False),
            ("show_fan_gpu", "FAN GPU", False),
            ("show_vm_ram", "VM RAM", True),
            ("show_net", "NET", False),
            ("show_zram", "ZRAM", False),
            ("show_swap", "SWAP", False),
        ]
        if hw_backend.has_battery():
            all_metrics.append(("show_bat", "BAT", False))

        mgrid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
        cols = 2
        for idx, (mkey, mlabel, mdef) in enumerate(all_metrics):
            chk = Gtk.CheckButton(label=mlabel, active=bool(cfg.get(mkey, mdef)))
            chk.set_halign(Gtk.Align.START)
            def _on_chk(c, k=mkey):
                d = self._load_hud_cfg()
                d[k] = c.get_active()
                self._save_hud_cfg(d)
            chk.connect("toggled", _on_chk)
            mgrid.attach(chk, idx % cols, idx // cols, 1, 1)
        inner.append(mgrid)

        ui_polish_css = Gtk.CssProvider()
        ui_polish_css.load_from_string("""
            dropdown > button {
                background-color: rgba(255, 255, 255, 0.065);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 8px;
                padding: 3px 10px;
            }
            dropdown > button:hover {
                background-color: rgba(255, 255, 255, 0.11);
                border-color: rgba(255, 255, 255, 0.30);
            }
            spinbutton {
                min-width: 74px;
                background-color: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 8px;
            }
        """)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), ui_polish_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        card.append(inner)
        box.append(card)
        return box

    def _build_tdp_panel(self) -> Gtk.Box:
        self._tdp_edit_mode = False
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.append(_section_title(tr("Power limits")))

        btn_edit = Gtk.ToggleButton(label="✎", tooltip_text=tr("Режим редактирования: удалить ненужные пресеты"))
        def _on_edit_toggled(b):
            self._tdp_edit_mode = b.get_active()
            if self._tdp_edit_mode:
                b.add_css_class("suggested-action")
            else:
                b.remove_css_class("suggested-action")
            self._rebuild_tdp_grid()
            self._refresh_tdp_ui()
        btn_edit.connect("toggled", _on_edit_toggled)
        header.append(btn_edit)

        self._tdp_status = Gtk.Label(halign=Gtk.Align.END, hexpand=True)
        self._tdp_status.add_css_class("dim-label")
        header.append(self._tdp_status)
        header.append(self._build_add_tdp_btn())
        box.append(header)

        self._tdp_grid_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(self._tdp_grid_box)
        self._rebuild_tdp_grid()

        self._refresh_tdp_ui()
        GLib.timeout_add(5000, self._refresh_tdp_ui)
        return box

    def _on_tdp_clicked(self, _btn, key: str, cmd: str) -> None:
        try:
            pl1, pl2 = (int(float(x)) for x in key.split("/"))
            hw_backend.set_power_limits(pl1, pl2)
            py_upd = (
                "import os, re, subprocess; "
                "p = '/etc/throttled.conf'; "
                f"pl1, pl2 = {pl1}, {pl2}; "
                "txt = open(p).read() if os.path.exists(p) else '[GENERAL]\nEnabled: True\nSysfs_Power_Path: /sys/class/powercap/intel-rapl:0\n\n[AC]\nUpdate_Rate_s: 5\nPL1_TDP_W: 35\nPL1_Duration_s: 28\nPL2_TDP_W: 36\nPL2_Duration_S: 0.002\n\n[BATTERY]\nUpdate_Rate_s: 30\nPL1_TDP_W: 35\nPL1_Duration_s: 28\nPL2_TDP_W: 36\nPL2_Duration_S: 0.002\n'; "
                "txt = re.sub(r'(?im)^(\\s*PL1_TDP_W\\s*:).*', rf'\\g<1> {pl1}', txt); "
                "txt = re.sub(r'(?im)^(\\s*PL2_TDP_W\\s*:).*', rf'\\g<1> {pl2}', txt); "
                "open(p, 'w').write(txt); "
                "subprocess.call(['systemctl', 'restart', 'throttled'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)"
            )
            subprocess.Popen(["sudo", "-n", "python3", "-c", py_upd])
            self._active_tdp_key = f"{pl1}/{pl2}"
            self._rebuild_tdp_grid()
            GLib.timeout_add(300, self._refresh_tdp_ui)
            self._toasts.add_toast(Adw.Toast(title=f"TDP: {pl1}W / {pl2}W", timeout=2))
        except Exception as e:
            self.show_error(str(e))



    def _on_ota_result(self, data: dict, silent: bool) -> bool:
        if data.get("has_update"):
            rem = data.get("remote", {})
            sha = rem.get("COMMIT", "")[:7]
            msg = rem.get("MESSAGE", "New system update")
            dt = rem.get("DATE", "")
            dlg = Adw.AlertDialog(
                heading=tr("Доступно обновление Reimsbuntu (OTA)"),
                body=tr(f"На GitHub доступна новая версия системы (сборка {sha} от {dt}):\n\n«{msg}»\n\nХотите скачать и установить обновление прямо сейчас без флешки?")
            )
            dlg.add_response("later", tr("Позже"))
            dlg.add_response("update", tr("Обновить сейчас"))
            dlg.set_response_appearance("update", Adw.ResponseAppearance.SUGGESTED)
            def _on_resp(d, resp):
                if resp == "update":
                    self._run_ota_install()
            dlg.connect("response", _on_resp)
            dlg.present(self)
        elif not silent:
            self._toasts.add_toast(Adw.Toast(title=tr("У вас установлена актуальная версия Reimsbuntu"), timeout=3))
        return False

    def _run_ota_install(self) -> None:
        self._toasts.add_toast(Adw.Toast(title=tr("Загрузка и установка обновления Reimsbuntu..."), timeout=4))
        def _install_worker():
            rc = subprocess.call(["sudo", "-n", "/usr/local/bin/reimsbuntu-updater", "--apply"])
            GLib.idle_add(self._on_ota_finished, rc == 0)
        threading.Thread(target=_install_worker, daemon=True).start()

    def _on_ota_finished(self, ok: bool) -> bool:
        if ok:
            dlg = Adw.AlertDialog(
                heading=tr("Обновление успешно установлено!"),
                body=tr("Компоненты Reimsbuntu обновлены до последней версии с GitHub. Перезапустить оболочку сейчас, чтобы применить изменения?")
            )
            dlg.add_response("later", tr("Позже"))
            dlg.add_response("restart", tr("Перезапустить сейчас"))
            dlg.set_response_appearance("restart", Adw.ResponseAppearance.SUGGESTED)
            def _on_r(d, resp):
                if resp == "restart":
                    subprocess.Popen(["bash", "-c", "sleep 0.3 && reimsbuntu-gui &"])
                    self.get_application().quit()
            dlg.connect("response", _on_r)
            dlg.present(self)
        else:
            self.show_error(tr("Не удалось установить обновление. Проверьте подключение к интернету."))
        return False

    def _on_hud_sw(self, _sw, state: bool) -> bool:
        if state:
            if subprocess.call(["pgrep", "-f", "/usr/local/bin/cpu-hud"], stdout=subprocess.DEVNULL) != 0:
                subprocess.Popen(["nohup", "/usr/local/bin/cpu-hud"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["pkill", "-f", "/usr/local/bin/cpu-hud"])
        return False

    def _refresh_tdp_ui(self) -> bool:
        try:
            with open("/etc/throttled.conf") as f:
                text = f.read()
            m_ac = re.search(r"\[AC\](.*?)(?:\[|$)", text, re.S)
            ac = m_ac.group(1) if m_ac else text
            pl1 = re.search(r"^\s*PL1_TDP_W:\s*([0-9.]+)", ac, re.M | re.I).group(1)
            pl2 = re.search(r"^\s*PL2_TDP_W:\s*([0-9.]+)", ac, re.M | re.I).group(1)
            cur = f"{pl1}/{pl2}"
        except Exception:
            try:
                rapl_dir = "/sys/class/powercap/intel-rapl:0" if os.path.exists("/sys/class/powercap/intel-rapl:0") else "/sys/class/powercap/amd-rapl:0"
                p0 = int(open(f"{rapl_dir}/constraint_0_power_limit_uw").read().strip()) // 1_000_000
                p1_f = f"{rapl_dir}/constraint_1_power_limit_uw"
                p1 = int(open(p1_f).read().strip()) // 1_000_000 if os.path.exists(p1_f) else p0
                cur = f"{p0}/{p1}"
            except Exception:
                cur = "?"
        prober_busy = subprocess.call(["pgrep", "-f", "reimsbuntu-driver-prober"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        if prober_busy:
            self._was_prober_busy = True
            p_msg = tr("Установка служб TDP и драйверов...")
            try:
                import json as _js
                if os.path.exists("/tmp/reimsbuntu_prober_status.json"):
                    st_d = _js.load(open("/tmp/reimsbuntu_prober_status.json", encoding="utf-8"))
                    if st_d.get("message"):
                        p_msg = st_d["message"]
            except Exception:
                pass
            self._tdp_status.set_markup(f"<span foreground='#ff9f0a'><b>⏳ {GLib.markup_escape_text(p_msg)}</b></span>")
            for btn in self._tdp_btns.values():
                btn.set_sensitive(False)
        else:
            if getattr(self, "_was_prober_busy", False):
                self._was_prober_busy = False
                self._rebuild_tdp_grid()
                if hasattr(self, "_toasts"):
                    self._toasts.add_toast(Adw.Toast(title=tr("✔ Драйверы и службы TDP успешно настроены"), timeout=4))
            self._tdp_status.set_text(f"AC: {cur} W" if get_lang() == "en" else f"AC: {cur} Вт")
            for key, btn in self._tdp_btns.items():
                btn.set_sensitive(True)
                if key == cur:
                    btn.add_css_class("suggested-action")
                else:
                    btn.remove_css_class("suggested-action")
        return True

    def _build_side_panel(self) -> Gtk.Box:
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        side.set_size_request(250, -1)
        side.set_margin_top(20)
        side.set_margin_bottom(20)
        side.set_margin_start(12)
        side.set_margin_end(20)

        en = get_lang() == "en"
        lbl_vm = _section_title("MacOS VM (Reims)")
        lbl_vm.set_xalign(0.5)
        lbl_vm.set_halign(Gtk.Align.CENTER)
        side.append(lbl_vm)

        # Карточка первичной установки (показывается только пока reims-ctl и QEMU не установлены)
        self._vm_install_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._vm_install_box.add_css_class("card")
        self._vm_install_box.set_margin_top(12)
        inst_in = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        inst_in.set_margin_top(16); inst_in.set_margin_bottom(16)
        inst_in.set_margin_start(14); inst_in.set_margin_end(14)
        lbl_inst_desc = Gtk.Label(
            label="macOS virtualization engine (reims-ctl & QEMU) is not installed yet.\nClick below to download and set it up from the repository." if en else "Компоненты виртуализации macOS (reims-ctl и QEMU) ещё не установлены.\nНажмите кнопку ниже для загрузки и установки из репозитория.",
            xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER
        )
        lbl_inst_desc.add_css_class("dim-label")
        inst_in.append(lbl_inst_desc)

        self._btn_reims_install = Gtk.Button(label="⬇ Install reims-ctl" if en else "⬇ Установить reims-ctl")
        self._btn_reims_install.add_css_class("suggested-action")
        self._btn_reims_install.add_css_class("pill")
        self._btn_reims_install.connect("clicked", self._on_open_reims_updater)
        inst_in.append(self._btn_reims_install)
        self._vm_install_box.append(inst_in)
        side.append(self._vm_install_box)

        # Основной контейнер всех контролов ВМ (скрыт до полной установки reims-ctl)
        ctrl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._vm_controls_box = ctrl_box
        side.append(ctrl_box)

        self._reims_checking = True
        self._reims_ready = False
        self._reims_missing_msg = ""

        self._vm_status = Gtk.Label(label="Checking reims-ctl components..." if en else "Проверка компонентов reims-ctl...", xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER)
        self._vm_status.add_css_class("dim-label")
        ctrl_box.append(self._vm_status)

        self._btn_vm_start = Gtk.Button(label="▶ Start VM" if en else "▶ Запустить ВМ")
        self._btn_vm_start.add_css_class("suggested-action")
        self._btn_vm_start.set_sensitive(False)
        self._btn_vm_start.connect("clicked", self._on_vm_start_configured)
        ctrl_box.append(self._btn_vm_start)
        lbl_top_hint = Gtk.Label(
            label="Check reims-ctl in top bar first" if en else "Сначала проверьте reims-ctl в верхней панели",
            xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER
        )
        lbl_top_hint.add_css_class("dim-label")
        lbl_top_hint.add_css_class("caption")
        ctrl_box.append(lbl_top_hint)

        vm_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        vm_row.append(Gtk.Label(label="VM:" if en else "ВМ:", xalign=0.0, hexpand=True))
        real_vms = self._scan_reims_vms()
        self._has_real_vms = bool(real_vms)
        self._vm_list = real_vms if real_vms else ["No VMs found" if en else "ВМ не найдены"]
        self._dd_vm = Gtk.DropDown.new_from_strings(self._vm_list)
        if "tahoe" in self._vm_list:
            self._dd_vm.set_selected(self._vm_list.index("tahoe"))
        self._dd_vm.connect("notify::selected", self._on_vm_selected)
        vm_row.append(self._dd_vm)
        ctrl_box.append(vm_row)

        ram_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ram_row.append(Gtk.Label(label="Memory:" if en else "Память:", xalign=0.0, hexpand=True))
        self._ram_options = [f"{i}G" for i in range(1, 65)]
        _dd_css = Gtk.CssProvider()
        _dd_css.load_from_data(b"dropdown popover contents scrolledwindow { min-height: 180px;  }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), _dd_css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 200)
        self._dd_ram = Gtk.DropDown.new_from_strings(self._ram_options)
        self._dd_ram.set_selected(self._ram_options.index("13G"))
        self._dd_ram.connect("notify::selected", self._on_vm_param_changed)
        ram_row.append(self._dd_ram)
        ctrl_box.append(ram_row)

        cpu_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        cpu_row.append(Gtk.Label(label="CPU cores:" if en else "Ядра CPU:", xalign=0.0, hexpand=True))
        self._cpu_options = [str(i) for i in range(1, 65)]
        self._dd_cpu = Gtk.DropDown.new_from_strings(self._cpu_options)
        self._dd_cpu.set_selected(self._cpu_options.index("8"))
        self._dd_cpu.connect("notify::selected", self._on_vm_param_changed)
        cpu_row.append(self._dd_cpu)
        ctrl_box.append(cpu_row)

        gpu_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        gpu_row.append(Gtk.Label(label="GPU:" if en else "Карта:", xalign=0.0, hexpand=True))
        self._gpu_icds = self._scan_vulkan_icds()
        self._dd_gpu = Gtk.DropDown.new_from_strings([g[0] for g in self._gpu_icds])
        self._dd_gpu.connect("notify::selected", self._on_vm_param_changed)
        gpu_row.append(self._dd_gpu)
        ctrl_box.append(gpu_row)

        res_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        res_row.append(Gtk.Label(label="Screen:" if en else "Экран:", xalign=0.0, hexpand=True))
        self._res_options = ["1920x1080", "1600x900", "1366x768", "1280x720"]
        self._dd_res = Gtk.DropDown.new_from_strings(self._res_options)
        self._dd_res.connect("notify::selected", self._on_vm_param_changed)
        res_row.append(self._dd_res)
        ctrl_box.append(res_row)

        chk_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._chk_fullscreen = Gtk.CheckButton(label="Full-screen" if en else "Без рамок", active=True)
        self._chk_fullscreen.connect("toggled", self._on_vm_param_changed)
        chk_box.append(self._chk_fullscreen)
        self._chk_audio = Gtk.CheckButton(label="Audio" if en else "Звук", active=True)
        self._chk_audio.connect("toggled", self._on_vm_param_changed)
        chk_box.append(self._chk_audio)
        ctrl_box.append(chk_box)

        self._chk_capture = Gtk.CheckButton(label="Capture input" if en else "Захват ввода", active=False, tooltip_text=tr("Захватывать курсор мыши и системные клавиши внутри окна ВМ"))
        self._chk_capture.connect("toggled", self._on_vm_param_changed)
        ctrl_box.append(self._chk_capture)

        ctrl_box.append(Gtk.Separator())

        ctrl_box.append(Gtk.Separator())

        self._btn_tahoe_stop = Gtk.Button(label="■ Stop VM" if en else "■ Остановить")
        self._btn_tahoe_stop.connect("clicked", self._on_tahoe_stop)
        ctrl_box.append(self._btn_tahoe_stop)

        ctrl_box.append(Gtk.Separator())

        def _vec_btn(icon_name: str, text_lbl: str, tip: str, hexp: bool = False) -> Gtk.Button:
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, halign=Gtk.Align.CENTER)
            im = Gtk.Image.new_from_icon_name(icon_name)
            im.set_pixel_size(14)
            im.add_css_class("reims-accent-ico")
            lb = Gtk.Label(label=text_lbl)
            hb.append(im)
            hb.append(lb)
            b = Gtk.Button(child=hb, tooltip_text=tip, hexpand=hexp)
            return b

        self._btn_reims_upd = _vec_btn(
            "software-update-available-symbolic",
            "Update reims-ctl" if en else "Обновить reims-ctl",
            "Update reims-ctl & QEMU from source" if en else "Обновить reims-ctl и QEMU из исходников"
        )
        self._btn_reims_upd.connect("clicked", self._on_open_reims_updater)
        ctrl_box.append(self._btn_reims_upd)

        self._btn_oc_upd = _vec_btn(
            "emblem-system-symbolic",
            "Update OpenCore" if en else "Обновить OpenCore",
            "Rebuild OpenCore bootloader keeping Mac serials & UUID" if en else "Пересобрать загрузчик OpenCore с сохранением серийных номеров и UUID Mac"
        )
        self._btn_oc_upd.connect("clicked", self._on_update_opencore)
        ctrl_box.append(self._btn_oc_upd)

        lbl_oc_hint = Gtk.Label(
            label="Run after updating reims-ctl or before macOS updates (keeps Mac serials/iCloud)"
            if en else
            "Нажимайте после обновления reims-ctl или перед апдейтом macOS (сохраняет iCloud)",
            xalign=0.5,
            wrap=True,
            justify=Gtk.Justification.CENTER
        )
        lbl_oc_hint.add_css_class("dim-label")
        lbl_oc_hint.add_css_class("caption")
        ctrl_box.append(lbl_oc_hint)
        self._start_reims_doctor_check()

        ctrl_box.append(Gtk.Separator())

        snap_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        lbl_snap_t = Gtk.Label(label="Snapshots (qcow2)" if en else "Снимки ВМ (qcow2)", xalign=0.0, hexpand=True)
        lbl_snap_t.add_css_class("heading")
        snap_hdr.append(lbl_snap_t)
        self._btn_snap_save = Gtk.Button(label="+ Save" if en else "+ Снимок", tooltip_text=tr("Создать снимок состояния диска ВМ (когда ВМ остановлена)"))
        self._btn_snap_save.add_css_class("flat")
        self._btn_snap_save.connect("clicked", self._on_snap_save)
        snap_hdr.append(self._btn_snap_save)
        ctrl_box.append(snap_hdr)

        snap_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._snap_list = ["No snapshots" if en else "Нет снимков"]
        self._dd_snap = Gtk.DropDown.new_from_strings(self._snap_list)
        self._dd_snap.set_hexpand(True)
        snap_row.append(self._dd_snap)

        self._btn_snap_rest = Gtk.Button(label="↺", tooltip_text=tr("Откатить ВМ на выбранный снимок"))
        self._btn_snap_rest.connect("clicked", self._on_snap_restore)
        snap_row.append(self._btn_snap_rest)

        self._btn_snap_del = Gtk.Button(label="✕", tooltip_text=tr("Удалить выбранный снимок"))
        self._btn_snap_del.add_css_class("destructive-action")
        self._btn_snap_del.connect("clicked", self._on_snap_delete)
        snap_row.append(self._btn_snap_del)
        ctrl_box.append(snap_row)

        ctrl_box.append(Gtk.Separator())

        drv_hdr = Gtk.Label(label="Drivers & Passthrough" if en else "Драйверы и проброс", xalign=0.0)
        drv_hdr.add_css_class("heading")
        ctrl_box.append(drv_hdr)

        disk_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        disk_row.append(Gtk.Label(label="Disk:" if en else "Диск:", xalign=0.0, hexpand=True))
        self._disk_options = ["nvme", "virtio", "ahci"]
        self._dd_disk = Gtk.DropDown.new_from_strings(self._disk_options)
        self._dd_disk.connect("notify::selected", self._on_vm_param_changed)
        disk_row.append(self._dd_disk)
        ctrl_box.append(disk_row)

        aud_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        aud_row.append(Gtk.Label(label="Audio drv:" if en else "Аудио drv:", xalign=0.0, hexpand=True))
        self._aud_options = ["pipewire", "pa", "alsa", "auto"]
        self._dd_aud_drv = Gtk.DropDown.new_from_strings(self._aud_options)
        self._dd_aud_drv.connect("notify::selected", self._on_vm_param_changed)
        aud_row.append(self._dd_aud_drv)
        ctrl_box.append(aud_row)

        disp_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        disp_row.append(Gtk.Label(label="Displays:" if en else "Экраны:", xalign=0.0, hexpand=True))
        self._disp_options = ["1", "2", "3", "4"]
        self._dd_displays = Gtk.DropDown.new_from_strings(self._disp_options)
        self._dd_displays.connect("notify::selected", self._on_vm_param_changed)
        disp_row.append(self._dd_displays)
        ctrl_box.append(disp_row)

        usb_hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        usb_hdr_row.append(Gtk.Label(label="USB Devices (excl. BT/Mouse):" if en else "USB (без BT и мыши):", xalign=0.0, hexpand=True))
        btn_usb_ref = Gtk.Button(label="↻", tooltip_text=tr("Обновить список USB-устройств"))
        btn_usb_ref.add_css_class("flat")
        btn_usb_ref.connect("clicked", lambda _b: self._rebuild_usb_list())
        usb_hdr_row.append(btn_usb_ref)
        ctrl_box.append(usb_hdr_row)

        self._usb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ctrl_box.append(self._usb_box)

        ctrl_box.append(Gtk.Separator())

        diag_hdr = Gtk.Label(label="Installer & Diagnostics" if en else "Образ и диагностика", xalign=0.0)
        diag_hdr.add_css_class("heading")
        ctrl_box.append(diag_hdr)

        inst_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        inst_row.append(Gtk.Label(label="Installer:" if en else "Образ:", xalign=0.0, hexpand=True))
        self._btn_vm_insert = _vec_btn(
            "media-optical-symbolic",
            "Mount" if en else "Вставить",
            "Attach macOS .dmg/.img installer for next boot (reims-ctl insert)" if en else "Подключить установочный образ .dmg/.img к ВМ"
        )
        self._btn_vm_insert.connect("clicked", self._on_vm_insert_installer)
        inst_row.append(self._btn_vm_insert)

        self._btn_vm_eject = _vec_btn(
            "media-eject-symbolic",
            "Eject" if en else "Извлечь",
            "Detach installer image from VM (reims-ctl eject)" if en else "Отключить установочный образ от ВМ"
        )
        self._btn_vm_eject.connect("clicked", self._on_vm_eject_installer)
        inst_row.append(self._btn_vm_eject)
        ctrl_box.append(inst_row)

        tools_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._btn_vm_logs = _vec_btn(
            "utilities-terminal-symbolic",
            "VM Logs" if en else "Логи ВМ",
            "View QEMU & serial boot logs (reims-ctl logs)" if en else "Посмотреть логи QEMU и загрузки ВМ",
            hexp=True
        )
        self._btn_vm_logs.connect("clicked", self._on_vm_show_logs)
        tools_row.append(self._btn_vm_logs)

        self._btn_vm_report = _vec_btn(
            "dialog-warning-symbolic",
            "Bug Report" if en else "Отчёт",
            "Export VM logs, settings & host info ZIP to Downloads (reims-ctl report)" if en else "Сохранить ZIP-архив с логами и настройками ВМ в Загрузки",
            hexp=True
        )
        self._btn_vm_report.connect("clicked", self._on_vm_export_report)
        tools_row.append(self._btn_vm_report)
        ctrl_box.append(tools_row)

        self._is_vm_paused = False
        self._was_vm_running = False
        self._sync_disp = False
        self._load_selected_vm_cfg()
        self._refresh_side_ui()
        GLib.timeout_add(3000, self._refresh_side_ui)
        return side

    def _get_vm_display(self):
        try:
            txt = open(os.path.expanduser(f"~/.local/share/reims-ctl/vms/{self._selected_vm_name()}/vm.toml")).read()
            fs = "borderless = true" in txt
            res = "1920x1080"
            for line in txt.splitlines():
                if line.strip().startswith("resolution"):
                    res = line.split('"')[1]
            return fs, res
        except Exception:
            return True, "1920x1080"

    def _save_vm_display(self, fs, res):
        p = os.path.expanduser("~/.local/share/reims-ctl/vms/tahoe/vm.toml")
        lines = open(p).read().splitlines()
        out = []
        has_b = False
        for line in lines:
            st = line.strip()
            if st.startswith("borderless"):
                out.append("borderless = " + ("true" if fs else "false"))
                has_b = True
            elif st.startswith("resolution"):
                out.append(f'resolution = "{res}"')
            else:
                out.append(line)
                if st == "[display]" and not any(x.strip().startswith("borderless") for x in lines):
                    out.append("borderless = " + ("true" if fs else "false"))
        open(p, "w").write(chr(10).join(out) + chr(10))
        mode_str = "Full-screen" if fs else ("Windowed" if get_lang() == "en" else "Окно")
        self._toasts.add_toast(Adw.Toast(title=f"Display: {mode_str} ({res})" if get_lang() == "en" else f"Дисплей: {mode_str} ({res})", timeout=2))

    def _on_fs_toggled(self, chk):
        if getattr(self, "_sync_disp", False):
            return
        self._sync_disp = True
        fs = chk.get_active()
        if fs:
            self._res_dropdown.set_selected(0)
        elif self._res_dropdown.get_selected() == 0:
            self._res_dropdown.set_selected(1)
        res = self._resolutions[self._res_dropdown.get_selected()]
        self._save_vm_display(fs, res)
        self._sync_disp = False

    def _on_res_changed(self, dd, _):
        if getattr(self, "_sync_disp", False):
            return
        self._sync_disp = True
        idx = dd.get_selected()
        if idx != 0 and self._chk_fullscreen.get_active():
            self._chk_fullscreen.set_active(False)
        res = self._resolutions[idx]
        self._save_vm_display(self._chk_fullscreen.get_active(), res)
        self._sync_disp = False

    def _release_g305_to_linux(self):
        pass

    def _on_g305_to_mac(self, _btn):
        pass

    def _on_g305_to_linux(self, _btn):
        subprocess.Popen(["killall", "deskflow", "deskflow-core"], stderr=subprocess.DEVNULL)

    def _get_pactl_devices(self, kind: str) -> tuple:
        return self._list_pactl_devices(kind.rstrip("s"))

    def _list_pactl_devices(self, kind: str) -> tuple:
        items = []
        default_name = ""
        try:
            default_name = subprocess.check_output(["pactl", f"get-default-{kind}"], stderr=subprocess.DEVNULL).decode().strip()
            out = subprocess.check_output(["pactl", "list", f"{kind}s"], stderr=subprocess.DEVNULL).decode("utf-8", "ignore")
            cur_name, cur_desc = None, None
            for line in out.splitlines():
                st = line.strip()
                if st.startswith("Name: "):
                    cur_name = st.split(": ", 1)[1].strip()
                elif st.startswith("Description: "):
                    cur_desc = st.split(": ", 1)[1].strip()
                    if cur_name and cur_desc:
                        if ".monitor" in cur_name:
                            cur_name, cur_desc = None, None
                            continue
                        short_desc = cur_desc.replace("Built-in Audio ", "").replace("Analog Stereo", "").strip() or cur_desc
                        items.append((cur_name, short_desc))
                        cur_name, cur_desc = None, None
        except Exception:
            pass
        return items, default_name

    def _build_audio_panel(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.add_css_class("card")
        box.set_margin_top(2)
        box.set_margin_bottom(2)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        inner.set_margin_top(8)
        inner.set_margin_bottom(8)
        inner.set_margin_start(8)
        inner.set_margin_end(8)

        out_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._btn_out_mute = Gtk.Button(label="🔊", tooltip_text=tr("Вкл/Выкл звук"))
        self._btn_out_mute.set_size_request(30, 26)
        self._btn_out_mute.connect("clicked", lambda _b: (subprocess.Popen(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"]), GLib.timeout_add(150, self._sync_audio_ui)))
        out_row.append(self._btn_out_mute)

        self._syncing_audio = False
        adj_out = Gtk.Adjustment(value=50, lower=0, upper=100, step_increment=2, page_increment=5, page_size=0)
        self._scale_out = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj_out, hexpand=True)
        self._scale_out.set_draw_value(False)
        self._scale_out.connect("value-changed", self._on_out_vol_changed)
        out_row.append(self._scale_out)

        self._lbl_out_vol = Gtk.Label(label="50%", xalign=1.0)
        self._lbl_out_vol.add_css_class("numeric")
        self._lbl_out_vol.set_size_request(34, -1)
        out_row.append(self._lbl_out_vol)
        inner.append(out_row)

        self._sinks_data, def_sink = self._get_pactl_devices("sinks")
        sink_labels = [d[1] for d in self._sinks_data] or [tr("Нет устройств")]
        self._dd_sink = Gtk.DropDown.new_from_strings(sink_labels)
        for idx, (sname, _) in enumerate(self._sinks_data):
            if sname == def_sink:
                self._dd_sink.set_selected(idx)
                break
        self._dd_sink.connect("notify::selected", self._on_sink_selected)
        inner.append(self._dd_sink)

        inner.append(Gtk.Separator())

        in_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._btn_in_mute = Gtk.Button(label="🎙", tooltip_text=tr("Вкл/Выкл микрофон"))
        self._btn_in_mute.set_size_request(30, 26)
        self._btn_in_mute.connect("clicked", lambda _b: (subprocess.Popen(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "toggle"]), GLib.timeout_add(150, self._sync_audio_ui)))
        in_row.append(self._btn_in_mute)

        adj_in = Gtk.Adjustment(value=80, lower=0, upper=100, step_increment=2, page_increment=5, page_size=0)
        self._scale_in = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj_in, hexpand=True)
        self._scale_in.set_draw_value(False)
        self._scale_in.connect("value-changed", self._on_in_vol_changed)
        in_row.append(self._scale_in)

        self._lbl_in_vol = Gtk.Label(label="80%", xalign=1.0)
        self._lbl_in_vol.add_css_class("numeric")
        self._lbl_in_vol.set_size_request(34, -1)
        in_row.append(self._lbl_in_vol)
        inner.append(in_row)

        self._sources_data, def_src = self._get_pactl_devices("sources")
        src_labels = [d[1] for d in self._sources_data] or [tr("Нет микрофонов")]
        self._dd_source = Gtk.DropDown.new_from_strings(src_labels)
        for idx, (sname, _) in enumerate(self._sources_data):
            if sname == def_src:
                self._dd_source.set_selected(idx)
                break
        self._dd_source.connect("notify::selected", self._on_source_selected)
        inner.append(self._dd_source)

        box.append(inner)
        self._sync_audio_ui()
        GLib.timeout_add(5000, self._sync_audio_ui)
        return box

    def _on_out_vol_changed(self, scale: Gtk.Scale) -> None:
        if getattr(self, "_syncing_audio", False):
            return
        v = int(round(scale.get_value()))
        self._lbl_out_vol.set_text(f"{v}%")
        subprocess.Popen(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{v}%"])

    def _on_in_vol_changed(self, scale: Gtk.Scale) -> None:
        if getattr(self, "_syncing_audio", False):
            return
        v = int(round(scale.get_value()))
        self._lbl_in_vol.set_text(f"{v}%")
        subprocess.Popen(["pactl", "set-source-volume", "@DEFAULT_SOURCE@", f"{v}%"])

    def _on_sink_selected(self, dd: Gtk.DropDown, _pspec) -> None:
        if getattr(self, "_syncing_audio", False):
            return
        idx = dd.get_selected()
        if 0 <= idx < len(self._sinks_data):
            sname = self._sinks_data[idx][0]
            cmd = f"pactl set-default-sink '{sname}'; for id in $(pactl list short sink-inputs | cut -f1); do pactl move-sink-input $id '{sname}'; done"
            subprocess.Popen(["bash", "-c", cmd])
            GLib.timeout_add(200, self._sync_audio_ui)

    def _on_source_selected(self, dd: Gtk.DropDown, _pspec) -> None:
        if getattr(self, "_syncing_audio", False):
            return
        idx = dd.get_selected()
        if 0 <= idx < len(self._sources_data):
            sname = self._sources_data[idx][0]
            subprocess.Popen(["pactl", "set-default-source", sname])
            GLib.timeout_add(200, self._sync_audio_ui)

    def _sync_audio_ui(self) -> bool:
        try:
            self._syncing_audio = True
            if not getattr(self, "_sinks_data", None):
                sinks, def_s = self._get_pactl_devices("sinks")
                if sinks:
                    self._sinks_data = sinks
                    self._dd_sink.set_model(Gtk.StringList.new([d[1] for d in sinks]))
                    for idx, (sn, _) in enumerate(sinks):
                        if sn == def_s:
                            self._dd_sink.set_selected(idx)
                            break
            if not getattr(self, "_sources_data", None):
                srcs, def_src = self._get_pactl_devices("sources")
                if srcs:
                    self._sources_data = srcs
                    self._dd_source.set_model(Gtk.StringList.new([d[1] for d in srcs]))
                    for idx, (sn, _) in enumerate(srcs):
                        if sn == def_src:
                            self._dd_source.set_selected(idx)
                            break
            v_out = subprocess.check_output(["pactl", "get-sink-volume", "@DEFAULT_SINK@"], stderr=subprocess.DEVNULL, timeout=0.5).decode()
            m_out = re.search(r"(\d+)%", v_out)
            if m_out:
                val = min(100, int(m_out.group(1)))
                self._scale_out.set_value(val)
                self._lbl_out_vol.set_text(f"{val}%")
            mute_o = subprocess.check_output(["pactl", "get-sink-mute", "@DEFAULT_SINK@"], stderr=subprocess.DEVNULL, timeout=0.5).decode()
            self._btn_out_mute.set_label("🔇" if "yes" in mute_o else "🔊")

            v_in = subprocess.check_output(["pactl", "get-source-volume", "@DEFAULT_SOURCE@"], stderr=subprocess.DEVNULL, timeout=0.5).decode()
            m_in = re.search(r"(\d+)%", v_in)
            if m_in:
                val_i = min(100, int(m_in.group(1)))
                self._scale_in.set_value(val_i)
                self._lbl_in_vol.set_text(f"{val_i}%")
            mute_i = subprocess.check_output(["pactl", "get-source-mute", "@DEFAULT_SOURCE@"], stderr=subprocess.DEVNULL, timeout=0.5).decode()
            self._btn_in_mute.set_label("🔇" if "yes" in mute_i else "🎙")
        except Exception:
            pass
        finally:
            self._syncing_audio = False
        return True

    def _on_deskflow_restart(self, _btn):
        subprocess.Popen(["bash", "-c", "killall deskflow deskflow-core 2>/dev/null; sleep 0.3; nohup deskflow --minimized >/dev/null 2>&1 &"])
        self._toasts.add_toast(Adw.Toast(title=tr("Клиент Deskflow перезапущен в трей"), timeout=2))

    def _launch_reims_vm_with_deps(self, vm_name: str, gb: int) -> None:
        self._on_vm_param_changed()
        rbin = self._reims_bin()
        start_cmd = f'(sleep 60 && nohup deskflow --minimized >/dev/null 2>&1 &) ; setsid {rbin} start {vm_name} >/tmp/reims-vm.log 2>&1 &'
        has_spice = subprocess.call(['bash', '-c', 'ldconfig -p | grep -q libspice-server.so.1']) == 0
        has_udev = os.path.exists('/etc/udev/rules.d/70-reims-ctl-usb.rules')
        if has_spice and has_udev:
            subprocess.Popen(['bash', '-c', start_cmd])
            self._toasts.add_toast(Adw.Toast(title=f'Starting {vm_name} ({gb} GB)...' if get_lang() == 'en' else f'Запуск {vm_name} ({gb} ГБ)...', timeout=3))
            GLib.timeout_add(800, self._refresh_side_ui)
            return
        self._toasts.add_toast(Adw.Toast(title=tr('Установка зависимостей QEMU (libspice-server1) перед запуском ВМ...'), timeout=4))
        setup_sh = (
            'echo "=== Подготовка зависимостей QEMU / reims-ctl ==="; '
            'sudo apt-get update && sudo apt-get install -y libspice-server1; '
            'echo \'SUBSYSTEM=="usb", MODE="0666"\' | sudo tee /etc/udev/rules.d/70-reims-ctl-usb.rules >/dev/null; '
            'sudo udevadm control --reload-rules 2>/dev/null || true; '
            'echo "=== Зависимости готовы! Запуск ВМ... ==="; '
            f'{start_cmd} sleep 2'
        )
        subprocess.Popen(['qterminal', '-e', 'bash', '-c', setup_sh])
        GLib.timeout_add(3000, self._refresh_side_ui)

    def _on_tahoe_run(self, _b, gb):
        self._launch_reims_vm_with_deps(self._selected_vm_name(), gb)

    def _on_tahoe_pause(self, _btn):
        sig = "-CONT" if self._is_vm_paused else "-STOP"
        cmd = f'PID=$(pgrep -f "/bin/[q]emu-system-x86_64"); [ -n "$PID" ] && kill {sig} $PID 2>/dev/null'
        subprocess.Popen(["bash", "-c", cmd])
        self._toasts.add_toast(Adw.Toast(title=tr("Tahoe снята с паузы") if self._is_vm_paused else tr("Tahoe на паузе (CPU/GPU = 0)"), timeout=2))
        GLib.timeout_add(300, self._refresh_side_ui)

    def _ungrab_vm_window(self):
        subprocess.Popen(["bash", "-c", "xdotool key XF86Ungrab 2>/dev/null || true; wmctrl -a Reimsbuntu 2>/dev/null || true"])

    def _on_tahoe_stop(self, _btn):
        cmd = 'PID=$(pgrep -f "/bin/[q]emu-system-x86_64"); [ -n "$PID" ] && kill -CONT $PID 2>/dev/null && kill -9 $PID 2>/dev/null; pkill -9 -f "[r]eims-ctl start tahoe" 2>/dev/null'
        subprocess.Popen(["bash", "-c", cmd])
        self._ungrab_vm_window(); self._release_g305_to_linux(); subprocess.Popen(["killall", "deskflow", "deskflow-core"], stderr=subprocess.DEVNULL)
        self._toasts.add_toast(Adw.Toast(title=tr("macOS VM остановлена"), timeout=2))
        GLib.timeout_add(300, self._refresh_side_ui)

    def _on_hibernate_clicked(self, _btn):
        subprocess.Popen(["/usr/local/bin/safe-hibernate"])

    def _refresh_side_ui(self):
        try:
            pid = subprocess.check_output(["pgrep", "-f", "qemu-system-x86"], stderr=subprocess.DEVNULL, timeout=0.5).decode().strip().splitlines()
            if pid:
                st = subprocess.check_output(["ps", "-o", "state=", "-p", pid[0]], stderr=subprocess.DEVNULL, timeout=0.5).decode().strip()
            else:
                st = ""
        except Exception:
            st = ""

        if hasattr(self, "_lbl_sys_clock"):
            import glob
            bat_s = ""
            for bdir in sorted(glob.glob("/sys/class/power_supply/BAT*")):
                try:
                    cap = open(f"{bdir}/capacity").read().strip()
                    bst = open(f"{bdir}/status").read().strip()
                    ico = "⚡" if bst == "Charging" else "🔋"
                    bat_s = f"{ico} {cap}%"
                    break
                except Exception:
                    pass
            self._lbl_sys_clock.set_text(bat_s)

        running, paused = bool(st), ("T" in st)
        reims_installed = self._is_reims_installed()
        if hasattr(self, "_vm_install_box") and hasattr(self, "_vm_controls_box"):
            was_hidden = not self._vm_controls_box.get_visible()
            self._vm_install_box.set_visible(not reims_installed)
            self._vm_install_box.set_can_target(not reims_installed)
            self._vm_controls_box.set_visible(reims_installed)
            self._vm_controls_box.set_can_target(reims_installed)
            if reims_installed and was_hidden:
                self._start_reims_doctor_check()
            if not reims_installed and hasattr(self, "_btn_reims_install"):
                self._btn_reims_install.set_sensitive(True)
        if hasattr(self, "_tray_box"):
            self._tray_box.set_visible(False)
            child = self._tray_box.get_first_child()
            while child:
                nxt = child.get_next_sibling()
                self._tray_box.remove(child)
                child = nxt

            def _add_pill(text, tip, cmd=None, accent=False):
                b = Gtk.Button(label=text, tooltip_text=tip)
                b.set_valign(Gtk.Align.CENTER)
                if accent:
                    b.add_css_class("suggested-action")
                if cmd:
                    b.connect("clicked", lambda _x, c=cmd: subprocess.Popen(["bash", "-c", c]))
                self._tray_box.append(b)

            if running:
                st_txt = "⏸ Tahoe" if paused else "🟢 Tahoe"
                _add_pill(st_txt, tr("macOS Tahoe активна"), accent=not paused)



            df_run = subprocess.call(["pgrep", "-f", "[d]eskflow"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
            if hasattr(self, "_btn_df_left"):
                if df_run:
                    self._btn_df_left.add_css_class("suggested-action")
                else:
                    self._btn_df_left.remove_css_class("suggested-action")


            if os.path.exists("/tmp/tgpu.active"):
                _add_pill("⚡ TGPU", (f"{self._detect_gpu_name()} locked at max clocks (P0)" if get_lang() == "en" else f"{self._detect_gpu_name()} зафиксирована на макс. частотах"))

            if subprocess.call(["pgrep", "-f", "/usr/local/bin/[c]pu-hud"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
                _add_pill("📊 HUD", tr("Угловой оверлей активен"))

            # Индикатор состояния интернета в левом баре (zero-background)
            net_open_cmd = (
                'if command -v nm-connection-editor >/dev/null 2>&1; then setsid nm-connection-editor >/dev/null 2>&1 & '
                'elif command -v nmtui >/dev/null 2>&1; then setsid qterminal -e nmtui >/dev/null 2>&1 & fi'
            )
            net_label = ""
            net_tip = ""
            net_online = False
            try:
                nm_out = subprocess.check_output(
                    ["nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "dev"],
                    stderr=subprocess.DEVNULL, timeout=0.35
                ).decode("utf-8", errors="ignore")
                for line in nm_out.splitlines():
                    parts = line.split(":")
                    if len(parts) >= 3 and parts[1] == "connected":
                        ntype, conn = parts[0], parts[2]
                        net_online = True
                        if ntype == "wifi":
                            net_label = f"📶 {conn[:16]}"
                            net_tip = tr(f"Подключено к Wi-Fi: {conn} (нажмите для настройки)")
                        else:
                            net_label = "🌐 Ethernet"
                            net_tip = tr(f"Проводная сеть активна: {conn}")
                        break
            except Exception:
                pass

            if not net_online:
                # Фолбэк через маршруты ядра, если nmcli не установлен
                try:
                    rt = open("/proc/net/route").read().splitlines()[1:]
                    if any(len(r.split()) > 1 and r.split()[1] == "00000000" for r in rt):
                        net_online = True
                        net_label = "🌐 Online"
                        net_tip = tr("Подключение к интернету активно")
                except Exception:
                    pass

            if net_online:
                _add_pill(net_label, net_tip, net_open_cmd, accent=True)
            else:
                _add_pill(tr("⚠️ Нет сети"), tr("Нет подключения к интернету (нажмите для настройки Wi-Fi)"), net_open_cmd, accent=False)


            if subprocess.call(["pgrep", "-f", "chromium"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
                _add_pill("🌐 Web", tr("Chromium запущен (нажать чтобы открыть)"), "for b in chromium chromium-browser google-chrome firefox; do command -v $b >/dev/null 2>&1 && setsid $b https://google.com >/dev/null 2>&1 & break; done")
        if getattr(self, "_was_vm_running", False) and not running:
            self._ungrab_vm_window(); self._release_g305_to_linux(); subprocess.Popen(["killall", "deskflow", "deskflow-core"], stderr=subprocess.DEVNULL)
        self._was_vm_running = running
        self._is_vm_paused = paused

        if hasattr(self, "_dd_vm"):
            real_vms = self._scan_reims_vms()
            has_vms_now = bool(real_vms)
            disp_list = real_vms if has_vms_now else ["No VMs found" if get_lang() == "en" else "ВМ не найдены"]
            if disp_list != getattr(self, "_vm_list", []) or has_vms_now != getattr(self, "_has_real_vms", False):
                prev_vm = self._selected_vm_name()
                self._has_real_vms = has_vms_now
                self._vm_list = disp_list
                self._sync_disp = True
                self._dd_vm.set_model(Gtk.StringList.new(self._vm_list))
                if has_vms_now and prev_vm in self._vm_list:
                    self._dd_vm.set_selected(self._vm_list.index(prev_vm))
                elif has_vms_now and "tahoe" in self._vm_list:
                    self._dd_vm.set_selected(self._vm_list.index("tahoe"))
                else:
                    self._dd_vm.set_selected(0)
                self._sync_disp = False
                if has_vms_now:
                    self._load_selected_vm_cfg()

        has_vms = getattr(self, "_has_real_vms", False)
        try:
            cur_vm = self._selected_vm_name()
            if cur_vm:
                txt = open(os.path.expanduser(f"~/.local/share/reims-ctl/vms/{cur_vm}/vm.toml")).read()
                m = re.search(r"^memory_mib\s*=\s*(\d+)", txt, re.M)
                mem_gb = str(int(m.group(1)) // 1024) if m else self._ram_options[self._dd_ram.get_selected()].rstrip("G")
            else:
                mem_gb = self._ram_options[self._dd_ram.get_selected()].rstrip("G") if hasattr(self, "_dd_ram") else "?"
        except Exception:
            mem_gb = self._ram_options[self._dd_ram.get_selected()].rstrip("G") if hasattr(self, "_dd_ram") else "?"

        busy_srv = getattr(self, "_services_updating", False)
        chk_reims = getattr(self, "_reims_checking", False)
        ok_reims = getattr(self, "_reims_ready", True)
        self._dd_vm.set_sensitive((not running) and has_vms)
        has_snaps = getattr(self, "_has_real_snaps", False)
        if hasattr(self, "_btn_snap_save"):
            self._btn_snap_save.set_sensitive((not running) and has_vms)
        if hasattr(self, "_dd_snap"):
            self._dd_snap.set_sensitive((not running) and has_vms and has_snaps)
        if hasattr(self, "_btn_snap_rest"):
            self._btn_snap_rest.set_sensitive((not running) and has_vms and has_snaps)
        if hasattr(self, "_btn_snap_del"):
            self._btn_snap_del.set_sensitive((not running) and has_vms and has_snaps)
        for w in (self._dd_ram, self._dd_cpu, self._dd_gpu, self._dd_res, self._chk_fullscreen, self._chk_audio):
            w.set_sensitive((not running) and has_vms)
        self._btn_vm_start.set_sensitive((not running) and (not busy_srv) and (not chk_reims) and ok_reims and has_vms)
        if chk_reims:
            self._btn_vm_start.set_tooltip_text(tr("Проверка компонентов reims-ctl..."))
        elif not ok_reims:
            self._btn_vm_start.set_tooltip_text(getattr(self, "_reims_missing_msg", "") or tr("Не все компоненты установлены — нажмите Update reims-ctl"))
        elif not has_vms:
            self._btn_vm_start.set_tooltip_text(tr("Сначала создайте ВМ через кнопку «reims-ctl» в верхней панели"))
        elif busy_srv:
            self._btn_vm_start.set_tooltip_text(tr("Запуск ВМ заблокирован: идёт обновление драйверов и служб"))
        else:
            self._btn_vm_start.set_tooltip_text("")
        self._btn_tahoe_stop.set_sensitive(running)
        if hasattr(self, "_btn_oc_upd"):
            self._btn_oc_upd.set_sensitive((not running) and has_vms and ok_reims)

        if running:
            self._vm_status.set_text((f"Status: {'Paused' if paused else 'Running'} ({mem_gb} GB)" if get_lang() == "en" else f"Статус: {'Пауза' if paused else 'Запущена'} ({mem_gb} GB)"))
        elif chk_reims:
            self._vm_status.set_text("Checking reims-ctl components..." if get_lang() == "en" else "Проверка компонентов reims-ctl...")
        elif not ok_reims:
            self._vm_status.set_markup(
                "<span foreground='#ff9f0a'><b>⚠ Missing components! Run «Update reims-ctl»</b></span>"
                if get_lang() == "en" else
                "<span foreground='#ff9f0a'><b>⚠ Не все компоненты установлены! Нажмите «Update reims-ctl»</b></span>"
            )
        elif not has_vms:
            self._vm_status.set_markup(
                "<span foreground='#ff9f0a'><b>No VMs found — open «reims-ctl» in top bar</b></span>"
                if get_lang() == "en" else
                "<span foreground='#ff9f0a'><b>ВМ не найдены — нажмите «reims-ctl» вверху</b></span>"
            )
        else:
            self._vm_status.set_text((f"Status: Stopped ({mem_gb} GB)" if get_lang() == "en" else f"Статус: Стоп ({mem_gb} GB)"))
        return True

    def _read_msr_reg(self, reg: str):
        for cmd in (["sudo", "-n", "rdmsr", "-p0", reg], ["rdmsr", "-p0", reg]):
            try:
                out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=0.5).decode().strip()
                return int(out, 16)
            except Exception:
                continue
        return None

    def _find_rapl_energy_path(self) -> str:
        for cand in (
            "/sys/class/powercap/intel-rapl/intel-rapl:0/energy_uj",
            "/sys/class/powercap/intel-rapl:0/energy_uj",
        ):
            if os.path.exists(cand):
                return cand
        return ""

    def _detect_gpu_caps(self) -> dict:
        info = {
            "vendor": "none",
            "name": "Integrated GPU",
            "max_clk": 2100, "max_mclk": 7000, "coolbits": False, "prime_avail": os.path.exists("/usr/bin/prime-select"),
            "min_clk": 200,
            "cur_clk": 0,
            "pwr_cur": 0.0,
            "pwr_lim": None,
            "pwr_min": 15,
            "pwr_max": 150,
            "util": 0,
            "amd_dpm": "",
            "amd_cap": "",
            "amd_hwmon": "",
            "intel_dir": "",
        }
        # 1. NVIDIA (nvidia-smi)
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name,power.draw,power.limit,power.min_limit,power.max_limit,clocks.gr,clocks.max.gr,utilization.gpu", "--format=csv,noheader,nounits"],
                stderr=subprocess.DEVNULL, timeout=1.2
            ).decode("utf-8", "ignore").strip()
            if out:
                parts = [x.strip() for x in out.splitlines()[0].split(",")]
                info["vendor"] = "nvidia"
                info["name"] = parts[0]
                try: info["pwr_cur"] = float(parts[1])
                except Exception: pass
                try:
                    if parts[2] not in ("[N/A]", "N/A", ""):
                        info["pwr_lim"] = int(round(float(parts[2])))
                except Exception: pass
                try:
                    if parts[3] not in ("[N/A]", "N/A", ""):
                        info["pwr_min"] = max(5, int(round(float(parts[3]))))
                except Exception: pass
                try:
                    if parts[4] not in ("[N/A]", "N/A", ""):
                        info["pwr_max"] = max(15, int(round(float(parts[4]))))
                except Exception: pass
                try: info["cur_clk"] = int(float(parts[5]))
                except Exception: pass
                try:
                    if parts[6] not in ("[N/A]", "N/A", ""):
                        info["max_clk"] = max(600, int(float(parts[6])))
                except Exception: pass
                try: info["util"] = int(float(parts[7]))
                except Exception: pass
                return info
        except Exception:
            pass

        # 2. AMD Radeon (sysfs DPM + pp_dpm_sclk + hwmon)
        for dpm in glob.glob("/sys/class/drm/card*/device/power_dpm_force_performance_level"):
            dev_dir = os.path.dirname(dpm)
            info["vendor"] = "amd"
            info["name"] = "AMD Radeon GPU"
            info["amd_dpm"] = dpm
            info["amd_dev"] = dev_dir
            sclk_p = os.path.join(dev_dir, "pp_dpm_sclk")
            if os.path.exists(sclk_p):
                info["amd_sclk"] = sclk_p
                try:
                    mhz_vals = [int(m) for m in re.findall(r"(\d+)\s*Mhz", open(sclk_p).read(), re.I)]
                    if mhz_vals:
                        info["min_clk"] = min(mhz_vals)
                        info["max_clk"] = max(max(mhz_vals), 600)
                except Exception:
                    pass
            hms = glob.glob(os.path.join(dev_dir, "hwmon/hwmon*"))
            if hms:
                info["amd_hwmon"] = hms[0]
                cap_p = os.path.join(hms[0], "power1_cap")
                if os.path.exists(cap_p):
                    info["amd_cap"] = cap_p
                    try:
                        info["pwr_lim"] = int(open(cap_p).read().strip()) // 1_000_000
                        cmin = cap_p.replace("power1_cap", "power1_cap_min")
                        cmax = cap_p.replace("power1_cap", "power1_cap_max")
                        if os.path.exists(cmin): info["pwr_min"] = max(5, int(open(cmin).read().strip()) // 1_000_000)
                        if os.path.exists(cmax): info["pwr_max"] = max(15, int(open(cmax).read().strip()) // 1_000_000)
                    except Exception:
                        pass
            return info

        # 3. Intel Iris Xe / UHD / Arc (sysfs gt_max_freq_mhz)
        for gt_max in glob.glob("/sys/class/drm/card*/gt_max_freq_mhz"):
            cdir = os.path.dirname(gt_max)
            info["vendor"] = "intel"
            info["name"] = "Intel Graphics (Iris / UHD / Arc)"
            info["intel_dir"] = cdir
            try:
                rp0 = os.path.join(cdir, "gt_RP0_freq_mhz")
                rpn = os.path.join(cdir, "gt_RPn_freq_mhz")
                if os.path.exists(rp0): info["max_clk"] = max(600, int(open(rp0).read().strip()))
                if os.path.exists(rpn): info["min_clk"] = max(100, int(open(rpn).read().strip()))
            except Exception:
                pass
            return info

        return info

    def _build_gpu_tuning_panel(self) -> Gtk.Box:
        en = get_lang() == "en"
        caps = self._detect_gpu_caps()
        self._gpu_caps = caps
        box, card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._lbl_gpu_tune_stat = Gtk.Label(label="", halign=Gtk.Align.END, hexpand=True)
        self._lbl_gpu_tune_stat.add_css_class("dim-label"); self._lbl_gpu_tune_stat.add_css_class("numeric")
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.append(self._make_collapsible_header("gpu_tuning", "GPU Tuning" if en else "Настройка видеокарты", card, [self._lbl_gpu_tune_stat]))
        header.append(self._lbl_gpu_tune_stat); box.append(header)
        card.add_css_class("card")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"): getattr(inner, f"set_margin_{m}")(10 if m in ("top", "bottom") else 12)

        row_mode = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_gname = Gtk.Label(label=caps["name"], xalign=0.0, hexpand=True); lbl_gname.add_css_class("heading")
        inner.append(lbl_gname)
        max_c = caps["max_clk"]
        eco_c, bal_c = max(caps["min_clk"] + 100, int(round((max_c * 0.57) / 50.0) * 50)), max(caps["min_clk"] + 200, int(round((max_c * 0.78) / 50.0) * 50))
        self._gpu_preset_clocks = [0, eco_c, bal_c, 0]
        self._dd_gpu_mode = Gtk.DropDown.new_from_strings([
            "Auto (Default)" if en else "Авто (Штатно)", f"Silent / Eco ({eco_c} MHz)" if en else f"Тихий / Эко ({eco_c} MHz)",
            f"Balanced ({bal_c} MHz)" if en else f"Баланс ({bal_c} MHz)", "Max Performance" if en else "Макс. мощность"
        ])
        self._dd_gpu_mode.connect("notify::selected", self._on_gpu_preset_changed)
        row_mode.append(self._dd_gpu_mode)
        self._dd_gpu_pm = Gtk.DropDown.new_from_strings(["PowerMizer: Auto", "PowerMizer: Adaptive", "PowerMizer: Max Perf"])
        row_mode.append(self._dd_gpu_pm); inner.append(row_mode)

        row_clocks = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row_clocks.append(Gtk.Label(label="Core Max (MHz):" if en else "Ядро макс:"))
        self._sp_gpu_clk = Gtk.SpinButton.new_with_range(0, max_c, 50); self._sp_gpu_clk.set_value(0); row_clocks.append(self._sp_gpu_clk)
        inner.append(row_clocks)
        row_clocks = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row_clocks.append(Gtk.Label(label="Mem Max (MHz):" if en else "Память макс:"))
        self._sp_gpu_mclk = Gtk.SpinButton.new_with_range(0, caps.get("max_mclk", 7000), 100); self._sp_gpu_mclk.set_value(0)
        if caps["vendor"] == "intel" or (caps["vendor"] == "amd" and not caps.get("amd_mclk")): self._sp_gpu_mclk.set_sensitive(False)
        row_clocks.append(self._sp_gpu_mclk)
        if caps["pwr_lim"] is not None:
            tdp_lbl = f"TDP ({caps['pwr_min']}–{caps['pwr_max']} W):"
            tdp_tip = f"Supported hardware TDP range: {caps['pwr_min']}W .. {caps['pwr_max']}W" if en else f"Поддерживаемый аппаратный диапазон TDP: {caps['pwr_min']}–{caps['pwr_max']} Вт"
        else:
            tdp_lbl = "TDP (Locked):" if en else "TDP (Закрыт):"
            tdp_tip = "Power limit is locked by laptop VBIOS/EC" if en else "Лимит TDP заблокирован в VBIOS/EC ноутбука"
        lbl_tdp = Gtk.Label(label=tdp_lbl)
        lbl_tdp.set_tooltip_text(tdp_tip)
        inner.append(row_clocks)
        row_clocks = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row_clocks.append(lbl_tdp)
        self._sp_gpu_pwr = Gtk.SpinButton.new_with_range(caps["pwr_min"], caps["pwr_max"], 5)
        self._sp_gpu_pwr.set_tooltip_text(tdp_tip)
        if caps["pwr_lim"] is not None:
            self._sp_gpu_pwr.set_value(caps["pwr_lim"])
        else:
            self._sp_gpu_pwr.set_value(min(caps["pwr_max"], 45))
            self._sp_gpu_pwr.set_sensitive(False)
        row_clocks.append(self._sp_gpu_pwr); inner.append(row_clocks)

        row_oc1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row_oc1.append(Gtk.Label(label="Core Offset:" if en else "Сдвиг ядра:"))
        self._sp_gpu_coff = Gtk.SpinButton.new_with_range(-500, 300, 15); self._sp_gpu_coff.set_value(0); row_oc1.append(self._sp_gpu_coff)
        inner.append(row_oc1)

        row_oc2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row_oc2.append(Gtk.Label(label="Undervolt (mV):" if caps["vendor"] == "amd" else ("Mem Offset:" if en else "Сдвиг памяти:")))
        self._sp_gpu_moff = Gtk.SpinButton.new_with_range(-150, 50, 5) if caps["vendor"] == "amd" else Gtk.SpinButton.new_with_range(-1000, 1500, 50)
        self._sp_gpu_moff.set_value(0); row_oc2.append(self._sp_gpu_moff)
        inner.append(row_oc2)

        row_oc3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if caps["vendor"] == "nvidia" and not caps.get("coolbits", False):
            self._sp_gpu_coff.set_sensitive(False); self._sp_gpu_moff.set_sensitive(False)
            btn_cb = Gtk.Button(label="Enable OC" if en else "Вкл. разгон")
            btn_cb.connect("clicked", self._on_enable_nvidia_coolbits); row_oc3.append(btn_cb)
        if caps.get("prime_avail", False):
            self._dd_gpu_prime = Gtk.DropDown.new_from_strings(["PRIME: on-demand", "PRIME: nvidia", "PRIME: intel"])
            if caps.get("prime_mode") == "nvidia": self._dd_gpu_prime.set_selected(1)
            elif caps.get("prime_mode") == "intel": self._dd_gpu_prime.set_selected(2)
            self._dd_gpu_prime.connect("notify::selected", self._on_prime_mode_changed); row_oc3.append(self._dd_gpu_prime)
        btn_gpu_apply = Gtk.Button(label="Apply" if en else "Применить")
        btn_gpu_apply.add_css_class("suggested-action"); btn_gpu_apply.set_halign(Gtk.Align.END); btn_gpu_apply.set_hexpand(True)
        btn_gpu_apply.connect("clicked", lambda _b: self._apply_gpu_tuning()); row_oc3.append(btn_gpu_apply); inner.append(row_oc3)

        card.append(inner); box.append(card); card.set_visible(not bool(self._load_ui_prefs().get("collapsed", {}).get("gpu_tuning", False)))
        self._refresh_gpu_tuning_stat(); GLib.timeout_add(1500, self._refresh_gpu_tuning_stat)
        return box

    def _on_gpu_preset_changed(self, dd: Gtk.DropDown, _ps) -> None:
        idx = dd.get_selected()
        if 0 <= idx < len(self._gpu_preset_clocks):
            self._sp_gpu_clk.set_value(self._gpu_preset_clocks[idx])
            self._apply_gpu_tuning()

    def _on_enable_nvidia_coolbits(self, _btn) -> None:
        en = get_lang() == "en"
        cfg = 'Section "OutputClass"\n    Identifier "nvidia-coolbits"\n    MatchDriver "nvidia-drm"\n    Driver "nvidia"\n    Option "Coolbits" "28"\nEndSection\n'
        subprocess.call(["sudo", "-n", "mkdir", "-p", "/etc/X11/xorg.conf.d"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.call(["sudo", "-n", "bash", "-c", f"printf '%b' '{cfg}' > /etc/X11/xorg.conf.d/20-nvidia-coolbits.conf"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._toasts.add_toast(Adw.Toast(title=("Coolbits=28 written! Restart X11/Reboot to unlock offsets." if en else "Coolbits=28 прописан! Перезапустите сессию для разблокировки разгона."), timeout=4))

    def _on_prime_mode_changed(self, dd: Gtk.DropDown, _ps) -> None:
        en = get_lang() == "en"
        mode = ("on-demand", "nvidia", "intel")[dd.get_selected()]
        subprocess.Popen(["sudo", "-n", "prime-select", mode], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._toasts.add_toast(Adw.Toast(title=(f"PRIME switched to {mode} (re-login to apply)" if en else f"PRIME переключён на {mode} (перезайдите в сессию)"), timeout=3))

    def _apply_gpu_tuning(self) -> None:
        en = get_lang() == "en"
        caps = getattr(self, "_gpu_caps", {})
        vendor = caps.get("vendor", "none")
        mode_idx = self._dd_gpu_mode.get_selected()
        pm_idx = self._dd_gpu_pm.get_selected()
        clk_val = int(self._sp_gpu_clk.get_value())
        mclk_val = int(self._sp_gpu_mclk.get_value())
        pwr_val = int(self._sp_gpu_pwr.get_value())
        coff_val = int(self._sp_gpu_coff.get_value())
        moff_val = int(self._sp_gpu_moff.get_value())

        def _worker():
            if vendor == "nvidia":
                if mode_idx == 3 or pm_idx == 2:
                    subprocess.call(["sudo", "-n", "nvidia-smi", "-pm", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                elif mode_idx == 0 and pm_idx == 0:
                    subprocess.call(["sudo", "-n", "nvidia-smi", "-pm", "0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if clk_val > 0:
                    subprocess.call(["sudo", "-n", "nvidia-smi", "-lgc", f"210,{clk_val}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.call(["sudo", "-n", "nvidia-smi", "-rgc"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if mclk_val > 0:
                    subprocess.call(["sudo", "-n", "nvidia-smi", "-lmc", f"405,{mclk_val}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.call(["sudo", "-n", "nvidia-smi", "-rmc"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if caps.get("pwr_lim") is not None:
                    subprocess.call(["sudo", "-n", "nvidia-smi", "-pl", str(pwr_val)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                pm_map = {0: 2, 1: 0, 2: 1}
                subprocess.call(["nvidia-settings", "-a", f"[gpu:0]/GpuPowerMizerMode={pm_map[pm_idx]}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if caps.get("coolbits"):
                    for lvl in (2, 3, 4):
                        subprocess.call(["nvidia-settings", "-a", f"[gpu:0]/GPUGraphicsClockOffset[{lvl}]={coff_val}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        subprocess.call(["nvidia-settings", "-a", f"[gpu:0]/GPUMemoryTransferRateOffset[{lvl}]={moff_val}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            elif vendor == "amd":
                dpm = caps.get("amd_dpm", "")
                sclk_f, mclk_f, od_f = caps.get("amd_sclk", ""), caps.get("amd_mclk", ""), caps.get("amd_od", "")
                need_manual = (clk_val > 0) or (mclk_val > 0) or (moff_val != 0 and bool(od_f))
                if need_manual and dpm and os.path.exists(dpm):
                    subprocess.call(["sudo", "-n", "bash", "-c", f"echo manual > {dpm}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if clk_val > 0 and sclk_f and os.path.exists(sclk_f):
                        st = [m.group(1) for ln in open(sclk_f).read().splitlines() if (m := re.match(r"^(\d+):\s*(\d+)\s*Mhz", ln.strip(), re.I)) and int(m.group(2)) <= clk_val] or ["0"]
                        subprocess.call(["sudo", "-n", "bash", "-c", f"echo '{' '.join(st)}' > {sclk_f}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if mclk_val > 0 and mclk_f and os.path.exists(mclk_f):
                        mst = [m.group(1) for ln in open(mclk_f).read().splitlines() if (m := re.match(r"^(\d+):\s*(\d+)\s*Mhz", ln.strip(), re.I)) and int(m.group(2)) <= mclk_val] or ["0"]
                        subprocess.call(["sudo", "-n", "bash", "-c", f"echo '{' '.join(mst)}' > {mclk_f}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if moff_val != 0 and od_f and os.path.exists(od_f):
                        subprocess.call(["sudo", "-n", "bash", "-c", f"echo 'vo {moff_val}' > {od_f} && echo 'c' > {od_f}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                elif dpm and os.path.exists(dpm):
                    lvl = ("low" if (mode_idx == 1 or pm_idx == 1) else ("high" if (mode_idx == 3 or pm_idx == 2) else "auto"))
                    subprocess.call(["sudo", "-n", "bash", "-c", f"echo {lvl} > {dpm}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                cap_f = caps.get("amd_cap", "")
                if cap_f and os.path.exists(cap_f):
                    subprocess.call(["sudo", "-n", "bash", "-c", f"echo {pwr_val * 1_000_000} > {cap_f}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            elif vendor == "intel":
                cdir = caps.get("intel_dir", "")
                if cdir and os.path.isdir(cdir):
                    max_f, min_f, boost_f = os.path.join(cdir, "gt_max_freq_mhz"), os.path.join(cdir, "gt_min_freq_mhz"), os.path.join(cdir, "gt_boost_freq_mhz")
                    t_max = clk_val if clk_val > 0 else caps.get("max_clk", 1300)
                    t_min = t_max if (mode_idx == 3 or pm_idx == 2) else caps.get("min_clk", 300)
                    subprocess.call(["sudo", "-n", "bash", "-c", f"echo {t_max} > {max_f}; [ -f {boost_f} ] && echo {t_max} > {boost_f}; [ -f {min_f} ] && echo {t_min} > {min_f}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def _done():
                self._toasts.add_toast(Adw.Toast(title=("Full GPU Tuning applied ✔" if en else "Все настройки GPU применены ✔"), timeout=2))
                self._refresh_gpu_tuning_stat()
                return False
            GLib.idle_add(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _refresh_gpu_tuning_stat(self) -> bool:
        try:
            if not hasattr(self, "_lbl_gpu_tune_stat"):
                return False
            caps = getattr(self, "_gpu_caps", {})
            vendor = caps.get("vendor", "none")
            if vendor == "nvidia":
                out = subprocess.check_output(
                    ["nvidia-smi", "--query-gpu=power.draw,clocks.gr,utilization.gpu", "--format=csv,noheader,nounits"],
                    stderr=subprocess.DEVNULL, timeout=0.6
                ).decode("utf-8", "ignore").strip()
                if out:
                    p_str, c_str, u_str = [x.strip() for x in out.splitlines()[0].split(",")]
                    self._lbl_gpu_tune_stat.set_text(f"{float(p_str):.1f} W · {c_str} MHz · {u_str}%")
            elif vendor == "amd":
                hm = caps.get("amd_hwmon", "")
                dev_d = caps.get("amd_dev", "")
                p_uw = int(open(os.path.join(hm, "power1_average")).read().strip()) if hm and os.path.exists(os.path.join(hm, "power1_average")) else 0
                f_hz = int(open(os.path.join(hm, "freq1_input")).read().strip()) if hm and os.path.exists(os.path.join(hm, "freq1_input")) else 0
                busy_p = os.path.join(dev_d, "gpu_busy_percent")
                busy = open(busy_p).read().strip() if dev_d and os.path.exists(busy_p) else "0"
                self._lbl_gpu_tune_stat.set_text(f"{p_uw / 1_000_000.0:.1f} W · {f_hz // 1_000_000} MHz · {busy}%")
            elif vendor == "intel":
                cdir = caps.get("intel_dir", "")
                act_f = os.path.join(cdir, "gt_act_freq_mhz")
                if os.path.exists(act_f):
                    mhz = open(act_f).read().strip()
                    self._lbl_gpu_tune_stat.set_text(f"{mhz} MHz")
        except Exception:
            pass
        return True

    def _build_ts_box(self) -> Gtk.ListBox:
        self._ts_max_temp = 0
        self._ts_max_pwr = 0.0
        self._ts_max_mhz = 0
        self._ts_prev_e = None
        self._ts_prev_t = None
        self._ts_e_unit = None

        self._ts_rapl_path = self._find_rapl_energy_path()
        self._ts_rapl_prev_uj = None
        self._ts_rapl_prev_t = None
        if not os.path.exists("/dev/cpu/0/msr"):
            subprocess.call(["sudo", "-n", "modprobe", "msr"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        e_now = self._read_msr_reg("0x611")
        if e_now is not None:
            u_raw = self._read_msr_reg("0x606")
            u = ((u_raw >> 8) & 0x1F) if u_raw is not None else 14
            self._ts_e_unit = 1.0 / (1 << u)
            self._ts_prev_e = e_now & 0xFFFFFFFF
            self._ts_prev_t = time.monotonic()
        elif self._ts_rapl_path:
            try:
                raw_uj = open(self._ts_rapl_path).read().strip()
                self._ts_rapl_prev_uj = int(raw_uj)
                self._ts_rapl_prev_t = time.monotonic()
            except Exception:
                pass

        self._ts_temp_path = "/sys/class/thermal/thermal_zone0/temp"
        for z in glob.glob("/sys/class/thermal/thermal_zone*"):
            try:
                if open(f"{z}/type").read().strip() == "x86_pkg_temp":
                    self._ts_temp_path = f"{z}/temp"
                    break
            except Exception:
                pass

        box = Gtk.ListBox()
        box.add_css_class("boxed-list")
        box.set_selection_mode(Gtk.SelectionMode.NONE)

        def make_row(title: str, subtitle: str):
            row = Adw.ActionRow(title=title, subtitle=subtitle)
            val_lbl = Gtk.Label(label="...", xalign=1.0)
            val_lbl.add_css_class("numeric")
            row.add_suffix(val_lbl)
            box.append(row)
            return val_lbl

        self._lbl_ts_pwr = make_row(tr("PKG Power (Сейчас / Пик)"), tr("Энергопотребление пакета CPU (MSR 0x611)"))
        self._lbl_ts_temp = make_row(tr("Core Temp (Сейчас / Пик)"), tr("Температура кристалла x86_pkg_temp"))
        self._lbl_ts_clk = make_row(tr("Core Clock (Сейчас / Пик)"), tr("Максимальная активная частота ядер"))

        tpl_row = Adw.ActionRow(title=tr("TPL / Лимиты мощности"), subtitle=tr("Активные PL1 / PL2 из throttled.conf"))
        self._lbl_ts_tpl = Gtk.Label(label="...", xalign=1.0)
        self._lbl_ts_tpl.add_css_class("numeric")
        btn_rst = Gtk.Button(label="↺ Reset Max")
        btn_rst.set_valign(Gtk.Align.CENTER)
        btn_rst.connect("clicked", self._on_ts_reset)
        tpl_row.add_suffix(self._lbl_ts_tpl)
        tpl_row.add_suffix(btn_rst)
        box.append(tpl_row)

        trip_row = Adw.ActionRow(
            title=tr("Порог троттлинга (PROCHOT)"),
            subtitle=tr("Температура, при которой CPU начинает сбрасывать частоты (Trip_Temp_C)")
        )
        cur_trip = 90
        try:
            txt = open("/etc/throttled.conf").read()
            m_tr = re.search(r"^\s*Trip_Temp_C:\s*([0-9]+)", txt, re.M)
            if m_tr:
                cur_trip = int(m_tr.group(1))
        except Exception:
            pass

        adj = Gtk.Adjustment(value=cur_trip, lower=75, upper=98, step_increment=1, page_increment=5)
        self._spin_trip = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=0)
        self._spin_trip.set_valign(Gtk.Align.CENTER)
        self._spin_trip.connect("value-changed", self._on_trip_temp_changed)
        trip_row.add_suffix(self._spin_trip)
        box.append(trip_row)

        self._ts_box = box
        self._refresh_ts_telemetry()
        GLib.timeout_add(1000, self._refresh_ts_telemetry)
        return box

    def _on_ts_pause_toggle(self, _btn) -> None:
        self._ts_paused = not self._ts_paused
        if self._ts_paused:
            self._btn_ts_pause.set_label(tr("▶ Старт"))
            self._btn_ts_pause.add_css_class("suggested-action")
            if hasattr(self, "_ts_box"):
                for idx in (0, 1, 2):
                    r = self._ts_box.get_row_at_index(idx)
                    if r:
                        r.set_opacity(0.5)
            self._toasts.add_toast(Adw.Toast(title=tr("Мониторинг CPU на паузе"), timeout=2))
        else:
            self._btn_ts_pause.set_label(tr("⏸ Пауза"))
            self._btn_ts_pause.remove_css_class("suggested-action")
            if hasattr(self, "_ts_box"):
                for idx in (0, 1, 2):
                    r = self._ts_box.get_row_at_index(idx)
                    if r:
                        r.set_opacity(1.0)
            e_now = self._read_msr_reg("0x611")
            if e_now is not None:
                self._ts_prev_e = e_now & 0xFFFFFFFF
                self._ts_prev_t = time.monotonic()
            else:
                self._ts_prev_e = None
            self._refresh_ts_telemetry()
            self._toasts.add_toast(Adw.Toast(title=tr("Мониторинг CPU возобновлён"), timeout=2))

    def _on_trip_temp_changed(self, spin: Gtk.SpinButton) -> None:
        val = int(spin.get_value())
        subprocess.Popen(["sudo", "/usr/local/bin/set-trip-temp", str(val)])
        self._toasts.add_toast(Adw.Toast(title=f"Throttle limit set to {val}°C" if get_lang() == "en" else f"Порог троттлинга установлен на {val}°C", timeout=2))

    def _on_ts_reset(self, _btn) -> None:
        self._ts_max_temp = 0
        self._ts_max_pwr = 0.0
        self._ts_max_mhz = 0
        self._toasts.add_toast(Adw.Toast(title=tr("Пиковые значения CPU сброшены"), timeout=2))
        self._refresh_ts_telemetry()

    def _refresh_ts_telemetry(self) -> bool:
        if getattr(self, "_ts_paused", False):
            return True
        try:
            temp = int(open(self._ts_temp_path).read().strip()) // 1000
            if temp > self._ts_max_temp:
                self._ts_max_temp = temp
            max_color = "#ff6b6b" if self._ts_max_temp >= 88 else "#ffd43b"
            self._lbl_ts_temp.set_markup(
                f"<b>{temp}°C</b>  <span foreground='#888888'>|</span>  Max: <span foreground='{max_color}'><b>{self._ts_max_temp}°C</b></span>"
            )
        except Exception:
            self._lbl_ts_temp.set_markup("<span foreground='#ffa94d'>Try disable Secure Boot</span>")

        try:
            freqs = [int(open(p).read().strip()) for p in glob.glob("/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq")]
            mhz = max(freqs) // 1000 if freqs else 0
            if mhz > self._ts_max_mhz:
                self._ts_max_mhz = mhz
            self._lbl_ts_clk.set_markup(
                f"<b>{mhz} MHz</b>  <span foreground='#888888'>|</span>  Max: <span foreground='#69db7c'><b>{self._ts_max_mhz} MHz</b></span>"
            )
        except Exception:
            self._lbl_ts_clk.set_markup("<span foreground='#ffa94d'>Try disable Secure Boot</span>")

        if self._ts_e_unit is not None and self._ts_prev_e is not None:
            e_raw = self._read_msr_reg("0x611")
            if e_raw is not None:
                e2 = e_raw & 0xFFFFFFFF
                t2 = time.monotonic()
                de = e2 - self._ts_prev_e if e2 >= self._ts_prev_e else (e2 + 4294967296 - self._ts_prev_e)
                dt = t2 - self._ts_prev_t
                if dt > 0:
                    pwr = (de * self._ts_e_unit) / dt
                    if pwr > self._ts_max_pwr:
                        self._ts_max_pwr = pwr
                    self._lbl_ts_pwr.set_markup(
                        f"<b>{pwr:.1f} W</b>  <span foreground='#888888'>|</span>  Max: <span foreground='#ffa94d'><b>{self._ts_max_pwr:.1f} W</b></span>"
                    )
                self._ts_prev_e, self._ts_prev_t = e2, t2
        elif getattr(self, "_ts_rapl_prev_uj", None) is not None and os.path.exists(getattr(self, "_ts_rapl_path", "")):
            try:
                uj2 = int(subprocess.check_output(["sudo", "-n", "cat", self._ts_rapl_path], stderr=subprocess.DEVNULL, timeout=0.3).decode().strip())
                t2 = time.monotonic()
                duj = uj2 - self._ts_rapl_prev_uj
                dt = t2 - self._ts_rapl_prev_t
                if dt > 0 and duj >= 0:
                    pwr = (duj / 1_000_000.0) / dt
                    if pwr > self._ts_max_pwr:
                        self._ts_max_pwr = pwr
                    self._lbl_ts_pwr.set_markup(
                        f"<b>{pwr:.1f} W</b>  <span foreground='#888888'>|</span>  Max: <span foreground='#ffa94d'><b>{self._ts_max_pwr:.1f} W</b></span>"
                    )
                self._ts_rapl_prev_uj, self._ts_rapl_prev_t = uj2, t2
            except Exception:
                self._lbl_ts_pwr.set_markup("<span foreground='#ffa94d'>Try disable Secure Boot</span>")
        else:
            self._lbl_ts_pwr.set_markup("<span foreground='#ffa94d'>Try disable Secure Boot</span>")

        try:
            txt = open("/etc/throttled.conf").read()
            m_ac = re.search(r"\[AC\](.*?)(?:\[|$)", txt, re.S)
            ac = m_ac.group(1) if m_ac else txt
            pl1 = re.search(r"^\s*PL1_TDP_W:\s*([0-9.]+)", ac, re.M | re.I).group(1)
            pl2 = re.search(r"^\s*PL2_TDP_W:\s*([0-9.]+)", ac, re.M | re.I).group(1)
            self._lbl_ts_tpl.set_markup(f"<b>PL1: {pl1}W</b> / <b>PL2: {pl2}W</b>  ")
        except Exception:
            self._lbl_ts_tpl.set_text("?")

        return True

    def _load_ui_prefs(self) -> dict:
        p = os.path.expanduser("~/.config/reimsbuntu/ui.json")
        try:
            return json.loads(open(p).read())
        except Exception:
            return {"dark": True, "opacity": 0.90}

    def _save_ui_prefs(self, dark: bool, opacity: float) -> None:
        p = os.path.expanduser("~/.config/reimsbuntu/ui.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(json.dumps({"dark": dark, "opacity": round(opacity, 2)}))

    def _apply_saved_ui_prefs(self) -> None:
        prefs = self._load_ui_prefs()
        dark = bool(prefs.get("dark", True))
        opacity = float(prefs.get("opacity", 0.90))
        sm = Adw.StyleManager.get_default()
        sm.set_color_scheme(Adw.ColorScheme.FORCE_DARK if dark else Adw.ColorScheme.FORCE_LIGHT)
        self.set_opacity(1.0)
        import builtins
        builtins._reimsbuntu_glass_alpha = float(opacity)
        if hasattr(builtins, "_apply_apple_theme"): builtins._apply_apple_theme(alpha=opacity)

    def _build_ota_btn(self) -> Gtk.Button:
        _ota_css = Gtk.CssProvider()
        _ota_css.load_from_data(b"button.ota-alert { background: #f59e0b; background-image: none; color: #0f172a; font-weight: 800; border-radius: 8px; box-shadow: 0 0 8px rgba(245, 158, 11, 0.65); } button.ota-alert:hover { background: #fbbf24; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), _ota_css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 200)
        self._btn_ota = Gtk.Button(label=("↻ Обновить" if get_lang() == "ru" else "↻ Update"), tooltip_text=tr("Проверить обновления системы (OTA GitHub)"))
        self._btn_ota.add_css_class("flat")
        self._btn_ota.get_style_context().add_provider(_ota_css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 200)
        def _on_ota_click(_b):
            self._btn_ota.remove_css_class("ota-alert")
            self._btn_ota.remove_css_class("suggested-action")
            self._btn_ota.add_css_class("flat")
            self._btn_ota.set_tooltip_text(tr("Проверить обновления системы (OTA GitHub)"))
            subprocess.Popen(["/usr/local/bin/reimsbuntu-update-ui"])
        self._btn_ota.connect("clicked", _on_ota_click)
        GLib.timeout_add_seconds(3, self._bg_check_ota_once)
        GLib.timeout_add_seconds(4, self._bg_auto_sync_time_once)
        GLib.timeout_add_seconds(5400, self._bg_check_ota_periodic)
        return self._btn_ota


    def _bg_check_devmgr_once(self) -> bool:
        self._bg_check_devmgr_periodic()
        return False

    def _bg_check_devmgr_periodic(self) -> bool:
        def _worker():
            warn_cnt = 0
            try:
                for dev in glob.glob("/sys/bus/pci/devices/*"):
                    try:
                        cls = open(f"{dev}/class").read().strip()
                        ven = open(f"{dev}/vendor").read().strip()[2:]
                        drv_p = f"{dev}/driver"
                        drv = os.path.basename(os.readlink(drv_p)) if os.path.islink(drv_p) else ""
                        if (not drv and not cls.startswith(("0x05", "0x06", "0x08", "0x0c05", "0x0c80"))) or (ven == "10de" and cls.startswith("0x03") and drv == "nouveau"):
                            warn_cnt += 1
                    except Exception:
                        pass
                for udev in glob.glob("/sys/bus/usb/devices/[0-9]-[0-9]*"):
                    if ":" in os.path.basename(udev):
                        continue
                    try:
                        prod = open(f"{udev}/product").read().strip() if os.path.exists(f"{udev}/product") else ""
                        if "root hub" in prod.lower():
                            continue
                        ifaces = glob.glob(f"{udev}/{os.path.basename(udev)}:*")
                        drvs = [ix for ix in ifaces if os.path.islink(f"{ix}/driver")]
                        if not drvs:
                            warn_cnt += 1
                    except Exception:
                        pass
            except Exception:
                pass

            def _apply_ui():
                if hasattr(self, "_btn_devmgr"):
                    if warn_cnt > 0:
                        self._btn_devmgr.add_css_class("ota-alert")
                        self._btn_devmgr.set_tooltip_text(
                            f"Устройства без драйвера ({warn_cnt})! Нажмите для настройки"
                            if get_lang() == "ru"
                            else f"Devices need drivers ({warn_cnt})! Click to inspect"
                        )
                    else:
                        self._btn_devmgr.remove_css_class("ota-alert")
                        self._btn_devmgr.set_tooltip_text(
                            "Оборудование компьютера, PCI/USB и состояние драйверов"
                            if get_lang() == "ru"
                            else "Hardware controllers, PCI/USB & kernel drivers"
                        )
                return False
            GLib.idle_add(_apply_ui)
        threading.Thread(target=_worker, daemon=True).start()
        return True

    def _bg_auto_sync_time_once(self) -> bool:
        def _worker():
            try:
                if os.path.exists("/run/live/medium/live/filesystem.squashfs") or os.path.exists("/cdrom/live/filesystem.squashfs"):
                    return
                cur_tz = subprocess.check_output(["timedatectl", "show", "-p", "Timezone", "--value"], stderr=subprocess.DEVNULL, timeout=2).decode().strip()
                if cur_tz in ("Etc/UTC", "UTC", ""):
                    import urllib.request, json
                    det_tz = ""
                    for g_url in ("http://ip-api.com", "https://ipwho.is"):
                        try:
                            req = urllib.request.Request(g_url, headers={"User-Agent": "Reimsbuntu-Time"})
                            with urllib.request.urlopen(req, timeout=5) as r:
                                j = json.loads(r.read().decode())
                                det_tz = j.get("timezone", "") if isinstance(j.get("timezone"), str) else j.get("timezone", {}).get("id", "")
                            if det_tz and "/" in det_tz:
                                break
                        except Exception:
                            continue
                    if det_tz and "/" in det_tz:
                        subprocess.call(["sudo", "-n", "timedatectl", "set-timezone", det_tz], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.call(["sudo", "-n", "timedatectl", "set-ntp", "true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.call(["sudo", "-n", "systemctl", "enable", "--now", "systemd-timesyncd"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()
        return False

    def _bg_check_ota_once(self) -> bool:
        self._bg_check_ota_periodic(open_ui=True)
        return False

    def _bg_check_ota_periodic(self, open_ui: bool = False) -> bool:
        import threading, urllib.request, json
        def _worker():
            try:
                host = ".".join(["api", "github", "com"])
                url = f"https://{host}/repos/m1xpkv/Reimsbuntu/commits/main"
                req = urllib.request.Request(url, headers={"User-Agent": "Reimsbuntu-OTA-Check", "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                sha = data.get("sha", "")[:7]
                if not sha:
                    return
                sha_file = os.path.expanduser("~/.config/reimsbuntu/last_ota_sha")
                if not os.path.exists(sha_file):
                    os.makedirs(os.path.dirname(sha_file), exist_ok=True)
                    open(sha_file, "w").write(sha)
                cur_sha = open(sha_file).read().strip()
                if sha != cur_sha:
                    def _highlight():
                        if hasattr(self, "_btn_ota"):
                            self._btn_ota.remove_css_class("flat")
                            self._btn_ota.remove_css_class("suggested-action")
                            self._btn_ota.add_css_class("ota-alert")
                            self._btn_ota.set_tooltip_text(
                                f"Доступно обновление ({sha})! Нажмите для установки"
                                if get_lang() == "ru"
                                else f"Update available ({sha})! Click to install"
                            )
                        is_live = os.path.exists("/run/live/medium/live/filesystem.squashfs") or os.path.exists("/cdrom/live/filesystem.squashfs")
                        if open_ui and not is_live and os.path.exists("/usr/local/bin/reimsbuntu-update-ui"):
                            if subprocess.call(["pgrep", "-f", "reimsbuntu-update-ui"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
                                subprocess.Popen(["/usr/local/bin/reimsbuntu-update-ui"], start_new_session=True)
                                GLib.timeout_add(500, lambda: (subprocess.Popen(["bash", "-c", "wmctrl -a 'Reimsbuntu Update' 2>/dev/null || true"]), False)[-1])
                        return False
                    GLib.idle_add(_highlight)
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()
        return True


    def _build_hud_btn(self) -> Gtk.ToggleButton:
        is_run = subprocess.call(["pgrep", "-f", "/usr/local/bin/[c]pu-hud"], stdout=subprocess.DEVNULL) == 0
        self._btn_hud = Gtk.ToggleButton(label="HUD", active=is_run, tooltip_text=tr("Включить / выключить угловой оверлей"))
        if is_run:
            self._btn_hud.add_css_class("suggested-action")
        self._syncing_hud_btn = False
        self._btn_hud.connect("toggled", self._on_hud_btn_toggled)
        GLib.timeout_add(1500, self._sync_hud_btn)
        return self._btn_hud

    def _run_first_boot_driver_audit(self) -> None:
        cdir = os.path.expanduser("~/.config/reimsbuntu")
        os.makedirs(cdir, exist_ok=True)
        flag = f"{cdir}/first_boot_audit.done"
        if os.path.exists(flag):
            return

        def _worker():
            import glob, time, subprocess
            time.sleep(1.5)
            en = get_lang() == "en"
            L = lambda r, e: e if en else r
            issues, ok_items = [], []

            for dev_dir in sorted(glob.glob("/sys/bus/pci/devices/*")):
                try:
                    cls = open(f"{dev_dir}/class").read().strip().lower()
                    ven = open(f"{dev_dir}/vendor").read().strip().lower()
                    slot = os.path.basename(dev_dir).removeprefix("0000:")
                    drv_link = f"{dev_dir}/driver"
                    drv = os.path.basename(os.readlink(drv_link)) if os.path.islink(drv_link) else ""

                    if cls.startswith("0x03"):
                        if ven == "0x10de" and drv != "nvidia":
                            issues.append((L(f"GPU NVIDIA [{slot}]: активен '{drv or 'нет'}' вместо 'nvidia'", f"NVIDIA GPU [{slot}]: active='{drv or 'none'}' instead of 'nvidia'"), "sudo apt update && sudo ubuntu-drivers autoinstall && sudo reboot"))
                        elif drv:
                            ok_items.append(f"✔ GPU [{slot}]: driver={drv}")
                        else:
                            issues.append((L(f"GPU без драйвера [{slot}]", f"GPU without driver [{slot}]"), "sudo apt update && sudo apt install -y mesa-vulkan-drivers linux-firmware"))
                    elif cls.startswith("0x0280"):
                        if drv:
                            ok_items.append(f"✔ Wi-Fi [{slot}]: driver={drv}")
                        else:
                            cmd = "sudo apt update && sudo apt install -y bcmwl-kernel-source" if ven == "0x14e4" else "sudo apt update && sudo apt install -y linux-firmware"
                            issues.append((L(f"Wi-Fi контроллер без драйвера [{slot}]", f"Wi-Fi controller without driver [{slot}]"), cmd))
                    elif cls.startswith("0x0403"):
                        if drv:
                            ok_items.append(L(f"✔ Аудиоконтроллер [{slot}]: driver={drv}", f"✔ Audio controller [{slot}]: driver={drv}"))
                        else:
                            issues.append((L(f"Звуковой контроллер без драйвера [{slot}]", f"Audio controller without driver [{slot}]"), "sudo apt update && sudo apt install -y firmware-sof-signed alsa-ucm-conf"))
                except Exception:
                    pass

            bt_hcis = [os.path.basename(x) for x in glob.glob("/sys/class/bluetooth/hci*")]
            if bt_hcis:
                ok_items.append(L(f"✔ Bluetooth активен: {', '.join(bt_hcis)}", f"✔ Bluetooth active: {', '.join(bt_hcis)}"))
            elif any(os.path.exists(f"{u}/bDeviceClass") and open(f"{u}/bDeviceClass").read().strip().lower() == "e0" for u in glob.glob("/sys/bus/usb/devices/*")):
                issues.append((L("Bluetooth USB-адаптер не инициализирован", "Bluetooth USB adapter uninitialized"), "sudo apt update && sudo apt install -y bluez blueman linux-firmware && sudo systemctl enable --now bluetooth"))

            fans = glob.glob("/sys/class/hwmon/hwmon*/fan*_input")
            cpu_info = open("/proc/cpuinfo").read() if os.path.exists("/proc/cpuinfo") else ""
            if fans:
                ok_items.append(L(f"✔ Датчики вентиляторов: найдено ({len(fans)})", f"✔ Fan RPM sensors: detected ({len(fans)})"))
            elif "hypervisor" not in cpu_info.lower():
                issues.append((L("Датчики вентиляторов скрыты ACPI EC (нужен lm-sensors)", "Fan sensors hidden by ACPI EC (lm-sensors needed)"), "sudo apt update && sudo apt install -y lm-sensors && sudo sensors-detect --auto"))

            with open(flag, "w") as f:
                f.write("1")

            def _show_ui():
                if not issues:
                    st_f = "/tmp/reimsbuntu_prober_status.json"
                    if os.path.exists(st_f):
                        try:
                            st_d = json.load(open(st_f, encoding="utf-8"))
                            self._toasts.add_toast(Adw.Toast(title=st_d.get("message", "✔ Проверка драйверов завершена"), timeout=5))
                        except Exception:
                            pass
                    return False

                dlg = Adw.Window(title=tr("Полная диагностика оборудования"), transient_for=self, modal=True, default_width=640, default_height=420)
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
                hdr = Gtk.Label(label=tr("Обнаружены устройства, требующие ручной установки драйверов:"), xalign=0.0, wrap=True)
                hdr.add_css_class("title-3")
                box.append(hdr)

                lines = [f"⚠ {t}\n   {('Command:' if en else 'Команда:')} {c}\n" for t, c in issues]
                if ok_items:
                    lines.append(("— Working properly —\n" if en else "— Работает штатно —\n") + "\n".join(ok_items))

                tv = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
                tv.get_buffer().set_text("\n".join(lines))
                box.append(Gtk.ScrolledWindow(child=tv, vexpand=True))

                btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.END)
                b_copy = Gtk.Button(label=tr("Скопировать все команды"))
                def _copy(_):
                    Gdk.Display.get_default().get_clipboard().set(" && ".join(dict.fromkeys(c for _, c in issues)))
                    self._toasts.add_toast(Adw.Toast(title=tr("Команды скопированы в буфер обмена"), timeout=2))
                b_copy.connect("clicked", _copy)

                b_close = Gtk.Button(label=tr("Понятно"))
                b_close.add_css_class("suggested-action")
                b_close.connect("clicked", lambda _: dlg.close())
                btn_row.append(b_copy); btn_row.append(b_close)
                box.append(btn_row)
                dlg.set_content(box)
                dlg.present()
                return False

            GLib.idle_add(_show_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _launch_hud_with_hw_probe(self, btn: Gtk.ToggleButton) -> None:
        cdir = os.path.expanduser("~/.config/reimsbuntu")
        os.makedirs(cdir, exist_ok=True)
        prof_path = f"{cdir}/hud_hw_profile.json"

        def _start_hud_proc():
            btn.add_css_class("suggested-action")
            subprocess.Popen(
                ["/usr/local/bin/cpu-hud"],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._toasts.add_toast(Adw.Toast(title=tr("Угловой оверлей подключён и запущен"), timeout=2))

        if os.path.exists(prof_path):
            _start_hud_proc()
            return

        dlg = Adw.Window(title=tr("Автонастройка HUD под оборудование"), transient_for=self, modal=True, default_width=560, default_height=340)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16); box.set_margin_bottom(16); box.set_margin_start(16); box.set_margin_end(16)
        hdr = Gtk.Label(label=tr("Сканирование CPU, GPU и датчиков для Corner HUD..."), xalign=0.0)
        hdr.add_css_class("title-3")
        box.append(hdr)

        tv = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        buf = tv.get_buffer()
        scr = Gtk.ScrolledWindow(child=tv, vexpand=True)
        box.append(scr)
        dlg.set_content(box)
        dlg.present()

        def _append_log(msg: str):
            def _ui():
                end_it = buf.get_end_iter()
                buf.insert(end_it, msg + "\n")
                return False
            GLib.idle_add(_ui)

        def _worker():
            import json, glob, time, traceback
            try:
                _append_log("[HUD] Detecting CPU topology & frequency driver...")
                time.sleep(0.25)
                cpu_info = open("/proc/cpuinfo").read() if os.path.exists("/proc/cpuinfo") else ""
                is_vm = "hypervisor" in cpu_info.lower()
                is_intel = "GenuineIntel" in cpu_info
                is_amd = "AuthenticAMD" in cpu_info
                has_pstate = hw_backend.has_turbo_support()
                has_boost = os.path.exists("/sys/devices/system/cpu/cpufreq/boost")
                msr_readable = self._read_msr_reg("0x611") is not None
                rapl_readable = bool(self._find_rapl_energy_path())
                has_msr = bool(msr_readable or rapl_readable)
                cpu_vendor = "VM (Hypervisor)" if is_vm else ("Intel" if is_intel else ("AMD" if is_amd else "Generic x86"))
                _append_log(f"  -> CPU: {cpu_vendor} | pstate={has_pstate} | boost={has_boost} | msr_0x611={msr_readable} | rapl_sysfs={rapl_readable}")

                time.sleep(0.25)
                _append_log("[HUD] Probing GPU & thermal sensors...")
                has_nv = subprocess.call(["which", "nvidia-smi"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0 and subprocess.call(["nvidia-smi"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
                has_amdgpu = any("amdgpu" in open(f).read() for f in glob.glob("/sys/class/hwmon/hwmon*/name") if os.path.exists(f))
                has_fans = bool(glob.glob("/sys/class/hwmon/hwmon*/fan*_input"))
                gpu_mode = "NVIDIA" if has_nv else ("AMD Radeon" if has_amdgpu else ("Virtual VGA" if is_vm else "Integrated"))
                _append_log(f"  -> GPU: {gpu_mode} | Hardware Fans: {has_fans}")

                time.sleep(0.25)
                _append_log("[HUD] Generating adaptive HUD profile & attaching to Reimsbuntu...")
                cfg = self._load_hud_cfg()
                cfg["show_gpu"] = True
                cfg["show_tdp"] = bool(has_msr or has_nv or has_amdgpu)
                cfg["show_clk"] = True
                cfg["show_cpu"] = True
                cfg["show_ram"] = True
                self._save_hud_cfg(cfg)

                prof = {"cpu": cpu_vendor, "gpu": gpu_mode, "is_vm": is_vm, "has_pstate": has_pstate, "has_boost": has_boost, "has_msr": has_msr, "has_fans": has_fans}
                with open(prof_path, "w", encoding="utf-8") as f:
                    json.dump(prof, f, indent=2)
                _append_log("✔ Profile saved and attached to Reimsbuntu GUI!")
                time.sleep(0.45)

            except Exception as e:
                _append_log(f"[HUD] Fallback mode ({e})")
                time.sleep(0.3)

            def _finish():
                dlg.close()
                _start_hud_proc()
                return False
            GLib.idle_add(_finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_hud_btn_toggled(self, btn: Gtk.ToggleButton) -> None:
        if getattr(self, "_syncing_hud_btn", False):
            return
        active = btn.get_active()
        try:
            pids = subprocess.check_output(["pgrep", "-f", "/usr/local/bin/[c]pu-hud"], stderr=subprocess.DEVNULL).decode().split()
            for p in pids:
                os.kill(int(p), 15)
        except Exception:
            pass

        if active:
            self._launch_hud_with_hw_probe(btn)
        else:
            btn.remove_css_class("suggested-action")
            self._toasts.add_toast(Adw.Toast(title=tr("Угловой оверлей выключен"), timeout=2))

    def _sync_hud_btn(self) -> bool:
        is_run = subprocess.call(["pgrep", "-f", "/usr/local/bin/[c]pu-hud"], stdout=subprocess.DEVNULL) == 0
        if self._btn_hud.get_active() != is_run:
            self._syncing_hud_btn = True
            self._btn_hud.set_active(is_run)
            if is_run:
                self._btn_hud.add_css_class("suggested-action")
            else:
                self._btn_hud.remove_css_class("suggested-action")
            self._syncing_hud_btn = False
        return True

    def _is_turbo_enabled(self) -> bool:
        return hw_backend.get_turbo_boost()

    def _build_turbo_btn(self) -> Gtk.ToggleButton:
        has_tb = hw_backend.has_turbo_support()
        is_on = self._is_turbo_enabled()
        self._btn_turbo = Gtk.ToggleButton(label="TURBOBOOST", active=is_on, tooltip_text=tr("Включить / выключить Turbo Boost / Core Performance Boost"))
        self._btn_turbo.set_visible(has_tb)
        if is_on:
            self._btn_turbo.add_css_class("suggested-action")
        self._syncing_turbo_btn = False
        self._btn_turbo.connect("toggled", self._on_turbo_btn_toggled)
        GLib.timeout_add(1500, self._sync_turbo_btn)
        return self._btn_turbo

    def _on_turbo_btn_toggled(self, btn: Gtk.ToggleButton) -> None:
        if getattr(self, "_syncing_turbo_btn", False):
            return
        active = btn.get_active()
        hw_backend.set_turbo_boost(active)
        if active:
            btn.add_css_class("suggested-action")
            if os.path.exists("/usr/local/bin/turbo-on"):
                subprocess.Popen(["sudo", "-n", "/usr/local/bin/turbo-on"])
            self._toasts.add_toast(Adw.Toast(title=tr("CPU Turbo Boost включён"), timeout=2))
        else:
            btn.remove_css_class("suggested-action")
            if os.path.exists("/usr/local/bin/turbo-off"):
                subprocess.Popen(["sudo", "-n", "/usr/local/bin/turbo-off"])
            self._toasts.add_toast(Adw.Toast(title=tr("CPU Turbo Boost выключен (тихий режим)"), timeout=2))

    def _sync_turbo_btn(self) -> bool:
        self._btn_turbo.set_sensitive(True)
        is_on = self._is_turbo_enabled()
        if self._btn_turbo.get_active() != is_on:
            self._syncing_turbo_btn = True
            self._btn_turbo.set_active(is_on)
            if is_on:
                self._btn_turbo.add_css_class("suggested-action")
            else:
                self._btn_turbo.remove_css_class("suggested-action")
            self._syncing_turbo_btn = False
        return True

    def _build_left_panel(self) -> Gtk.Box:
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        left.set_size_request(220, -1)
        left.set_margin_top(20)
        left.set_margin_bottom(20)
        left.set_margin_start(20)
        left.set_margin_end(12)

        left.set_margin_top(4)
        left.set_margin_bottom(8)
        left.set_margin_start(0)
        left.set_margin_end(0)

        def _make_tool_btn(icon_name: str, text_lbl: str, tip: str, hexp: bool = False) -> Gtk.Button:
            b = Gtk.Button(tooltip_text=tip, hexpand=hexp)
            bx = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
            bx.set_halign(Gtk.Align.START)
            bx.set_margin_start(6)
            ic = Gtk.Image.new_from_icon_name(icon_name)
            ic.set_pixel_size(16)
            ic.set_opacity(0.88)
            lb = Gtk.Label(label=text_lbl, xalign=0.0)
            bx.append(ic)
            bx.append(lb)
            b.set_child(bx)
            return b

        if os.path.exists("/run/live/medium/live/filesystem.squashfs") or os.path.exists("/cdrom/live/filesystem.squashfs"):
            btn_inst = _make_tool_btn("drive-harddisk-symbolic", tr("Install OS"), tr("Установить Reimsbuntu на диск"))
            btn_inst.add_css_class("suggested-action")
            btn_inst.connect("clicked", lambda _b: subprocess.Popen(["sudo", "/usr/local/bin/reimsbuntu-installer"]))
            left.append(btn_inst)

        GLib.timeout_add_seconds(3, self._bg_check_devmgr_once)
        GLib.timeout_add_seconds(5400, self._bg_check_devmgr_periodic)

        df_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._btn_df_left = _make_tool_btn(
            "network-transmit-receive-symbolic",
            "Deskflow",
            tr("Запустить / открыть Deskflow (общая мышь и клавиатура)"),
            hexp=True
        )
        if subprocess.call(["pgrep", "-f", "[d]eskflow"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
            self._btn_df_left.add_css_class("suggested-action")
        self._btn_df_left.connect("clicked", lambda _b: subprocess.Popen(["/usr/local/bin/reimsbuntu-deskflow-mgr"]))
        df_row.append(self._btn_df_left)

        self._btn_share_sq = Gtk.Button(
            tooltip_text="Open ~/MacOS-Share folder" if get_lang() == "en" else "Открыть папку ~/MacOS-Share"
        )
        ic_sh = Gtk.Image.new_from_icon_name("folder-open-symbolic")
        ic_sh.set_pixel_size(16)
        self._btn_share_sq.set_child(ic_sh)
        self._btn_share_sq.set_size_request(38, 36)
        self._btn_share_sq.connect("clicked", self._on_open_share_dir)
        df_row.append(self._btn_share_sq)

        btn_share_help = Gtk.Button(
            tooltip_text="How to share files with macOS" if get_lang() == "en" else "Инструкция: как обмениваться файлами с macOS"
        )
        ic_hp = Gtk.Image.new_from_icon_name("dialog-question-symbolic")
        ic_hp.set_pixel_size(15)
        btn_share_help.set_child(ic_hp)
        btn_share_help.set_size_request(34, 36)
        btn_share_help.connect("clicked", self._on_share_help_clicked)
        df_row.append(btn_share_help)
        left.append(df_row)

        share_sw_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        share_sw_row.set_margin_start(4)
        share_sw_row.set_margin_end(4)
        lbl_sh = Gtk.Label(
            label="Shared Drop (macOS)" if get_lang() == "en" else "Shared Drop (обмен с Mac)",
            xalign=0.0, hexpand=True,
            tooltip_text="HTTP file server on port 8899 (http://10.0.2.2:8899)" if get_lang() == "en" else "HTTP-сервер обмена файлами на порту 8899 (http://10.0.2.2:8899)"
        )
        share_sw_row.append(lbl_sh)

        share_active = subprocess.call(["pgrep", "-f", "reimsbuntu-shared-drop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        self._sw_share = Gtk.Switch()
        self._sw_share.set_active(share_active)
        self._sw_share.set_valign(Gtk.Align.CENTER)
        self._sw_share.connect("state-set", self._on_share_toggled)
        share_sw_row.append(self._sw_share)
        left.append(share_sw_row)

        btn_restart_shell = _make_tool_btn(
            "view-refresh-symbolic",
            ("Restart Shell" if get_lang() == "en" else "Перезапустить оболочку"),
            tr("Перезапустить панель Reimsbuntu Shell и системный трей")
        )
        btn_restart_shell.connect("clicked", lambda _b: subprocess.Popen(["bash", "-c", "pkill -f /usr/bin/reimsbuntu-gui"]))
        left.append(btn_restart_shell)

        left.append(Gtk.Separator())
        en = get_lang() == "en"
        hk_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hk_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hk_card.add_css_class("card")
        hk_in = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hk_in.set_margin_top(8)
        hk_in.set_margin_bottom(8)
        hk_in.set_margin_start(10)
        hk_in.set_margin_end(10)

        hotkeys = [
            ("Ctrl+Alt+G", "Reimsbuntu" if en else "Окно Reimsbuntu"),
            ("Ctrl+Alt+K", "Force stop VM" if en else "Force stop VM"),
            ("Ctrl+Alt+T", "Terminal" if en else "Терминал"),
        ]
        for k_bind, k_desc in hotkeys:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            lk = Gtk.Label(label=k_bind, xalign=0.0)
            lk.add_css_class("numeric")
            ld = Gtk.Label(label=k_desc, xalign=1.0, hexpand=True)
            ld.add_css_class("dim-label")
            r.append(lk)
            r.append(ld)
            hk_in.append(r)

        hk_card.append(hk_in)
        hk_btn = self._make_collapsible_header("hotkeys", "Hotkeys" if en else "Горячие клавиши", hk_card)
        hk_btn.set_halign(Gtk.Align.START)
        hk_btn.set_hexpand(False)
        stack = [hk_btn.get_child()]
        while stack:
            w_cur = stack.pop()
            if not w_cur:
                continue
            w_cur.remove_css_class("heading")
            if isinstance(w_cur, Gtk.Label):
                w_cur.add_css_class("dim-label")
            ch = w_cur.get_first_child()
            while ch:
                stack.append(ch)
                ch = ch.get_next_sibling()
        hk_css = Gtk.CssProvider()
        hk_css.load_from_string("button.hk-mini, button.hk-mini label { min-height: 18px; min-width: 0; padding: 1px 6px; font-size: 11.5px; font-weight: 500; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), hk_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        hk_btn.add_css_class("hk-mini")
        hk_section.append(hk_btn)
        hk_section.append(hk_card)
        left.append(hk_section)

        return left

    def _build_header_brightness(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.set_valign(Gtk.Align.CENTER)
        box.set_margin_start(10)

        self._lbl_br_pct = Gtk.Label(label="☀ 100%", xalign=1.0)
        self._lbl_br_pct.add_css_class("numeric")
        self._lbl_br_pct.set_size_request(54, -1)

        self._syncing_br = False
        self._last_br_drag = 0.0
        adj_br = Gtk.Adjustment(value=100, lower=5, upper=100, step_increment=1, page_increment=5, page_size=0)
        self._br_scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj_br)
        self._br_scale.set_draw_value(False)
        self._br_scale.set_size_request(130, 28)
        self._br_scale.set_tooltip_text(tr("Яркость экрана"))
        self._br_scale.connect("value-changed", self._on_screen_br_changed)

        self._lbl_ctemp = Gtk.Label(label="🌡 6500K", xalign=1.0)
        self._lbl_ctemp.add_css_class("numeric")
        self._lbl_ctemp.set_margin_start(10)
        self._lbl_ctemp.set_size_request(68, -1)

        adj_ct = Gtk.Adjustment(value=0, lower=0, upper=4000, step_increment=100, page_increment=500, page_size=0)
        self._ct_scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj_ct)
        self._ct_scale.set_draw_value(False)
        self._ct_scale.set_size_request(120, 28)
        self._ct_scale.add_css_class("ctemp-scale")
        self._ct_scale.set_tooltip_text(tr("Цветовая температура: слева холодный (6500K), справа тёплый (2500K)"))
        self._ct_scale.connect("value-changed", self._on_color_temp_changed)

        ct_css = Gtk.CssProvider()
        ct_css.load_from_data(b"""
            scale.ctemp-scale trough {
                background-image: linear-gradient(to right, #60a5fa, #f8fafc 50%, #f59e0b);
                min-height: 6px;
                border-radius: 999px;
            }
            scale.ctemp-scale highlight {
                background: transparent;
            }
            scale.ctemp-scale slider {
                background-color: #ffffff;
                border: 2px solid #334155;
                min-width: 16px;
                min-height: 16px;
                border-radius: 999px;
            }
        """)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            ct_css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        box.append(self._lbl_br_pct)
        box.append(self._br_scale)
        box.append(self._lbl_ctemp)
        box.append(self._ct_scale)

        try:
            ct_file = os.path.expanduser("~/.config/reimsbuntu/color_temp")
            if os.path.exists(ct_file):
                saved_k = int(open(ct_file).read().strip())
                saved_k = max(2500, min(6500, saved_k))
                self._ct_scale.set_value(6500 - saved_k)
        except Exception:
            pass

        self._sync_screen_brightness()
        GLib.timeout_add(1500, self._sync_screen_brightness)
        return box

    def _on_color_temp_changed(self, scale: Gtk.Scale) -> None:
        offset = int(round(scale.get_value() / 100.0)) * 100
        kelvin = 6500 - offset
        self._lbl_ctemp.set_text(f"🌡 {kelvin}K")
        os.makedirs(os.path.expanduser("~/.config/reimsbuntu"), exist_ok=True)
        ct_file = os.path.expanduser("~/.config/reimsbuntu/color_temp")
        try:
            open(ct_file, "w").write(str(kelvin))
        except Exception:
            pass
        if kelvin >= 6500:
            subprocess.Popen(["redshift", "-x"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["redshift", "-P", "-O", str(kelvin)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _get_screen_brightness_pct(self) -> int:
        for bpath in sorted(glob.glob("/sys/class/backlight/*/brightness")):
            try:
                bdir = os.path.dirname(bpath)
                cur = int(open(bpath).read().strip())
                mx = int(open(f"{bdir}/max_brightness").read().strip())
                if mx > 0:
                    return max(5, min(100, round(cur * 100 / mx)))
            except Exception:
                pass
        return 100

    def _sync_screen_brightness(self) -> bool:
        if getattr(self, "_syncing_br", False) or (time.monotonic() - getattr(self, "_last_br_drag", 0.0) < 2.0):
            return True
        pct = self._get_screen_brightness_pct()
        self._syncing_br = True
        try:
            if int(round(self._br_scale.get_value())) != pct:
                self._br_scale.set_value(pct)
            self._lbl_br_pct.set_text(f"☀ {pct}%")
        finally:
            self._syncing_br = False
        return True

    def _on_screen_br_changed(self, scale: Gtk.Scale) -> None:
        if getattr(self, "_syncing_br", False):
            return
        self._last_br_drag = time.monotonic()
        pct = max(5, min(100, int(round(scale.get_value()))))
        self._lbl_br_pct.set_text(f"☀ {pct}%")
        self._pending_br_pct = pct
        if not getattr(self, "_br_apply_scheduled", False):
            self._br_apply_scheduled = True
            GLib.timeout_add(35, self._apply_pending_brightness)

    def _apply_pending_brightness(self) -> bool:
        self._br_apply_scheduled = False
        pct = getattr(self, "_pending_br_pct", 100)
        cmd = (
            f"if ls /sys/class/backlight/*/brightness >/dev/null 2>&1; then "
            f"  (brightnessctl -c backlight set {pct}% >/dev/null 2>&1 || "
            f"   sudo -n brightnessctl -c backlight set {pct}% >/dev/null 2>&1 || "
            f"   for b in /sys/class/backlight/*; do "
            f"     mx=$(cat \"$b/max_brightness\" 2>/dev/null || echo 0); "
            f"     [ \"$mx\" -gt 0 ] && echo $(( mx * {pct} / 100 )) | sudo -n tee \"$b/brightness\" >/dev/null 2>&1; "
            f"   done); "
            f"else "
            f"  ddcutil setvcp 10 {pct} >/dev/null 2>&1 || true; "
            f"fi"
        )
        subprocess.Popen(["bash", "-c", cmd])
        return False

    def _on_clean_clicked(self, btn: Gtk.Button) -> None:
        btn.set_sensitive(False)
        self._toasts.add_toast(Adw.Toast(title=tr("Очистка кэшей и дефрагментация ОЗУ..."), timeout=2))

        def _done():
            btn.set_sensitive(True)
            self._toasts.add_toast(Adw.Toast(title=tr("Кэш очищен, оперативная память освобождена"), timeout=3))
            return False

        subprocess.Popen(["bash", "-c", "sudo -n /usr/local/bin/reimsbuntu-drop-caches 2>/dev/null; [ -x /usr/local/bin/clean-system ] && sudo -n /usr/local/bin/clean-system 2>/dev/null"])
        GLib.timeout_add(1200, _done)

    def _has_browser_installed(self) -> str:
        for b in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "/snap/bin/chromium"):
            if b.startswith("/"):
                if os.path.exists(b):
                    return b
            else:
                if subprocess.call(["which", b], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
                    return b
        return ""

    def _build_browser_top_btn(self) -> Gtk.Button:
        has_b = bool(self._has_browser_installed())
        self._btn_browser_top = Gtk.Button(
            label="🌐 Браузер" if get_lang() == "ru" else "🌐 Browser",
            tooltip_text=tr("Открыть или установить браузер Chromium")
        )
        self._btn_browser_top.set_sensitive(True)
        if has_b:
            self._btn_browser_top.add_css_class("suggested-action")
        self._btn_browser_top.connect("clicked", self._on_browser_top_clicked)
        return self._btn_browser_top

    def _on_browser_top_clicked(self, btn: Gtk.Button) -> None:
        b = self._has_browser_installed()
        if b:
            btn.add_css_class("suggested-action")
            cmd = (
                f'FLAGS="--no-first-run --password-store=basic"; '
                f'[ "$(id -u)" = "0" ] && FLAGS="$FLAGS --no-sandbox --user-data-dir=/root/.config/chromium"; '
                f'nohup "{b}" $FLAGS https://google.com >/dev/null 2>&1 &'
            )
            subprocess.Popen(["bash", "-c", cmd])
            return

        dlg = Adw.AlertDialog(
            heading=tr("Браузер не установлен"),
            body=tr("В базовом образе браузер не предустановлен для экономии ОЗУ и места. Скачать и установить Chromium сейчас?")
        )
        dlg.add_response("cancel", tr("Отмена"))
        dlg.add_response("install", tr("Установить Chromium"))
        dlg.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)

        def _on_resp(_d, resp):
            if resp == "install":
                install_cmd = (
                    'echo "=== Установка Chromium ==="; '
                    'sudo apt-get update && (sudo apt-get install -y chromium || sudo apt-get install -y chromium-browser); '
                    'BIN=$(command -v chromium || command -v chromium-browser); '
                    'if [ -n "$BIN" ]; then '
                    '  FLAGS="--no-first-run --password-store=basic"; '
                    '  [ "$(id -u)" = "0" ] && FLAGS="$FLAGS --no-sandbox --user-data-dir=/root/.config/chromium"; '
                    '  nohup "$BIN" $FLAGS https://google.com >/dev/null 2>&1 & '
                    'fi; '
                    'echo "=== Готово! Окно закроется через 2 сек ==="; sleep 2'
                )
                subprocess.Popen(["qterminal", "-e", "bash", "-c", install_cmd])
                GLib.timeout_add(4000, lambda: (self._btn_browser_top.add_css_class("suggested-action") if self._has_browser_installed() else None) or bool(not self._has_browser_installed()))

        dlg.connect("response", _on_resp)
        dlg.present(self)

    def _scan_reims_vms(self) -> list:
        import glob
        vms_dir = os.path.expanduser("~/.local/share/reims-ctl/vms")
        return [os.path.basename(os.path.dirname(x)) for x in sorted(glob.glob(f"{vms_dir}/*/vm.toml"))]

    def _reims_bin(self) -> str:
        import shutil
        for cand in (
            shutil.which("reims-ctl"),
            os.path.expanduser("~/.cargo/bin/reims-ctl"),
            os.path.expanduser("~/.local/bin/reims-ctl"),
            "/usr/local/bin/reims-ctl",
            "/usr/bin/reims-ctl",
        ):
            if cand and os.path.exists(cand):
                return cand
        return "reims-ctl"

    def _scan_vulkan_icds(self) -> list:
        icds = [("Auto (Default)", "auto", "")]
        try:
            out = subprocess.check_output(
                [self._reims_bin(), "gpus"],
                stderr=subprocess.STDOUT,
                timeout=3.0,
            ).decode("utf-8", "ignore")
            for line in out.splitlines():
                m = re.match(r"^\s*(\d+)\.\s+(.+?)\s+\[[^\]]+\]\s+(\S+\.json)\s*$", line)
                if m:
                    num, name, jpath = m.group(1), m.group(2).strip(), m.group(3)
                    short_name = name.replace("(R)", "").replace("Laptop GPU", "").strip()
                    icds.append((f"{num}. {short_name}", num, jpath))
        except Exception:
            pass
        return icds

    def _selected_vm_name(self) -> str:
        if not getattr(self, "_has_real_vms", False):
            return ""
        if hasattr(self, "_dd_vm") and hasattr(self, "_vm_list"):
            idx = self._dd_vm.get_selected()
            if 0 <= idx < len(self._vm_list):
                return self._vm_list[idx]
        return ""

    def _on_share_help_clicked(self, _btn) -> None:
        en = get_lang() == "en"
        nl = chr(10)
        body_en = (
            "1. Turn on the «Shared Drop (macOS)» switch below Deskflow." + nl + nl +
            "2. Click «📂» to open ~/MacOS-Share and place any files you want to send to macOS." + nl + nl +
            "3. In macOS Safari, open:" + nl +
            "   http://10.0.2.2:8899" + nl + nl +
            "• Download to Mac: click a file name in the list." + nl +
            "• Upload from Mac to Linux: click «Choose File» -> «Upload to Linux»."
        )
        body_ru = (
            "1. Включите тумблер «Shared Drop (обмен с Mac)» под кнопкой Deskflow." + nl + nl +
            "2. Нажмите «📂», чтобы открыть папку ~/MacOS-Share и положить нужные файлы." + nl + nl +
            "3. В Safari внутри macOS откройте:" + nl +
            "   http://10.0.2.2:8899" + nl + nl +
            "• Скачать на Mac: нажмите на имя файла в списке." + nl +
            "• Загрузить с Mac в Linux: выберите файл и нажмите «Upload to Linux»."
        )
        dlg = Adw.AlertDialog(
            heading="Shared Drop — macOS File Sharing" if en else "Shared Drop — обмен файлами с macOS",
            body=body_en if en else body_ru
        )
        dlg.add_response("copy", "📋 Copy URL" if en else "📋 Копировать адрес")
        dlg.add_response("close", "Close" if en else "Закрыть")
        dlg.set_response_appearance("close", Adw.ResponseAppearance.SUGGESTED)

        def _on_resp(_d, resp):
            if resp == "copy":
                try:
                    Gdk.Display.get_default().get_clipboard().set("http://10.0.2.2:8899")
                    self._toasts.add_toast(Adw.Toast(
                        title="Copied http://10.0.2.2:8899" if en else "Скопировано: http://10.0.2.2:8899",
                        timeout=2
                    ))
                except Exception:
                    pass

        dlg.connect("response", _on_resp)
        dlg.present(self)

    def _on_open_share_dir(self, _btn) -> None:
        sdir = os.path.expanduser("~/MacOS-Share")
        os.makedirs(sdir, exist_ok=True)
        cmd = f'nohup /usr/local/bin/reimsbuntu-finder "{sdir}" >/dev/null 2>&1 &'
        subprocess.Popen(["bash", "-c", cmd], start_new_session=True)

    def _on_share_toggled(self, _sw, state: bool) -> bool:
        en = get_lang() == "en"
        sdir = os.path.expanduser("~/MacOS-Share")
        os.makedirs(sdir, exist_ok=True)
        subprocess.call(["pkill", "-f", "reimsbuntu-shared-drop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if state:
            subprocess.Popen(["/usr/local/bin/reimsbuntu-shared-drop"], start_new_session=True)
            self._toasts.add_toast(Adw.Toast(
                title="Shared Drop active: open http://10.0.2.2:8899 in macOS Safari" if en else "Shared Drop активен: в Safari на Mac откройте http://10.0.2.2:8899",
                timeout=4
            ))
        else:
            self._toasts.add_toast(Adw.Toast(
                title="Shared Drop stopped" if en else "Shared Drop остановлен",
                timeout=2
            ))
        return False

    def _qemu_img_bin(self) -> str:
        import shutil
        for cand in (
            os.path.expanduser("~/.local/share/reims-ctl/qemu/current/bin/qemu-img"),
            shutil.which("qemu-img"),
            "/usr/bin/qemu-img",
        ):
            if cand and os.path.exists(cand):
                return cand
        return "qemu-img"

    def _vm_qcow2_paths(self, vm: str) -> list:
        vdir = os.path.expanduser(f"~/.local/share/reims-ctl/vms/{vm}")
        res = []
        for fn in ("disk.qcow2", "opencore.qcow2"):
            fp = os.path.join(vdir, fn)
            if os.path.isfile(fp):
                res.append(fp)
        return res

    def _fmt_bytes_short(self, b: int) -> str:
        if b < 1024 * 1024:
            return f"{max(1, b // 1024)} KB" if b > 0 else "0 MB"
        if b < 1024 ** 3:
            return f"{b / (1024 ** 2):.1f} MB"
        return f"{b / (1024 ** 3):.2f} GB"

    def _rebuild_snap_list(self) -> None:
        if not hasattr(self, "_dd_snap"):
            return
        en = get_lang() == "en"
        vm = self._selected_vm_name()
        snaps = []
        labels = []
        if vm:
            disk_p = os.path.expanduser(f"~/.local/share/reims-ctl/vms/{vm}/disk.qcow2")
            if os.path.isfile(disk_p):
                try:
                    out = subprocess.check_output([self._qemu_img_bin(), "info", "--output=json", disk_p], stderr=subprocess.DEVNULL, timeout=3).decode("utf-8", "ignore")
                    info = json.loads(out)
                    for sp in info.get("snapshots", []):
                        tag = sp.get("name", "")
                        if not tag:
                            continue
                        sz_bytes = int(sp.get("vm-state-size", 0))
                        snaps.append(tag)
                        labels.append(f"{tag} ({self._fmt_bytes_short(sz_bytes)})")
                except Exception:
                    pass
        self._has_real_snaps = bool(snaps)
        self._snap_names = snaps
        self._snap_list = labels if labels else ["No snapshots" if en else "Нет снимков"]
        self._dd_snap.set_model(Gtk.StringList.new(self._snap_list))
        self._dd_snap.set_selected(len(self._snap_list) - 1 if snaps else 0)

    def _on_snap_save(self, _btn) -> None:
        vm = self._selected_vm_name()
        if not vm or getattr(self, "_was_vm_running", False):
            return
        import datetime
        default_name = "snap_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dlg = Adw.AlertDialog(
            heading=tr("Создать снимок ВМ"),
            body=tr(f"Снимок сохранит текущее состояние диска и OpenCore для «{vm}». Введите имя снимка (латиницей без пробелов):")
        )
        entry = Gtk.Entry(text=default_name)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", tr("Отмена"))
        dlg.add_response("save", tr("Создать"))
        dlg.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def _on_resp(_d, resp):
            if resp != "save":
                return
            sname = re.sub(r"[^A-Za-z0-9._-]", "_", entry.get_text().strip()) or default_name
            self._toasts.add_toast(Adw.Toast(title=tr(f"Создание снимка {sname}..."), timeout=2))
            def _worker():
                qimg = self._qemu_img_bin()
                ok = True
                for fp in self._vm_qcow2_paths(vm):
                    rc = subprocess.call([qimg, "snapshot", "-c", sname, fp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if rc != 0:
                        ok = False
                def _done():
                    self._rebuild_snap_list()
                    self._toasts.add_toast(Adw.Toast(title=tr(f"Снимок {sname} создан ✔") if ok else tr("Ошибка создания снимка"), timeout=3))
                    return False
                GLib.idle_add(_done)
            threading.Thread(target=_worker, daemon=True).start()

        dlg.connect("response", _on_resp)
        dlg.present(self)

    def _on_snap_restore(self, _btn) -> None:
        vm = self._selected_vm_name()
        if not vm or not getattr(self, "_has_real_snaps", False) or getattr(self, "_was_vm_running", False):
            return
        sname = self._snap_names[self._dd_snap.get_selected()]
        dlg = Adw.AlertDialog(
            heading=tr("Откатить ВМ на снимок?"),
            body=tr(f"Текущие изменения в «{vm}» после снимка «{sname}» будут потеряны. Продолжить?")
        )
        dlg.add_response("cancel", tr("Отмена"))
        dlg.add_response("restore", tr("Откатить"))
        dlg.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)

        def _on_resp(_d, resp):
            if resp != "restore":
                return
            def _worker():
                qimg = self._qemu_img_bin()
                ok = True
                for fp in self._vm_qcow2_paths(vm):
                    rc = subprocess.call([qimg, "snapshot", "-a", sname, fp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if rc != 0 and fp.endswith("disk.qcow2"):
                        ok = False
                def _done():
                    self._toasts.add_toast(Adw.Toast(title=tr(f"Откат на {sname} выполнен ✔") if ok else tr("Ошибка отката снимка"), timeout=3))
                    return False
                GLib.idle_add(_done)
            threading.Thread(target=_worker, daemon=True).start()

        dlg.connect("response", _on_resp)
        dlg.present(self)

    def _on_snap_delete(self, _btn) -> None:
        vm = self._selected_vm_name()
        if not vm or not getattr(self, "_has_real_snaps", False) or getattr(self, "_was_vm_running", False):
            return
        sname = self._snap_names[self._dd_snap.get_selected()]
        def _worker():
            qimg = self._qemu_img_bin()
            for fp in self._vm_qcow2_paths(vm):
                subprocess.call([qimg, "snapshot", "-d", sname, fp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            def _done():
                self._rebuild_snap_list()
                self._toasts.add_toast(Adw.Toast(title=tr(f"Снимок {sname} удалён"), timeout=2))
                return False
            GLib.idle_add(_done)
        threading.Thread(target=_worker, daemon=True).start()

    def _on_vm_insert_installer(self, _btn) -> None:
        en = get_lang() == "en"
        vm = self._selected_vm_name()
        if not vm:
            return
        fd = Gtk.FileDialog(title="Select macOS installer (.dmg / .img)" if en else "Выберите установочный образ macOS (.dmg / .img)")
        flt = Gtk.FileFilter()
        flt.set_name("Disk Images (*.dmg, *.img, *.iso)")
        for pat in ("*.dmg", "*.DMG", "*.img", "*.IMG", "*.iso", "*.ISO"):
            flt.add_pattern(pat)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        fd.set_filters(store)

        def _on_chosen(dialog, res):
            try:
                f = dialog.open_finish(res)
                if not f:
                    return
                path = f.get_path()
                if not path:
                    return
                self._toasts.add_toast(Adw.Toast(
                    title=f"Attaching {os.path.basename(path)}..." if en else f"Подключение {os.path.basename(path)}...",
                    timeout=3
                ))
                def _worker():
                    rc = subprocess.call([self._reims_bin(), "insert", vm, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    def _done():
                        self._toasts.add_toast(Adw.Toast(
                            title=(f"Installer attached to {vm} ✔" if rc == 0 else "Failed to attach installer")
                            if en else
                            (f"Образ подключён к {vm} ✔" if rc == 0 else "Ошибка подключения образа"),
                            timeout=3
                        ))
                        return False
                    GLib.idle_add(_done)
                threading.Thread(target=_worker, daemon=True).start()
            except Exception:
                pass

        fd.open(self, None, _on_chosen)

    def _on_vm_eject_installer(self, _btn) -> None:
        en = get_lang() == "en"
        vm = self._selected_vm_name()
        if not vm:
            return
        def _worker():
            rc = subprocess.call([self._reims_bin(), "eject", vm], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            def _done():
                self._toasts.add_toast(Adw.Toast(
                    title=(f"Installer ejected from {vm} ✔" if rc == 0 else "No installer attached or eject failed")
                    if en else
                    (f"Образ извлечён из {vm} ✔" if rc == 0 else "Образ не был подключён или ошибка извлечения"),
                    timeout=3
                ))
                return False
            GLib.idle_add(_done)
        threading.Thread(target=_worker, daemon=True).start()

    def _on_vm_show_logs(self, _btn) -> None:
        en = get_lang() == "en"
        vm = self._selected_vm_name()
        if not vm:
            return
        try:
            out = subprocess.check_output([self._reims_bin(), "logs", vm], stderr=subprocess.STDOUT, timeout=4).decode("utf-8", "ignore")
        except Exception as e:
            out = str(e)
        lines = out.splitlines()[-120:]
        body_txt = "\n".join(lines) if lines else ("No logs available yet." if en else "Логи пока пусты.")

        win_log = Adw.Window(title=f"QEMU Logs — {vm}", default_width=760, default_height=480, transient_for=self)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        hb = Adw.HeaderBar()
        box.append(hb)

        tv = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        tv.get_buffer().set_text(body_txt)
        tv.set_margin_top(10)
        tv.set_margin_bottom(10)
        tv.set_margin_start(12)
        tv.set_margin_end(12)
        sc = Gtk.ScrolledWindow(child=tv, vexpand=True, hexpand=True)
        box.append(sc)
        win_log.set_content(box)
        win_log.present()

    def _on_vm_export_report(self, _btn) -> None:
        en = get_lang() == "en"
        vm = self._selected_vm_name()
        if not vm:
            return
        self._btn_vm_report.set_sensitive(False)
        self._toasts.add_toast(Adw.Toast(
            title=f"Building bug report for {vm}..." if en else f"Сборка отчёта для {vm}...",
            timeout=2
        ))
        def _worker():
            rc = subprocess.call([self._reims_bin(), "report", vm], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            def _done():
                self._btn_vm_report.set_sensitive(True)
                self._toasts.add_toast(Adw.Toast(
                    title=("Bug report ZIP saved to ~/Downloads ✔" if rc == 0 else "Failed to export report")
                    if en else
                    ("ZIP-отчёт сохранён в ~/Downloads ✔" if rc == 0 else "Ошибка сборки отчёта"),
                    timeout=4
                ))
                return False
            GLib.idle_add(_done)
        threading.Thread(target=_worker, daemon=True).start()

    def _rebuild_usb_list(self) -> None:
        if not hasattr(self, "_usb_box"):
            return
        ch = self._usb_box.get_first_child()
        while ch:
            nxt = ch.get_next_sibling()
            self._usb_box.remove(ch)
            ch = nxt
        vm = self._selected_vm_name()
        toml_p = os.path.expanduser(f"~/.local/share/reims-ctl/vms/{vm}/vm.toml")
        attached_ids = set()
        try:
            raw = open(toml_p, encoding="utf-8").read()
            attached_ids = set(re.findall(r'id\s*=\s*"([0-9a-fA-F]{4}:[0-9a-fA-F]{4})"', raw))
        except Exception:
            pass
        try:
            out = subprocess.check_output([self._reims_bin(), "usb"], stderr=subprocess.DEVNULL, timeout=3).decode("utf-8", "ignore")
            found = 0
            for line in out.splitlines():
                m = re.match(r"^\s*\d+\.\s+(.+?)\s+\[([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\]\s*(.*)$", line)
                if not m:
                    continue
                dev_name, vid_pid, tags = m.group(1).strip(), m.group(2).lower(), m.group(3).lower()
                if any(k in tags or k in dev_name.lower() for k in ("keyboard", "mouse", "bluetooth", "receiver")):
                    continue
                short_name = dev_name.replace("Sonix Technology Co., Ltd. ", "")[:24]
                cb = Gtk.CheckButton(label=f"{short_name} [{vid_pid}]", active=(vid_pid in attached_ids))
                cb.connect("toggled", self._on_usb_toggled, vid_pid)
                self._usb_box.append(cb)
                found += 1
            if found == 0:
                lbl = Gtk.Label(label="No extra USB devices" if get_lang() == "en" else "Нет доп. USB-устройств", xalign=0.0)
                lbl.add_css_class("dim-label")
                self._usb_box.append(lbl)
        except Exception:
            pass

    def _on_usb_toggled(self, btn: Gtk.CheckButton, vid_pid: str) -> None:
        if getattr(self, "_sync_disp", False):
            return
        vm = self._selected_vm_name()
        flag = "--add" if btn.get_active() else "--remove"
        subprocess.Popen([self._reims_bin(), "usb", vm, flag, vid_pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _load_selected_vm_cfg(self) -> None:
        vm = self._selected_vm_name()
        toml_p = os.path.expanduser(f"~/.local/share/reims-ctl/vms/{vm}/vm.toml")
        self._sync_disp = True
        try:
            raw = open(toml_p, encoding="utf-8").read()
            m_mem = re.search(r"memory_mib\s*=\s*(\d+)", raw)
            if m_mem:
                gb_str = f"{int(round(int(m_mem.group(1)) / 1024))}G"
                if gb_str in self._ram_options:
                    self._dd_ram.set_selected(self._ram_options.index(gb_str))
            m_cpu = re.search(r"cpus\s*=\s*(\d+)", raw)
            if m_cpu and m_cpu.group(1) in self._cpu_options:
                self._dd_cpu.set_selected(self._cpu_options.index(m_cpu.group(1)))
            m_res = re.search(r'resolution\s*=\s*"([^"]+)"', raw)
            if m_res and m_res.group(1) in self._res_options:
                self._dd_res.set_selected(self._res_options.index(m_res.group(1)))
            m_icd = re.search(r'driver_file\s*=\s*"([^"]+)"', raw)
            if m_icd:
                for i, (_, _, fp) in enumerate(self._gpu_icds):
                    if fp and fp == m_icd.group(1):
                        self._dd_gpu.set_selected(i)
                        break
            else:
                self._dd_gpu.set_selected(0)
            self._chk_fullscreen.set_active("borderless = true" in raw)
            m_au = re.search(r"\[audio\]\s*enabled\s*=\s*(true|false)", raw)
            if m_au:
                self._chk_audio.set_active(m_au.group(1) == "true")
            if hasattr(self, "_chk_capture"):
                self._chk_capture.set_active(bool(re.search(r"capture\s*=\s*true", raw)))
            m_dc = re.search(r'disk_controller\s*=\s*"([^"]+)"', raw)
            if m_dc and hasattr(self, "_dd_disk") and m_dc.group(1) in self._disk_options:
                self._dd_disk.set_selected(self._disk_options.index(m_dc.group(1)))
            m_ab = re.search(r'backend\s*=\s*"([^"]+)"', raw)
            if m_ab and hasattr(self, "_dd_aud_drv") and m_ab.group(1) in self._aud_options:
                self._dd_aud_drv.set_selected(self._aud_options.index(m_ab.group(1)))
            m_dp = re.search(r'displays\s*=\s*(\d+)', raw)
            if m_dp and hasattr(self, "_dd_displays") and m_dp.group(1) in self._disp_options:
                self._dd_displays.set_selected(self._disp_options.index(m_dp.group(1)))
        except Exception:
            pass
        finally:
            self._sync_disp = False
        self._rebuild_usb_list()
        self._rebuild_snap_list()

    def _on_vm_selected(self, _dd, _pspec) -> None:
        self._load_selected_vm_cfg()
        self._refresh_side_ui()

    def _on_vm_param_changed(self, *_args) -> None:
        if getattr(self, "_sync_disp", False) or not getattr(self, "_has_real_vms", False):
            return
        vm = self._selected_vm_name()
        if not vm:
            return
        mem_s = self._ram_options[self._dd_ram.get_selected()]
        cpu_s = self._cpu_options[self._dd_cpu.get_selected()]
        res_s = self._res_options[self._dd_res.get_selected()]
        gpu_arg = self._gpu_icds[self._dd_gpu.get_selected()][1] or "auto"
        fs_b = "true" if self._chk_fullscreen.get_active() else "false"
        au_b = "true" if self._chk_audio.get_active() else "false"
        cmd = [
            self._reims_bin(), "set", vm,
            "--memory", mem_s,
            "--cpus", cpu_s,
            "--gpu", gpu_arg,
            "--resolution", res_s,
            "--borderless", fs_b,
            "--audio", au_b,
        ]
        if hasattr(self, "_dd_disk"):
            cmd.extend(["--disk-controller", self._disk_options[self._dd_disk.get_selected()]])
        if hasattr(self, "_dd_aud_drv"):
            cmd.extend(["--audio-backend", self._aud_options[self._dd_aud_drv.get_selected()]])
        if hasattr(self, "_dd_displays"):
            cmd.extend(["--displays", self._disp_options[self._dd_displays.get_selected()]])
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except Exception:
            pass
        if hasattr(self, "_vm_status"):
            gb_val = mem_s.rstrip("G")
            self._vm_status.set_text(f"Status: Stopped ({gb_val} GB)" if get_lang() == "en" else f"Статус: Стоп ({gb_val} GB)")
        self._refresh_side_ui()

    def _on_update_opencore(self, _btn) -> None:
        en = get_lang() == "en"
        vm = self._selected_vm_name()
        if not vm or getattr(self, "_was_vm_running", False):
            return
        dlg = Adw.AlertDialog(
            heading="Update OpenCore Bootloader" if en else "Обновить загрузчик OpenCore",
            body=(
                f"Rebuild OpenCore image for «{vm}» using installed reims-util while preserving Mac serial numbers and UUID?"
                if en else
                f"Пересобрать образ загрузчика OpenCore для «{vm}» с сохранением серийных номеров и UUID Mac?"
            )
        )
        dlg.add_response("cancel", "Cancel" if en else "Отмена")
        dlg.add_response("run", "Rebuild OpenCore" if en else "Обновить OpenCore")
        dlg.set_response_appearance("run", Adw.ResponseAppearance.SUGGESTED)

        def _on_resp(_d, resp):
            if resp != "run":
                return
            self._btn_oc_upd.set_sensitive(False)
            self._toasts.add_toast(Adw.Toast(
                title=f"Updating OpenCore for {vm}..." if en else f"Обновление OpenCore для {vm}...",
                timeout=3
            ))
            def _worker():
                rc = subprocess.call([self._reims_bin(), "update-opencore", vm], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                def _done():
                    self._btn_oc_upd.set_sensitive(True)
                    self._toasts.add_toast(Adw.Toast(
                        title=(f"OpenCore updated for {vm} ✔" if rc == 0 else "Failed to update OpenCore")
                        if en else
                        (f"OpenCore для {vm} обновлён ✔" if rc == 0 else "Ошибка обновления OpenCore"),
                        timeout=3
                    ))
                    return False
                GLib.idle_add(_done)
            threading.Thread(target=_worker, daemon=True).start()

        dlg.connect("response", _on_resp)
        dlg.present(self)

    def _on_open_reims_updater(self, _btn) -> None:
        if hasattr(self, "_toasts"):
            self._toasts.add_toast(Adw.Toast(title=tr("⏳ Запуск установщика reims-ctl..."), timeout=2))
        def _run_and_recheck():
            try:
                subprocess.run(["pkill", "-9", "-f", "reimsbuntu-reims-updater"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                p = subprocess.Popen(["/usr/local/bin/reimsbuntu-reims-updater"], start_new_session=True)
                p.wait()
            except Exception:
                pass
            GLib.idle_add(lambda: (self._refresh_side_ui(), self._start_reims_doctor_check(), False)[-1])
        threading.Thread(target=_run_and_recheck, daemon=True).start()

    def _is_reims_installed(self) -> bool:
        rc = self._reims_bin()
        has_rc = os.path.isfile(rc) or (shutil.which(rc) is not None)
        qemu_p = os.path.expanduser("~/.local/share/reims-ctl/qemu/current/bin/qemu-system-x86_64")
        has_qemu = os.path.isfile(qemu_p) or (shutil.which("qemu-system-x86_64") is not None)
        return bool(has_rc and has_qemu)

    def _start_reims_doctor_check(self) -> None:
        self._reims_checking = True
        self._refresh_side_ui()

        def _worker():
            fails = []
            rc = self._reims_bin()
            if not rc or not os.path.exists(rc):
                fails.append("reims-ctl binary missing")
            else:
                qemu_p = os.path.expanduser("~/.local/share/reims-ctl/qemu/current/bin/qemu-system-x86_64")
                if not os.path.isfile(qemu_p) and shutil.which("qemu-system-x86_64") is None:
                    fails.append("QEMU hypervisor missing")
                try:
                    pr = subprocess.run([rc, "doctor"], capture_output=True, text=True, timeout=6)
                    for ln in (pr.stdout + "\n" + pr.stderr).splitlines():
                        if ln.strip().startswith("FAIL "):
                            fails.append(ln.strip())
                except Exception as ex:
                    fails.append(str(ex))

            def _apply():
                self._reims_checking = False
                self._reims_ready = (len(fails) == 0)
                self._reims_missing_msg = "\n".join(fails[:4])
                if hasattr(self, "_btn_reims_upd"):
                    if self._reims_ready:
                        self._btn_reims_upd.remove_css_class("suggested-action")
                    else:
                        self._btn_reims_upd.add_css_class("suggested-action")
                self._refresh_side_ui()
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_vm_start_configured(self, _btn) -> None:
        if getattr(self, "_services_updating", False):
            self._toasts.add_toast(Adw.Toast(title=tr("Дождитесь завершения обновления служб и драйверов"), timeout=3))
            return
        self._on_vm_param_changed()
        vm = self._selected_vm_name()
        mem_s = self._ram_options[self._dd_ram.get_selected()]
        gb = int(mem_s.rstrip("G"))
        if vm == "tahoe":
            self._on_tahoe_run(None, gb)
        else:
            self._launch_reims_vm_with_deps(vm, gb)
            en = get_lang() == "en"
            self._toasts.add_toast(Adw.Toast(title=f"Starting {vm} ({mem_s})..." if en else f"Запуск {vm} ({mem_s})...", timeout=3))

    def _build_cmd_top_btn(self) -> Gtk.Button:
        btn = Gtk.Button(label=">_ cmd", tooltip_text=tr("Открыть терминал"))
        btn.connect("clicked", self._on_cmd_clicked)
        return btn

    def _build_reims_cli_btn(self) -> Gtk.Button:
        btn = Gtk.Button(label="reims-ctl", tooltip_text=tr("Запустить консольную утилиту reims-ctl в терминале"))
        btn.connect("clicked", self._on_reims_cli_clicked)
        return btn

    def _open_reims_cli_first_boot(self) -> bool:
        if os.path.exists("/run/live/medium/live/filesystem.squashfs") or os.path.exists("/cdrom/live/filesystem.squashfs"):
            return False
        cdir = os.path.expanduser("~/.config/reimsbuntu")
        os.makedirs(cdir, exist_ok=True)
        flag = f"{cdir}/first_boot_reims_cli.done"
        if not os.path.exists(flag):
            try:
                open(flag, "w").write("1")
                self._on_reims_cli_clicked(None)
            except Exception:
                pass
        return False

    def _on_reims_cli_clicked(self, _btn: Gtk.Button) -> None:
        cmd = "for t in qterminal lxterminal x-terminal-emulator xterm; do command -v $t >/dev/null 2>&1 && exec $t -e bash -ic 'reims-ctl'; done"
        subprocess.Popen(["bash", "-c", cmd], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _on_cmd_clicked(self, _btn: Gtk.Button) -> None:
        cmd = "for t in qterminal lxterminal x-terminal-emulator xterm; do command -v $t >/dev/null 2>&1 && exec $t; done"
        subprocess.Popen(["bash", "-c", cmd], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _is_tgpu_enabled(self) -> bool:
        return os.path.exists("/tmp/tgpu.active")

    def _detect_gpu_name(self) -> str:
        if hasattr(self, "_cached_gpu_name"):
            return self._cached_gpu_name
        name = "GPU"
        try:
            out = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], stderr=subprocess.DEVNULL, timeout=1.5).decode().strip().splitlines()
            if out and out[0].strip():
                name = out[0].strip().replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "")
        except Exception:
            try:
                lsp = subprocess.check_output(["lspci"], stderr=subprocess.DEVNULL, timeout=1.5).decode()
                for ln in lsp.splitlines():
                    if "VGA compatible controller" in ln or "3D controller" in ln:
                        m = re.search(r"\[([^\]]+)\]", ln)
                        if m:
                            name = m.group(1).strip()
                            break
            except Exception:
                pass
        self._cached_gpu_name = name
        return name

    def _build_tgpu_btn(self) -> Gtk.ToggleButton:
        is_on = self._is_tgpu_enabled()
        gpu_n = self._detect_gpu_name()
        tip = f"Lock {gpu_n} at max clocks (P0)" if get_lang() == "en" else f"Фиксировать высокие частоты {gpu_n} (P0 / Max Clock)"
        self._btn_tgpu = Gtk.ToggleButton(label="TGPU", active=is_on, tooltip_text=tip)
        if is_on:
            self._btn_tgpu.add_css_class("suggested-action")
        self._syncing_tgpu_btn = False
        self._btn_tgpu.connect("toggled", self._on_tgpu_btn_toggled)
        GLib.timeout_add(1500, self._sync_tgpu_btn)
        return self._btn_tgpu

    def _on_tgpu_btn_toggled(self, btn: Gtk.ToggleButton) -> None:
        if getattr(self, "_syncing_tgpu_btn", False):
            return
        active = btn.get_active()
        hw_backend.set_gpu_performance(9999 if active else 0)
        if active:
            btn.add_css_class("suggested-action")
            try: open("/tmp/tgpu.active", "w").write("1")
            except Exception: pass
            if os.path.exists("/usr/local/bin/gpu-max-perf"):
                subprocess.Popen(["sudo", "-n", "/usr/local/bin/gpu-max-perf"])
            self._toasts.add_toast(Adw.Toast(title=tr("TGPU включён: максимальная производительность GPU"), timeout=2))
        else:
            btn.remove_css_class("suggested-action")
            try: os.remove("/tmp/tgpu.active")
            except Exception: pass
            if os.path.exists("/usr/local/bin/gpu-auto-perf"):
                subprocess.Popen(["sudo", "-n", "/usr/local/bin/gpu-auto-perf"])
            self._toasts.add_toast(Adw.Toast(title=tr("TGPU выключен: авто-режим частот GPU"), timeout=2))

    def _sync_tgpu_btn(self) -> bool:
        self._btn_tgpu.set_sensitive(True)
        is_on = self._is_tgpu_enabled()
        if self._btn_tgpu.get_active() != is_on:
            self._syncing_tgpu_btn = True
            self._btn_tgpu.set_active(is_on)
            if is_on:
                self._btn_tgpu.add_css_class("suggested-action")
            else:
                self._btn_tgpu.remove_css_class("suggested-action")
            self._syncing_tgpu_btn = False
        return True

    def _build_tahoe_cc_popover(self) -> Gtk.MenuButton:
        en = get_lang() == "en"
        ico = Gtk.Image.new_from_icon_name("preferences-other-symbolic")
        ico.set_pixel_size(14)
        btn = Gtk.MenuButton(
            child=ico,
            tooltip_text="Control Center (macOS Tahoe)" if en else "Пункт управления (macOS Tahoe)"
        )
        btn.add_css_class("flat")

        pop = Gtk.Popover()
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(14)
        root.set_margin_end(14)
        root.set_size_request(295, -1)

        # Top row: Glass toggle tiles (HUD, TurboBoost, TGPU, Shared Drop)
        tiles = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        tiles.attach(self._build_hud_btn(), 0, 0, 1, 1)
        tiles.attach(self._build_turbo_btn(), 1, 0, 1, 1)
        tiles.attach(self._build_tgpu_btn(), 0, 1, 1, 1)

        btn_drop = Gtk.ToggleButton(label="Shared Drop :8899")
        btn_drop.set_active(subprocess.call(["pgrep", "-f", "reimsbuntu-shared-drop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0)
        def _on_drop_t(tb):
            if tb.get_active():
                os.makedirs(os.path.expanduser("~/MacOS-Share"), exist_ok=True)
                subprocess.Popen(["bash", "-c", "nohup /usr/local/bin/reimsbuntu-shared-drop >/dev/null 2>&1 &"])
            else:
                subprocess.Popen(["bash", "-c", "pkill -f reimsbuntu-shared-drop 2>/dev/null || true"])
        btn_drop.connect("toggled", _on_drop_t)
        tiles.attach(btn_drop, 1, 1, 1, 1)
        root.append(tiles)

        # Quick launch row (Terminal / reims-ctl / Browser)
        qrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
        qrow.append(self._build_cmd_top_btn())
        qrow.append(self._build_reims_cli_btn())
        qrow.append(self._build_browser_top_btn())
        root.append(qrow)

        # Display brightness & Night Shift slider card
        disp_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        disp_card.add_css_class("card")
        disp_card.set_margin_top(2)
        d_lbl = Gtk.Label(label="Display & Night Shift" if en else "Дисплей и ночной свет", xalign=0.0)
        d_lbl.add_css_class("caption-heading")
        d_lbl.set_margin_top(8)
        d_lbl.set_margin_start(10)
        disp_card.append(d_lbl)
        br_box = self._build_header_brightness()
        br_box.set_margin_bottom(8)
        br_box.set_margin_start(8)
        br_box.set_margin_end(8)
        disp_card.append(br_box)
        root.append(disp_card)

        aud_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        aud_card.add_css_class("card")
        aud_inner = self._build_audio_panel()
        aud_inner.set_margin_top(8)
        aud_inner.set_margin_bottom(8)
        aud_inner.set_margin_start(10)
        aud_inner.set_margin_end(10)
        aud_card.append(aud_inner)
        root.append(aud_card)

        btn_cc_clean = Gtk.Button(label="🧹 Clean RAM & System Cache" if en else "🧹 Очистить кэш ОЗУ и системы")
        btn_cc_clean.connect("clicked", self._on_clean_clicked)
        root.append(btn_cc_clean)

        pop.set_child(root)
        btn.set_popover(pop)
        return btn

    def _build_settings_btn(self) -> Gtk.MenuButton:
        prefs = self._load_ui_prefs()
        dark = bool(prefs.get("dark", True))
        opacity = float(prefs.get("opacity", 0.90))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(16)
        box.set_margin_end(16)
        box.set_size_request(240, -1)

        theme_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        theme_lbl = Gtk.Label(label=tr("Тёмная тема"), xalign=0.0, hexpand=True)
        self._sw_dark = Gtk.Switch(active=dark, valign=Gtk.Align.CENTER)
        self._sw_dark.connect("state-set", self._on_dark_toggled)
        theme_row.append(theme_lbl)
        theme_row.append(self._sw_dark)
        box.append(theme_row)

        box.append(Gtk.Separator())
        lang_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lang_row.append(Gtk.Label(label="Language / Язык", xalign=0.0, hexpand=True))
        dd_lang = Gtk.DropDown.new_from_strings(["English", "Русский"])
        dd_lang.set_selected(1 if get_lang() == "ru" else 0)
        def _on_lang_changed(dd, _pspec):
            new_l = "ru" if dd.get_selected() == 1 else "en"
            if new_l != get_lang():
                set_lang(new_l)
                import sys
                self.close()
                GLib.timeout_add(150, lambda: os.execv(sys.executable, [sys.executable, "-m", "reimsbuntu_gui"]))
        dd_lang.connect("notify::selected", _on_lang_changed)
        lang_row.append(dd_lang)
        box.append(lang_row)

        box.append(Gtk.Separator())

        pop = Gtk.Popover(child=box)
        pop.set_has_arrow(False)
        btn = Gtk.MenuButton(icon_name="emblem-system-symbolic", popover=pop, tooltip_text=tr("Настройки внешнего вида"))
        return btn

    def _on_hud_toggled(self, _sw: Gtk.Switch, state: bool) -> bool:
        if state:
            subprocess.Popen(["bash", "-c", "pkill -f '/usr/local/bin/[c]pu-hud' 2>/dev/null; setsid /usr/local/bin/cpu-hud >/dev/null 2>&1 &"])
            self._toasts.add_toast(Adw.Toast(title=tr("Угловой оверлей включён"), timeout=2))
        else:
            subprocess.Popen(["pkill", "-f", "/usr/local/bin/[c]pu-hud"])
            self._toasts.add_toast(Adw.Toast(title=tr("Угловой оверлей выключен"), timeout=2))
        return False

    def _on_dark_toggled(self, _sw: Gtk.Switch, state: bool) -> bool:
        sm = Adw.StyleManager.get_default()
        sm.set_color_scheme(Adw.ColorScheme.FORCE_DARK if state else Adw.ColorScheme.FORCE_LIGHT)
        self._save_ui_prefs(state, 1.0)
        return False

    def _on_hud_opacity_changed(self, scale: Gtk.Scale) -> None:
        val = scale.get_value()
        self._lbl_hud_opacity.set_text(f"{int(round(val * 100))}%")
        try:
            cfg_dir = os.path.expanduser("~/.config/reimsbuntu")
            os.makedirs(cfg_dir, exist_ok=True)
            open(f"{cfg_dir}/hud_opacity", "w").write(f"{val:.2f}")
        except Exception:
            pass

    def _on_opacity_changed(self, scale: Gtk.Scale) -> None:
        import builtins
        val = scale.get_value()
        self.set_opacity(1.0)
        if hasattr(builtins, "_apply_apple_theme"):
            builtins._apply_apple_theme(alpha=val)
        self._lbl_opacity.set_text(f"{int(round(val * 100))}%")
        self._save_ui_prefs(self._sw_dark.get_active(), val)

    def _on_close(self, _window) -> bool:
        """Drop pending timers: both would touch widgets after teardown."""
        for source in (self._brightness_source, self._resync_source):
            if source:
                GLib.source_remove(source)
        self._brightness_source = self._resync_source = 0
        self._curve_page.cancel_pending()
        return False                         

    def _build_banner(self, model: Model) -> Gtk.Box:
        box = Gtk.Box(); box.set_visible(False); self._banner_box = box; self._banner_icon = Gtk.Image(); self._banner_label = Gtk.Label(); self._banner_tone = None; return box
        """The banner box, kept so it can be re-stated without a restart: what
        it says depends on the EC, which can break and be fixed while the window
        is open."""
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.add_css_class("verbar")
        self._banner_box = box
        self._banner_icon = Gtk.Image()
        self._banner_label = Gtk.Label(xalign=0.0, wrap=True)
        box.append(self._banner_icon)
        box.append(self._banner_label)
        self._banner_tone = None
        self._update_banner()
        return box

    def _update_banner(self) -> None:
        state = banner_for(self._model, self._client.ec_status())
        if state.tone is not self._banner_tone:
            if self._banner_tone is not None:
                self._banner_box.remove_css_class(self._banner_tone.css_class)
            self._banner_box.add_css_class(state.tone.css_class)
            self._banner_tone = state.tone
        self._banner_icon.set_from_icon_name(state.icon)
        self._banner_label.set_label(state.text)

    def _build_hero(self) -> Gtk.Box:
        self._cpu_gauge = TempGauge("CPU")
        self._gpu_gauge = TempGauge("GPU")
        gauges = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
        gauges.append(self._cpu_gauge)
        gauges.append(self._gpu_gauge)

        self._pill = Gtk.Label(halign=Gtk.Align.START)
        self._pill.add_css_class("status-pill")

        self._cpu_rpm, self._cpu_duty, cpu_block = self._build_fan_block("CPU fan")
        self._gpu_rpm, self._gpu_duty, gpu_block = self._build_fan_block("GPU fan")

        fans = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24, homogeneous=True)
        fans.append(cpu_block)
        fans.append(gpu_block)

        self._hero_paused = False
        self._last_hero_telemetry = None

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        hero.set_margin_top(4)
        hero.set_margin_bottom(4)
        hero.append(gauges)
        hero.append(self._pill)
        hero.append(fans)

        self._hero_gauges = gauges
        self._hero_fans = fans
        self._show_waiting()
        return hero

    def _on_hero_pause_toggle(self, _btn) -> None:
        self._hero_paused = not self._hero_paused
        if self._hero_paused:
            self._btn_hero_pause.set_label(tr("▶ Старт"))
            self._btn_hero_pause.add_css_class("suggested-action")
            self._hero_gauges.set_opacity(0.5)
            self._hero_fans.set_opacity(0.5)
            self._toasts.add_toast(Adw.Toast(title=tr("Визуальный мониторинг CPU/GPU на паузе (кулеры работают штатно)"), timeout=2))
        else:
            self._btn_hero_pause.set_label(tr("⏸ Пауза"))
            self._btn_hero_pause.remove_css_class("suggested-action")
            self._hero_gauges.set_opacity(1.0)
            self._hero_fans.set_opacity(1.0)
            if self._last_hero_telemetry is not None:
                self._on_telemetry(self._last_hero_telemetry)
            self._toasts.add_toast(Adw.Toast(title="Визуальный мониторинг CPU/GPU возобновлён", timeout=2))

    def _build_fan_block(self, label: str) -> tuple[Gtk.Label, Gtk.Label, Gtk.Box]:
        eyebrow = Gtk.Label(label=label.upper(), xalign=0.0)
        eyebrow.add_css_class("eyebrow")

        rpm = Gtk.Label(xalign=0.0)
        rpm.add_css_class("rpm-value")
        unit = Gtk.Label(label="rpm", xalign=0.0)
        unit.add_css_class("metric-sub")
        rpm_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        rpm_line.set_valign(Gtk.Align.BASELINE)
        rpm_line.append(rpm)
        rpm_line.append(unit)

        duty = Gtk.Label(xalign=0.0)
        duty.add_css_class("metric-sub")

        block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        block.append(eyebrow)
        block.append(rpm_line)
        block.append(duty)
        return rpm, duty, block

    def _build_profiles(self) -> Gtk.Box:
        self._now_label = Gtk.Label(xalign=1.0, hexpand=True,
                                    halign=Gtk.Align.END)
        self._now_label.add_css_class("metric-sub")
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header.append(_section_title(tr("Fan profile")))
        header.append(self._now_label)

        row = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
        self._profile_buttons: dict[str, Gtk.ToggleButton] = {}
        group: Gtk.ToggleButton | None = None
        for p_idx, profile in enumerate(profiles.SELECTABLE):
            button = Gtk.ToggleButton()
            button.add_css_class("profile-btn")
            if profile.is_firmware:

                button.add_css_class("firmware")
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            name = Gtk.Label(label=profile.label)
            name.add_css_class("profile-name")
            subtitle = Gtk.Label(label=profile.subtitle)
            subtitle.add_css_class("profile-sub")
            inner.append(name)
            inner.append(subtitle)
            button.set_child(inner)
            button.set_tooltip_text(f"{profile.label} — {profile.subtitle}")
            if group is None:
                group = button
            else:
                button.set_group(group)
            button.connect("toggled", self._on_profile_toggled, profile.id)
            row.attach(button, p_idx % 2, p_idx // 2, 1, 1)
            self._profile_buttons[profile.id] = button
            self._controls.append(button)

        self._custom_button = Gtk.Button()
        self._custom_button.add_css_class("profile-btn")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        name = Gtk.Label(label="Custom…")
        name.add_css_class("profile-name")
        subtitle = Gtk.Label(label="edit curve")
        subtitle.add_css_class("profile-sub")
        inner.append(name)
        inner.append(subtitle)
        self._custom_button.set_child(inner)
        self._custom_button.set_tooltip_text("Draw your own temperature curve")
        self._custom_button.connect("clicked", self._on_custom_clicked)
        c_idx = len(profiles.SELECTABLE)
        row.attach(self._custom_button, c_idx % 2, c_idx // 2, 1, 1)
        self._controls.append(self._custom_button)

        escape = Gtk.Label(
            label="Firmware hands the fans back to the laptop — always one click away.",
            xalign=0.0, wrap=True)
        escape.add_css_class("metric-sub")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.append(header)
        box.append(row)
        box.append(escape)
        return box

    def _build_turbo(self) -> Gtk.Box:
        self._turbo_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self._turbo_switch.set_tooltip_text(
            "Let the CPU run faster than its base speed for short bursts")
        self._turbo_switch.connect("notify::active", self._on_turbo_toggled)

        title = _section_title("CPU turbo boost")
        title.set_hexpand(True)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header.append(title)
        header.append(self._turbo_switch)
        hint = Gtk.Label(
            label="Off keeps the CPU at its base speed: cooler and quieter, "
                  "but slower in short bursts. Your system's power mode can "
                  "change this too.",
            xalign=0.0, wrap=True)
        hint.add_css_class("metric-sub")
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        section.append(header)
        section.append(hint)

        self._turbo_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                                  spacing=16)
        self._turbo_box.append(section)
        self._turbo_box.append(Gtk.Separator())
        self._turbo_box.set_visible(False)                                   
        return self._turbo_box

    def _build_keyboard(self) -> Gtk.Box:
        self._switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self._switch.set_tooltip_text("Turn the keyboard backlight on or off")
        self._switch.connect("notify::active", self._on_switch_toggled)
        self._controls.append(self._switch)

        self._colour_label = Gtk.Label(xalign=1.0, hexpand=True,
                                       halign=Gtk.Align.END)
        self._colour_label.add_css_class("metric-sub")

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        kbd_toggle_slot = Gtk.Box()
        header.append(kbd_toggle_slot)
        header.append(self._colour_label)
        header.append(self._switch)

        swatch_row = Gtk.Grid(column_spacing=8, row_spacing=8)
        self._swatches: list[tuple[Gtk.Button, palette.RGB]] = []
        for s_idx, (name, rgb) in enumerate(palette.SWATCHES):
            button = self._build_swatch(name, rgb)
            swatch_row.attach(button, s_idx % 5, s_idx // 5, 1, 1)
            self._swatches.append((button, rgb))
            self._controls.append(button)

        self._color_button = Gtk.ColorDialogButton(
            dialog=Gtk.ColorDialog(title="Keyboard colour", with_alpha=False),
            valign=Gtk.Align.CENTER)
        self._color_button.set_tooltip_text("Pick any colour")
        self._color_button.connect("notify::rgba", self._on_custom_colour)
        self._controls.append(self._color_button)
        swatch_row.attach(self._color_button, len(palette.SWATCHES) % 5, len(palette.SWATCHES) // 5, 1, 1)

        brightness_label = Gtk.Label(label=tr("Brightness"), xalign=0.0)
        brightness_label.add_css_class("row-label")
        self._brightness = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, 100, 5)

        self._brightness.set_draw_value(False)
        self._brightness.set_value_pos(Gtk.PositionType.RIGHT)
        self._brightness.set_hexpand(True)
        self._brightness.connect("value-changed", self._on_brightness_changed)
        self._controls.append(self._brightness)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                       hexpand=True, valign=Gtk.Align.CENTER)
        left.append(swatch_row)
        left.append(brightness_label)
        left.append(self._brightness)

        self._preview = KeyboardPreview()

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        body.append(left)
        body.append(self._preview)
        kbd_toggle_slot.append(self._make_collapsible_header("keyboard_light", tr("Keyboard light"), body, [self._colour_label, self._switch]))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(header)
        box.append(body)
        return box

    def _build_swatch(self, name: str, rgb: palette.RGB) -> Gtk.Button:
        """A button that paints itself in the exact colour it will send, so the
        swatch is a truthful sample rather than a themed approximation."""
        area = Gtk.DrawingArea()
        area.set_content_width(26)
        area.set_content_height(26)
        area.set_draw_func(self._draw_swatch, rgb)

        button = Gtk.Button(child=area)
        button.add_css_class("swatch")
        button.set_tooltip_text(name)

        button.update_property([Gtk.AccessibleProperty.LABEL], [name])
        button.connect("clicked", self._on_swatch_clicked, rgb)
        return button

    @staticmethod
    def _draw_swatch(_area, cr, width, height, rgb) -> None:
        r, g, b = (c / 255 for c in rgb)
        cr.set_source_rgb(r, g, b)
        cr.arc(width / 2, height / 2, min(width, height) / 2 - 1, 0, math.tau)
        cr.fill()

    def _on_profile_toggled(self, button: Gtk.ToggleButton, profile_id: str) -> None:
        if self._syncing or not button.get_active():
            return
        self._client.set_profile(profile_id)

    def _on_custom_clicked(self, _button) -> None:
        self._curve_page.sync_from_daemon()
        self._nav.push_by_tag("curve")

    def _on_turbo_toggled(self, switch: Gtk.Switch, _param) -> None:
        if self._syncing:
            return
        self._client.set_turbo_boost(switch.get_active())

    def _on_switch_toggled(self, switch: Gtk.Switch, _param) -> None:
        if self._syncing:
            return
        self._client.set_keyboard_enabled(switch.get_active())
        self._echo_preview()

    def _on_swatch_clicked(self, _button, rgb: palette.RGB) -> None:
        if self._syncing:
            return
        self._apply_colour(rgb)

    def _on_custom_colour(self, button: Gtk.ColorDialogButton, _param) -> None:
        if self._syncing:
            return
        self._apply_colour(_rgb_from_rgba(button.get_rgba()))

    def _apply_colour(self, rgb: palette.RGB) -> None:
        self._client.set_keyboard_color(*rgb)

        was_syncing, self._syncing = self._syncing, True
        try:
            self._switch.set_active(True)
        finally:
            self._syncing = was_syncing

        self._select_swatch(rgb)
        self._echo_preview(rgb)

    def _on_brightness_changed(self, scale: Gtk.Scale) -> None:
        if self._syncing:
            return

        self._pending_brightness = int(scale.get_value())
        self._echo_preview()                                      
        if self._brightness_source:
            GLib.source_remove(self._brightness_source)
        self._brightness_source = GLib.timeout_add(
            _BRIGHTNESS_DEBOUNCE_MS, self._send_brightness)

    def _send_brightness(self) -> bool:
        self._brightness_source = 0
        pending, self._pending_brightness = self._pending_brightness, None
        if pending is not None:
            self._client.set_keyboard_brightness(pending)
        return GLib.SOURCE_REMOVE

    def _sync_from_daemon(self) -> None:
        """Pull the authoritative state back out of the daemon's properties."""
        self._syncing = True
        try:

            self._update_banner()
            profile = self._client.active_profile() or self._last_profile
            if profile:
                self._last_profile = profile
                shown = GLib.markup_escape_text(profiles.display_name(profile))
                self._now_label.set_markup(f"Now: <b>{shown}</b>")
                target = self._profile_buttons.get(profile)
                if target is not None:
                    target.set_active(True)                               
                else:

                    for button in self._profile_buttons.values():
                        button.set_active(False)

                if profile == profiles.CUSTOM:
                    self._custom_button.add_css_class("chosen")
                else:
                    self._custom_button.remove_css_class("chosen")
            self._curve_page.sync_from_daemon()
            self._update_turbo()
            keyboard = self._client.keyboard_state()
            if keyboard:
                self._switch.set_active(keyboard.enabled)
                if self._brightness_source == 0:

                    self._brightness.set_value(keyboard.brightness_pct)
                    self._brightness.set_draw_value(True)                  
                self._select_swatch(keyboard.rgb)
                self._preview.update(keyboard.rgb, enabled=keyboard.enabled,
                                     brightness_pct=keyboard.brightness_pct)
        finally:
            self._syncing = False

    def _select_swatch(self, rgb: palette.RGB) -> None:
        match = palette.name_for(rgb)
        self._colour_label.set_text(match or "Custom colour")
        for button, value in self._swatches:
            chosen = bool(match) and value == tuple(rgb)
            if chosen:
                button.add_css_class("selected")
            else:
                button.remove_css_class("selected")

            button.update_state([Gtk.AccessibleState.PRESSED], [int(
                Gtk.AccessibleTristate.TRUE if chosen else Gtk.AccessibleTristate.FALSE)])
        was_syncing = self._syncing
        self._syncing = True                                            
        try:
            colour = Gdk.RGBA()
            colour.red, colour.green, colour.blue = (c / 255 for c in rgb)
            colour.alpha = 1.0
            self._color_button.set_rgba(colour)
        finally:
            self._syncing = was_syncing

    def _echo_preview(self, rgb: palette.RGB | None = None) -> None:
        """Repaint the preview from what the widgets currently show."""
        if rgb is None:
            rgb = _rgb_from_rgba(self._color_button.get_rgba())
        self._preview.update(rgb, enabled=self._switch.get_active(),
                             brightness_pct=int(self._brightness.get_value()))

    def _on_telemetry(self, t: Telemetry) -> None:
        try:
            open("/tmp/reimsbuntu_telem.json", "w").write(f'{{"cpu_rpm":{t.fan1_rpm},"gpu_rpm":{t.fan2_rpm},"cpu_duty":{t.fan1_duty_pct},"gpu_duty":{t.fan2_duty_pct}}}')
        except Exception:
            pass
        self._last_hero_telemetry = t
        self._curve_page.on_telemetry(t)
        if getattr(self, "_hero_paused", False):
            return
        self._cpu_gauge.set_temp(t.cpu_temp)
        self._gpu_gauge.set_temp(t.gpu_temp)
        text, band = temperature.summary(t.cpu_temp, t.gpu_temp)
        self._set_pill(text, band.value)                               
        self._cpu_rpm.set_text(_rpm(t.fan1_rpm))
        self._gpu_rpm.set_text(_rpm(t.fan2_rpm))
        self._cpu_duty.set_text(f"{t.fan1_duty_pct}% duty")
        self._gpu_duty.set_text(f"{t.fan2_duty_pct}% duty")

    def _on_availability(self, available: bool) -> None:
        if not available:
            self._show_waiting()
        self._update_sensitivity()

    def _controls_usable(self) -> bool:
        """Controls work via gigactl daemon OR universal hw_backend (sysfs/hwmon/intel_pstate)."""
        hw = hw_backend.detect_hardware()
        has_hw = bool(hw.get("fan_backend") or hw.get("has_rapl") or hw_backend.has_turbo_support())
        supported = (self._model.support is not Support.UNSUPPORTED) or has_hw
        return supported and (self._client.available or has_hw)

    def _update_sensitivity(self) -> None:
        usable = self._controls_usable()
        for widget in self._controls:
            widget.set_sensitive(usable)
        self._curve_page.set_controls_sensitive(usable)
        self._update_turbo()

    def _update_turbo(self) -> None:
        return
        """Show, lock and set the turbo row from the daemon's live state. Moving
        the switch fires the same signal a click does, hence the guard."""
        state = turbo.row(self._client.turbo_state(), self._controls_usable())
        self._turbo_box.set_visible(state.visible)
        self._turbo_switch.set_sensitive(state.sensitive)
        syncing, self._syncing = self._syncing, True
        try:
            self._turbo_switch.set_active(state.active)
        finally:
            self._syncing = syncing

    def show_error(self, message: str) -> None:
        """A refused or rejected write surfaces inline, never silently — and the
        controls snap back, so a failed click never leaves a button claiming
        something the daemon did not do. Public because the app routes
        tray-originated failures here too when the window is on screen."""

        self._toasts.add_toast(Adw.Toast(title=message, timeout=0))

        if self._resync_source == 0:
            self._resync_source = GLib.idle_add(self._resync)


    def _position_tray_win(self) -> bool:
        try:
            if not hasattr(self, "_tray_win") or not self._tray_win.get_visible():
                return False
            disp = Gdk.Display.get_default()
            mon = disp.get_monitors().get_item(0) if disp else None
            geo = mon.get_geometry() if mon else None
            sw = geo.width if geo else 1920
            sh = geo.height if geo else 1080
            w = max(240, self._tray_win.get_width() or self._br_tray.get_allocated_width() or 320)
            h = max(36, self._tray_win.get_height() or self._br_tray.get_allocated_height() or 42)
            tx = max(0, sw - w)
            ty = max(0, sh - h)
            subprocess.Popen(
                ["wmctrl", "-r", "ReimsbuntuTray", "-e", f"0,{tx},{ty},-1,-1"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            subprocess.Popen(
                ["wmctrl", "-r", "ReimsbuntuTray", "-b", "add,above,sticky"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            if hasattr(self, "_pwr_win") and self._pwr_win.get_visible():
                ph = max(34, self._pwr_win.get_height() or 38)
                py = max(0, sh - ph)
                subprocess.Popen(
                    ["wmctrl", "-r", "ReimsbuntuPowerDock", "-e", f"0,0,{py},-1,-1"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                subprocess.Popen(
                    ["wmctrl", "-r", "ReimsbuntuPowerDock", "-b", "add,above,sticky"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
        except Exception:
            pass
        return True

    def _build_bottom_right_tray(self) -> None:
        self._br_win_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self._br_last_win_sig = None
        self._br_last_stat_sig = None
        self._refresh_br_tray()
        GLib.timeout_add(1500, self._refresh_br_tray)
        return

    def _disabled_legacy_bottom_tray(self) -> None:
        self._tray_win = Gtk.Window(
            application=self.get_application(),
            title="ReimsbuntuTray",
            decorated=False,
            resizable=False,
            focusable=False
        )
        self._tray_win.add_css_class("reims-tray-win")
        self._br_tray = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._br_tray.add_css_class("reims-tray-pill")

        tray_css = Gtk.CssProvider()
        tray_css.load_from_data(b"""
        window.reims-tray-win {
            background-color: transparent;
            box-shadow: none;
        }
        .reims-tray-pill {
            background-color: alpha(@window_bg_color, 0.95);
            border: 1px solid alpha(@window_fg_color, 0.16);
            border-right: none;
            border-bottom: none;
            border-radius: 14px 0px 0px 0px;
            padding: 2px 0px 2px 6px;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.18);
        }
        .reims-desk-strip {
            min-width: 6px;
            margin: 0px 0px 0px 4px;
            border-left: 1px solid alpha(@window_fg_color, 0.16);
            background-color: alpha(@window_fg_color, 0.04);
        }
        .reims-desk-strip:hover {
            background-color: rgba(53, 132, 228, 0.30);
            border-left-color: rgba(53, 132, 228, 0.75);
        }
        .reims-accent-ico { opacity: 0.88; }
        .reims-tray-sep {
            background-color: alpha(@window_fg_color, 0.18);
            min-width: 1px;
            margin: 5px 4px;
        }
        """)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), tray_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self._br_win_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self._br_tray.append(self._br_win_box)

        sep_t = Gtk.Box()
        sep_t.add_css_class("reims-tray-sep")
        self._br_tray.append(sep_t)

        self._br_stat_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self._br_tray.append(self._br_stat_box)

        self._br_btn_lang = Gtk.Button(label="EN", tooltip_text=("Язык ввода (Alt+Shift)" if get_lang() == "ru" else "Input language (Alt+Shift)"))
        self._br_btn_lang.add_css_class("flat")
        self._br_btn_lang.connect("clicked", lambda _b: subprocess.Popen(["bash", "-c", "xkblayout-state set +1 2>/dev/null || xdotool key Alt_L+Shift_L 2>/dev/null || true"]))
        self._br_tray.append(self._br_btn_lang)

        self._br_btn_desk = Gtk.Box()
        self._br_btn_desk.set_tooltip_text("Свернуть / вернуть все окна (Show Desktop)" if get_lang() == "ru" else "Minimize / restore all windows (Show Desktop)")
        self._br_btn_desk.add_css_class("reims-desk-strip")
        g_desk = Gtk.GestureClick()
        g_desk.connect("released", lambda _g, _n, _x, _y: self._toggle_show_desktop_tray())
        self._br_btn_desk.add_controller(g_desk)
        self._br_tray.append(self._br_btn_desk)

        self._br_last_win_sig = None
        self._br_last_stat_sig = None
        self._tray_win.set_child(self._br_tray)
        self._tray_win.present()
        self._refresh_br_tray()
        GLib.idle_add(self._position_tray_win)
        GLib.timeout_add(1500, self._refresh_br_tray)

    def _toggle_show_desktop_tray(self) -> None:
        try:
            out = subprocess.check_output(["wmctrl", "-lx"], stderr=subprocess.DEVNULL, timeout=0.4).decode("utf-8", "ignore")
            app_wids = []
            for line in out.splitlines():
                parts = line.split(None, 4)
                if len(parts) >= 5:
                    wid, wclass, title = parts[0], parts[2].lower(), parts[4].strip()
                    if any(k in wclass for k in ("reimsbuntu-gui", "reimsbuntu-tray", "cpu-hud")) or title in ("Reimsbuntu", "ReimsbuntuTray", "Desktop"):
                        continue
                    app_wids.append(wid)
            hidden = getattr(self, "_tray_hidden_wids", [])
            if app_wids and not hidden:
                for w in app_wids:
                    subprocess.Popen(["xdotool", "windowminimize", w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._tray_hidden_wids = app_wids
            else:
                for w in (hidden or app_wids):
                    subprocess.Popen(["wmctrl", "-i", "-a", w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._tray_hidden_wids = []
        except Exception:
            pass

    def _br_app_symbolic(self, text: str) -> tuple[str, str]:
        t = text.lower()
        if "chrom" in t or "browser" in t: return "web-browser-symbolic", "Browser"
        if "terminal" in t or "bash" in t or "cmd" in t: return "utilities-terminal-symbolic", "Terminal"
        if "reimsbuntu-finder" in t or "finder" in t: return "system-file-manager-symbolic", "Finder"
        if "nautilus" in t or "explorer" in t or "files" in t: return "system-file-manager-symbolic", "Files"
        if "qemu" in t or "macos" in t: return "computer-apple-ipad-symbolic", "macOS VM"
        if "deskflow" in t: return "input-mouse-symbolic", "Deskflow"
        if "time" in t or "дата" in t: return "preferences-system-time-symbolic", "Date & Time"
        if "update" in t or "обновл" in t: return "software-update-available-symbolic", "Update"
        if "netcenter" in t or "подключ" in t: return "network-wireless-symbolic", "Connections"
        return "application-x-executable-symbolic", text.strip()[:16] or "Window"

    def _build_active_app_popover(self) -> Gtk.Popover:
        en = get_lang() == "en"
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)

        actions = [
            ("view-pin-symbolic", "Always on Top" if en else "Поверх всех окон", "top"),
            ("view-fullscreen-symbolic", "Toggle Fullscreen" if en else "На весь экран", "full"),
            ("window-minimize-symbolic", "Minimize Window" if en else "Свернуть окно", "min"),
            ("window-close-symbolic", "Close Window" if en else "Закрыть окно", "close"),
        ]
        for icon_name, label_txt, act in actions:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            img = Gtk.Image.new_from_icon_name(icon_name)
            img.set_pixel_size(15)
            lbl = Gtk.Label(label=label_txt, xalign=0.0, hexpand=True)
            row.append(img)
            row.append(lbl)
            b = Gtk.Button(child=row)
            b.add_css_class("flat")
            if act == "close":
                b.add_css_class("destructive-action")
            b.connect("clicked", lambda _btn, a=act, p_ref=pop: self._run_active_win_action(a, p_ref))
            box.append(b)
        pop.set_child(box)
        return pop

    def _run_active_win_action(self, act: str, pop: Gtk.Popover) -> None:
        pop.popdown()
        wid = getattr(self, "_active_win_id", None)
        if not wid:
            return
        if act == "top":
            subprocess.Popen(["wmctrl", "-i", "-r", wid, "-b", "toggle,above"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif act == "full":
            subprocess.Popen(["wmctrl", "-i", "-r", wid, "-b", "toggle,fullscreen"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif act == "min":
            subprocess.Popen(["xdotool", "windowminimize", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif act == "close":
            subprocess.Popen(["wmctrl", "-i", "-c", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _refresh_active_app_bar(self) -> bool:
        try:
            out = subprocess.check_output(["xprop", "-root", "_NET_ACTIVE_WINDOW"], stderr=subprocess.DEVNULL, timeout=0.3).decode("utf-8", "ignore")
            m = re.search(r"0x[0-9a-fA-F]+", out)
            wid = m.group(0) if m else ""
            if wid and wid != "0x0":
                wlist = subprocess.check_output(["wmctrl", "-lx"], stderr=subprocess.DEVNULL, timeout=0.3).decode("utf-8", "ignore")
                target_hex = int(wid, 16)
                for line in wlist.splitlines():
                    parts = line.split(None, 4)
                    if len(parts) >= 5 and int(parts[0], 16) == target_hex:
                        wclass, title = parts[2].lower(), parts[4].strip()
                        if any(k in wclass for k in ("reimsbuntu-gui", "reimsbuntu-tray", "cpu-hud")) or title in ("Reimsbuntu", "ReimsbuntuTray"):
                            self._active_win_id = None
                            self._active_app_icon.set_from_icon_name("computer-symbolic")
                            self._active_app_lbl.set_text("Reimsbuntu")
                        else:
                            self._active_win_id = parts[0]
                            ico_name, name = self._br_app_symbolic(f"{wclass} {title}")
                            self._active_app_icon.set_from_icon_name(ico_name)
                            self._active_app_lbl.set_text(name)
                        break
        except Exception:
            pass
        return True

    def _br_get_lang(self) -> str:
        try:
            out = subprocess.check_output(["xset", "-q"], stderr=subprocess.DEVNULL, timeout=0.3).decode()
            for line in out.splitlines():
                if "LED mask:" in line:
                    mask = int(line.split("LED mask:")[1].strip().split()[0], 16)
                    return "RU" if (mask & 0x00001000) else "EN"
        except Exception:
            pass
        return "EN"

    def _br_app_icon(self, text: str):
        return self._br_app_symbolic(text)

    def _refresh_br_tray(self) -> bool:
        try:
            df_active = subprocess.call(["pgrep", "-f", "[d]eskflow"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
            import datetime as _dt, time as _tm
            _tm.tzset()
            ru = get_lang() == "ru"
            self._br_btn_lang.set_label(self._br_get_lang())

            # Открытые окна
            groups = {}
            try:
                out = subprocess.check_output(["wmctrl", "-lx"], stderr=subprocess.DEVNULL, timeout=0.3).decode()
                for line in out.splitlines():
                    parts = line.split(None, 4)
                    if len(parts) >= 5:
                        wid, wclass, title = parts[0], parts[2].lower(), parts[4]
                        if not title.strip() or any(k in wclass for k in ("reimsbuntu-gui", "reimsbuntu-tray", "cpu-hud", "xdg-desktop-portal", "polkit", "ibus", "xfce4-notifyd")) or title.strip() in ("Reimsbuntu", "ReimsbuntuTray", "Desktop"):
                            continue
                        ico, name = self._br_app_icon(f"{wclass} {title}")
                        groups.setdefault((ico, name), []).append(wid)
            except Exception:
                pass

            win_sig = (df_active,) + tuple((k[0], len(v), v[-1]) for k, v in groups.items())
            if hasattr(self, "_tahoe_dock"):
                dock_groups = {name: [(w, name) for w in wids] for (_ico, name), wids in groups.items()}
                self._tahoe_dock.update_running_windows(dock_groups)
            if win_sig != self._br_last_win_sig:
                self._br_last_win_sig = win_sig
                GLib.idle_add(self._position_tray_win)
                ch = self._br_win_box.get_first_child()
                while ch:
                    nxt = ch.get_next_sibling()
                    self._br_win_box.remove(ch)
                    ch = nxt
                if df_active:
                    img_df = Gtk.Image.new_from_icon_name("input-mouse-symbolic")
                    img_df.set_pixel_size(15)
                    b_df = Gtk.Button(child=img_df, tooltip_text=tr("Deskflow активен (нажать чтобы открыть окно)"))
                    b_df.add_css_class("flat")
                    b_df.connect("clicked", lambda _b: subprocess.Popen(["bash", "-c", "setsid deskflow >/dev/null 2>&1 & sleep 0.2 && wmctrl -a Deskflow 2>/dev/null || true"]))
                    self._br_win_box.append(b_df)
                if not hasattr(self, "_br_win_cycle"):
                    self._br_win_cycle = {}
                for (ico, name), wids in list(groups.items())[:6]:
                    img_w = Gtk.Image.new_from_icon_name(ico)
                    img_w.set_pixel_size(15)
                    b = Gtk.Button(child=img_w, tooltip_text=f"{name} ({len(wids)})" if len(wids) > 1 else name)
                    b.add_css_class("flat")
                    def _on_tray_win_click(_x, wl=list(wids), key=name):
                        idx = self._br_win_cycle.get(key, 0) % len(wl)
                        self._br_win_cycle[key] = idx + 1
                        w = wl[idx]
                        subprocess.Popen(["bash", "-c", f"wmctrl -r Chromium -b remove,above 2>/dev/null; wmctrl -i -r {w} -b remove,hidden,below; wmctrl -i -a {w}; xdotool windowraise {w} windowfocus {w} 2>/dev/null || true"])
                    b.connect("clicked", _on_tray_win_click)
                    self._br_win_box.append(b)

            # Индикаторы статуса: HUD, Сеть (векторная иконка), Батарея (векторная иконка + %), Часы
            pills = []

            net_ico, net_tip = "network-offline-symbolic", ("Нет подключения к сети" if ru else "No network connection")
            try:
                rt = subprocess.check_output(["ip", "-4", "route", "show", "default"], stderr=subprocess.DEVNULL, timeout=0.5).decode()
                m = re.search(r"\bdev\s+(\S+)", rt)
                if m:
                    iface = m.group(1)
                    if os.path.exists(f"/sys/class/net/{iface}/wireless"):
                        net_ico = "network-wireless-signal-excellent-symbolic"
                        net_tip = f"Wi-Fi ({iface})"
                    else:
                        net_ico = "network-wired-symbolic"
                        net_tip = f"Ethernet ({iface})"
            except Exception:
                pass
            pills.append(("", net_ico, net_tip, "/usr/local/bin/reimsbuntu-netcenter --wifi &", ""))

            bat_raw = self._lbl_sys_clock.get_text().strip()
            if bat_raw:
                pct_m = re.search(r"(\d+%)", bat_raw)
                pct_s = pct_m.group(1) if pct_m else bat_raw
                charging = ("⚡" in bat_raw) or ("+" in bat_raw)
                bat_ico = "battery-level-90-charging-symbolic" if charging else "battery-level-90-symbolic"
                bat_tip = "Статус батареи и питания" if ru else "Battery & AC power status"
                pills.append((pct_s, bat_ico, bat_tip, "", ""))

            _now = _dt.datetime.now()
            _months_ru = ("янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")
            _months_en = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
            _m_str = (_months_ru if ru else _months_en)[_now.month - 1]
            _dt_lbl = f"{_now.day} {_m_str} · {_now.strftime('%H:%M')}"
            clk_tip = _now.strftime("%A, %d %B %Y") + (" — Нажмите для настройки времени" if ru else " — Click to configure Date & Time")
            pills.append((_dt_lbl, "", clk_tip, "/usr/local/bin/reimsbuntu-time &", ""))

            stat_sig = tuple((p[0], p[1], p[4]) for p in pills)
            if stat_sig != self._br_last_stat_sig:
                self._br_last_stat_sig = stat_sig
                ch = self._br_stat_box.get_first_child()
                while ch:
                    nxt = ch.get_next_sibling()
                    self._br_stat_box.remove(ch)
                    ch = nxt
                for lbl, ico_name, tip, cmd, css_cls in pills:
                    if ico_name and lbl:
                        hb_p = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
                        im_p = Gtk.Image.new_from_icon_name(ico_name)
                        im_p.set_pixel_size(14)
                        lb_p = Gtk.Label(label=lbl)
                        lb_p.add_css_class("numeric")
                        hb_p.append(im_p)
                        hb_p.append(lb_p)
                        b = Gtk.Button(child=hb_p, tooltip_text=tip)
                    elif ico_name:
                        im_p = Gtk.Image.new_from_icon_name(ico_name)
                        im_p.set_pixel_size(15)
                        b = Gtk.Button(child=im_p, tooltip_text=tip)
                    else:
                        b = Gtk.Button(label=lbl, tooltip_text=tip)
                    b.add_css_class("flat")
                    if css_cls:
                        b.add_css_class(css_cls)
                    if cmd:
                        b.connect("clicked", lambda _x, c=cmd: subprocess.Popen(["bash", "-c", c]))
                    self._br_stat_box.append(b)
        except Exception:
            pass
        return True

    def _resync(self) -> bool:
        self._resync_source = 0
        self._sync_from_daemon()
        GLib.timeout_add(1200, self._open_reims_cli_first_boot)
        return GLib.SOURCE_REMOVE

    def _show_waiting(self) -> None:
        self._cpu_gauge.set_temp(None)
        self._gpu_gauge.set_temp(None)
        hw = hw_backend.detect_hardware(); self._set_pill(f"{hw['cpu_model'][:36]} · Native Kernel Mode", "ok")
        for lbl in (self._cpu_rpm, self._gpu_rpm):
            lbl.set_text("—")
        for lbl in (self._cpu_duty, self._gpu_duty):
            lbl.set_text("")

    def _set_pill(self, text: str, band_css: str | None) -> None:
        self._pill.set_text(text)
        for b in temperature.Band:
            self._pill.remove_css_class(b.value)
        if band_css:
            self._pill.add_css_class(band_css)
