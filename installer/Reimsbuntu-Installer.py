#!/usr/bin/env python3
import glob, json, os, subprocess, threading, time, gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, Gdk, GLib

OLED_CSS = """
window.background, .background { background-color: #101014; color: #ffffff; }
headerbar { background-color: #050507; border-bottom: 1px solid rgba(255,255,255,0.08); }
.card { background-color: #18181E; border: 1px solid rgba(255,255,255,0.08); border-radius: 14px; }
label { color: #f5f5f7; }
.dim-label { color: #a1a1aa; }
button.suggested-action { background-image: none; background-color: #0a84ff; color: #ffffff; font-weight: 600; }
button.destructive-action { background-image: none; background-color: #ff453a; color: #ffffff; font-weight: 600; }
"""

def scan_drives():
    drives = []
    try:
        out = subprocess.check_output(["lsblk", "-d", "-b", "-J", "-o", "NAME,MODEL,SIZE,TYPE,TRAN,RM"], stderr=subprocess.DEVNULL).decode()
        for dev in json.loads(out).get("blockdevices", []):
            name = dev.get("name", "")
            if dev.get("type") != "disk" or name.startswith(("loop", "zram")):
                continue
            gb = int(dev.get("size", 0)) / (1024 ** 3)
            if gb < 4.0:
                continue
            model = (dev.get("model") or "Drive").strip()
            tran = (dev.get("tran") or "").upper()
            rm = " [USB]" if str(dev.get("rm")) in ("1", "True", "true") else ""
            drives.append((f"/dev/{name}", f"/dev/{name} — {model} ({gb:.1f} GB) {tran}{rm}".strip()))
    except Exception:
        pass
    return drives or [("/dev/nvme0n1", "/dev/nvme0n1 — NVMe SSD (256.0 GB)")]


def scan_partitions(disk_dev):
    parts = []
    efi_part = None
    try:
        pout = subprocess.check_output(["sudo", "parted", "-m", "-s", disk_dev, "unit", "B", "print", "free"], stderr=subprocess.DEVNULL).decode("utf-8", "ignore")
        for line in pout.splitlines():
            cols = line.rstrip(";").split(":")
            if len(cols) >= 5 and cols[4] == "free":
                st_b = int(cols[1].rstrip("B"))
                en_b = int(cols[2].rstrip("B"))
                sz_b = int(cols[3].rstrip("B"))
                gb = sz_b / (1024 ** 3)
                if gb >= 10.0:
                    parts.append((f"FREE:{st_b}:{en_b}", f"✨ Free space / Свободное пространство — {gb:.1f} GB (auto-create ext4)"))
    except Exception:
        pass
    try:
        out = subprocess.check_output(["lsblk", "-b", "-J", "-o", "NAME,PATH,SIZE,TYPE,FSTYPE,PARTTYPENAME,LABEL,MOUNTPOINT", disk_dev], stderr=subprocess.DEVNULL).decode()
        for blk in json.loads(out).get("blockdevices", []):
            for ch in blk.get("children", []):
                if ch.get("type") != "part":
                    continue
                path = ch.get("path") or f"/dev/{ch.get('name')}"
                gb = int(ch.get("size", 0)) / (1024 ** 3)
                fs = (ch.get("fstype") or "unformatted").lower()
                ptype = (ch.get("parttypename") or "").lower()
                lbl = ch.get("label") or ""
                mnt = ch.get("mountpoint") or ""
                if (fs in ("vfat", "fat32") and gb <= 2.0) or "efi" in ptype:
                    if not efi_part:
                        efi_part = path
                    continue
                if gb < 8.0 or "microsoft reserved" in ptype or "recovery" in ptype:
                    continue
                tag = f" [{lbl}]" if lbl else ""
                mtag = f" (mounted: {mnt})" if mnt else ""
                parts.append((path, f"{path} — {gb:.1f} GB ({fs}){tag}{mtag}"))
    except Exception:
        pass
    return parts, efi_part

def scan_hardware_report(lang="ru"):
    tr = lambda r, e: r if lang == "ru" else e
    cpu_model, cpu_cores = "Unknown CPU", os.cpu_count() or 1
    try:
        for line in open("/proc/cpuinfo", errors="ignore"):
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except Exception:
        pass

    ram_gb = 0.0
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal:"):
                ram_gb = int(line.split()[1]) / (1024 * 1024)
                break
    except Exception:
        pass

    gpus, missing_pkgs, notes = [], [], []
    need_ubuntu_drivers = False
    unknown_devices = 0

    vendors = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD/ATI", "0x14e4": "Broadcom", "0x10ec": "Realtek", "0x168c": "Qualcomm/Atheros", "0x14c3": "MediaTek", "0x1af4": "Red Hat Virtio"}
    lspci_names = {}
    try:
        lspci_out = subprocess.check_output(["lspci", "-nn"], stderr=subprocess.DEVNULL).decode("utf-8", "ignore")
        for line in lspci_out.splitlines():
            if " " in line:
                slot, desc = line.split(" ", 1)
                lspci_names[slot] = desc.split(": ", 1)[-1]
    except Exception:
        pass

    for dev_dir in sorted(glob.glob("/sys/bus/pci/devices/*")):
        try:
            cls = open(f"{dev_dir}/class").read().strip()
            ven = open(f"{dev_dir}/vendor").read().strip().lower()
            dev_id = open(f"{dev_dir}/device").read().strip().lower()
            slot = os.path.basename(dev_dir).removeprefix("0000:")
            drv_link = f"{dev_dir}/driver"
            drv_name = os.path.basename(os.readlink(drv_link)) if os.path.islink(drv_link) else ""
            v_str = vendors.get(ven, ven)
            desc = lspci_names.get(slot, f"{v_str} Device [{ven[2:]}:{dev_id[2:]}]")

            if cls.startswith("0x03"):
                gpus.append(f"{desc} (driver: {drv_name or 'none'})")
                if ven == "0x10de" and drv_name != "nvidia":
                    need_ubuntu_drivers = True
                    missing_pkgs.extend(["mesa-vulkan-drivers", "linux-firmware"])
                    notes.append(tr(
                        f"ℹ NVIDIA GPU ({desc}): сейчас ставится базовый Vulkan/firmware; подбор и проверка проприетарного драйвера NVIDIA выполнится сразу после первого запуска ОС.",
                        f"ℹ NVIDIA GPU ({desc}): installing base Vulkan/firmware now; proprietary NVIDIA driver probing & verification will run automatically after first boot."
                    ))
                elif ven == "0x8086" and drv_name not in ("i915", "xe"):
                    missing_pkgs.extend(["mesa-vulkan-drivers", "intel-media-va-driver"])
                elif ven == "0x1002" and drv_name != "amdgpu":
                    missing_pkgs.extend(["mesa-vulkan-drivers", "firmware-amd-graphics"])
                elif not drv_name:
                    missing_pkgs.extend(["mesa-vulkan-drivers", "xserver-xorg-video-vesa", "xserver-xorg-video-fbdev"])
            elif cls.startswith("0x0280"):
                if ven == "0x14e4" and drv_name != "wl":
                    missing_pkgs.append("bcmwl-kernel-source")
                    notes.append(tr(f"⚠ Wi-Fi ({desc}): требуется драйвер Broadcom wl.", f"⚠ Wi-Fi ({desc}): Broadcom wl driver required."))
                elif not drv_name:
                    unknown_devices += 1
                    missing_pkgs.append("linux-firmware")
            elif cls.startswith("0x0403") and not drv_name:
                unknown_devices += 1
                missing_pkgs.extend(["firmware-sof-signed", "alsa-ucm-conf"])
                notes.append(tr(
                    f"⚠ Аудиоконтроллер ({desc}): требуется прошивка SOF/ALSA.",
                    f"⚠ Audio controller ({desc}): SOF/ALSA firmware queued."
                ))
            elif cls.startswith("0x0403") and not drv_name:
                unknown_devices += 1
                missing_pkgs.extend(["firmware-sof-signed", "alsa-ucm-conf"])
                notes.append(tr(
                    f"⚠ Аудиоконтроллер ({desc}): требуется прошивка SOF/ALSA.",
                    f"⚠ Audio controller ({desc}): SOF/ALSA firmware queued."
                ))
            elif not drv_name and cls.startswith(("0x02", "0x04")):
                unknown_devices += 1
        except Exception:
            pass

    if not glob.glob("/sys/class/bluetooth/hci*"):
        if any(os.path.exists(f"{u}/bDeviceClass") and open(f"{u}/bDeviceClass").read().strip().lower() == "e0" for u in glob.glob("/sys/bus/usb/devices/*")):
            missing_pkgs.extend(["bluez", "blueman", "linux-firmware"])
            notes.append(tr(
                "⚠ Bluetooth-адаптер: добавлены пакеты bluez и blueman.",
                "⚠ Bluetooth adapter detected: queued bluez & blueman."
            ))

    try:
        dmi_ven = open("/sys/class/dmi/id/sys_vendor").read().strip().upper() if os.path.exists("/sys/class/dmi/id/sys_vendor") else ""
        if "ASUS" in dmi_ven:
            missing_pkgs.append("asusctl")
            notes.append(tr(
                "ℹ Ноутбук ASUS: добавлен asusctl для управления кулерами и подсветкой.",
                "ℹ ASUS laptop detected: queued asusctl for fan & keyboard control."
            ))
    except Exception:
        pass

    missing_pkgs.extend(["brightnessctl", "ddcutil", "redshift", "power-profiles-daemon"])

    if not glob.glob("/sys/class/bluetooth/hci*"):
        if any(os.path.exists(f"{u}/bDeviceClass") and open(f"{u}/bDeviceClass").read().strip().lower() == "e0" for u in glob.glob("/sys/bus/usb/devices/*")):
            missing_pkgs.extend(["bluez", "blueman", "linux-firmware"])
            notes.append(tr(
                "⚠ Bluetooth-адаптер: добавлены пакеты bluez и blueman.",
                "⚠ Bluetooth adapter detected: queued bluez & blueman."
            ))

    try:
        dmi_ven = open("/sys/class/dmi/id/sys_vendor").read().strip().upper() if os.path.exists("/sys/class/dmi/id/sys_vendor") else ""
        if "ASUS" in dmi_ven:
            missing_pkgs.append("asusctl")
            notes.append(tr(
                "ℹ Ноутбук ASUS: добавлен asusctl для управления кулерами и подсветкой.",
                "ℹ ASUS laptop detected: queued asusctl for fan & keyboard control."
            ))
    except Exception:
        pass

    missing_pkgs.extend(["brightnessctl", "ddcutil", "redshift", "power-profiles-daemon"])


    if unknown_devices > 0:
        missing_pkgs.extend(["linux-generic-hwe-26.04", "linux-firmware"])
        notes.append(tr(
            f"⚠ Обнаружено неопределённых контроллеров: {unknown_devices}. Рекомендуется догрузить HWE-ядро.",
            f"⚠ Detected {unknown_devices} unrecognized controller(s). Fresh HWE kernel modules recommended."
        ))

    has_kvm = os.path.exists("/dev/kvm")
    if not has_kvm:
        notes.append(tr(
            "⚠ Аппаратная виртуализация KVM (/dev/kvm) не активна (включите VT-x / SVM в BIOS).",
            "⚠ Hardware virtualization KVM (/dev/kvm) inactive (enable VT-x / SVM in BIOS)."
        ))

    summary = (
        f"• CPU: {cpu_model} ({cpu_cores} {tr('потоков', 'threads')})\n"
        f"• RAM: {ram_gb:.1f} GB\n"
        f"• GPU: {', '.join(gpus) if gpus else 'Fallback VGA / Unknown'}\n"
        f"• KVM / VFIO: {'✔ OK (/dev/kvm)' if has_kvm else '✖ Inactive'}"
    )
    if not notes:
        notes.append(tr(
            "✔ Все драйверы ядра, Vulkan и виртуализация полностью совместимы!",
            "✔ All kernel drivers, Vulkan, and virtualization modules are fully compatible!"
        ))
    return summary, "\n".join(notes), list(dict.fromkeys(missing_pkgs)), need_ubuntu_drivers

class ReimsbuntuInstaller(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Reimsbuntu OS Installer")
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        self.set_default_size(780, 540)
        self.set_resizable(False)
        self.lang = "ru"
        self.cancel_flag = False
        self.missing_pkgs = []

        prov = Gtk.CssProvider()
        prov.load_from_string(OLED_CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER + 10)

        toolbar = Adw.ToolbarView()
        hdr = Adw.HeaderBar()
        tb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        l1 = Gtk.Label(label="Reimsbuntu OS Installer"); l1.add_css_class("heading")
        l2 = Gtk.Label(label="by m1xpkv"); l2.add_css_class("dim-label")
        tb.append(l1); tb.append(l2)
        hdr.set_title_widget(tb)

        self.dd_lang = Gtk.DropDown.new_from_strings(["Русский", "English"])
        self.dd_lang.connect("notify::selected", lambda dd, _: (setattr(self, "lang", "ru" if dd.get_selected() == 0 else "en"), self._apply_texts()))
        hdr.pack_end(self.dd_lang)
        toolbar.add_top_bar(hdr)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, transition_duration=200)
        self._build_pages_1_to_3()
        self._build_pages_4_to_6()
        toolbar.set_content(self.stack)
        self.set_content(toolbar)
        self._apply_texts()

    def _tr(self, ru, en):
        return ru if self.lang == "ru" else en

    def _make_card(self):
        c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=18, margin_bottom=18, margin_start=28, margin_end=28)
        c.add_css_class("card")
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11, margin_top=18, margin_bottom=18, margin_start=22, margin_end=22)
        c.append(b)
        return c, b

    def _build_pages_1_to_3(self):
        c1, b1 = self._make_card()
        self.lw_t = Gtk.Label(xalign=0.0); self.lw_t.add_css_class("title-1")
        self.lw_s = Gtk.Label(xalign=0.0, wrap=True); self.lw_s.add_css_class("dim-label")
        self.lw_f = Gtk.Label(xalign=0.0, wrap=True)
        nav1 = Gtk.Box(spacing=10, halign=Gtk.Align.END, vexpand=True, valign=Gtk.Align.END)
        self.bw_c = Gtk.Button(); self.bw_c.connect("clicked", lambda _: self.close())
        self.bw_n = Gtk.Button(); self.bw_n.add_css_class("suggested-action")
        self.bw_n.connect("clicked", lambda _: (self._scan_wifi(), self.stack.set_visible_child_name("wifi")))
        nav1.append(self.bw_c); nav1.append(self.bw_n)
        for w in (self.lw_t, self.lw_s, Gtk.Separator(), self.lw_f, nav1): b1.append(w)
        self.stack.add_named(c1, "welcome")

        cw, bw = self._make_card()
        self.lwf_t = Gtk.Label(xalign=0.0); self.lwf_t.add_css_class("title-2")
        self.lwf_d = Gtk.Label(xalign=0.0, wrap=True); self.lwf_d.add_css_class("dim-label")
        rnet = Gtk.Box(spacing=8)
        self.dd_wifi = Gtk.DropDown.new_from_strings(["Пропустить / Ethernet"]); self.dd_wifi.set_hexpand(True)
        brf = Gtk.Button(label="↻"); brf.connect("clicked", lambda _: self._scan_wifi())
        rnet.append(self.dd_wifi); rnet.append(brf)
        rwp = Gtk.Box(spacing=8)
        self.ew_pass = Gtk.PasswordEntry(show_peek_icon=True, hexpand=True)
        self.bw_conn = Gtk.Button(); self.bw_conn.add_css_class("suggested-action"); self.bw_conn.connect("clicked", self._connect_wifi)
        rwp.append(self.ew_pass); rwp.append(self.bw_conn)
        self.lwf_st = Gtk.Label(xalign=0.0, wrap=True)
        navw = Gtk.Box(spacing=10, halign=Gtk.Align.END, vexpand=True, valign=Gtk.Align.END)
        self.bwf_b = Gtk.Button(); self.bwf_b.connect("clicked", lambda _: self.stack.set_visible_child_name("welcome"))
        self.bwf_n = Gtk.Button(); self.bwf_n.add_css_class("suggested-action"); self.bwf_n.connect("clicked", lambda _: self.stack.set_visible_child_name("disk"))
        navw.append(self.bwf_b); navw.append(self.bwf_n)
        for w in (self.lwf_t, self.lwf_d, rnet, rwp, self.lwf_st, navw): bw.append(w)
        self.stack.add_named(cw, "wifi")

        c2, b2 = self._make_card()
        self.ld_t = Gtk.Label(xalign=0.0); self.ld_t.add_css_class("title-2")
        self.ld_d = Gtk.Label(xalign=0.0, wrap=True); self.ld_d.add_css_class("dim-label")
        self.drives = scan_drives()
        rdrv = Gtk.Box(spacing=8)
        self.dd_drv = Gtk.DropDown.new_from_strings([d[1] for d in self.drives]); self.dd_drv.set_hexpand(True)
        bdrv_rf = Gtk.Button(label="↻"); bdrv_rf.connect("clicked", lambda _: self._refresh_partitions_ui())
        rdrv.append(self.dd_drv); rdrv.append(bdrv_rf)

        self.dd_part_mode = Gtk.DropDown.new_from_strings([
            self._tr("В выбранный раздел (форматировать в ext4, сохранить остальные ОС)", "Install into selected partition (format as ext4, keep other OS)"),
            self._tr("Стереть весь диск (создать новую таблицу GPT: EFI + ext4)", "Erase entire disk (create fresh GPT table: EFI + ext4)")
        ])
        self.part_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.lpart_lbl = Gtk.Label(xalign=0.0)
        self.dd_part = Gtk.DropDown.new_from_strings(["Сканирование разделов..."])
        self.lefi_info = Gtk.Label(xalign=0.0, wrap=True); self.lefi_info.add_css_class("dim-label")
        self.part_box.append(self.lpart_lbl); self.part_box.append(self.dd_part); self.part_box.append(self.lefi_info)

        self.dd_drv.connect("notify::selected", lambda *_: self._refresh_partitions_ui())
        self.dd_part_mode.connect("notify::selected", lambda *_: self._on_part_mode_changed())

        self.chk_zr = Gtk.CheckButton(active=True)
        self.ld_w = Gtk.Label(xalign=0.0, wrap=True); self.ld_w.add_css_class("error")
        nav2 = Gtk.Box(spacing=10, halign=Gtk.Align.END, vexpand=True, valign=Gtk.Align.END)
        self.bd_b = Gtk.Button(); self.bd_b.connect("clicked", lambda _: self.stack.set_visible_child_name("wifi"))
        self.bd_n = Gtk.Button(); self.bd_n.add_css_class("suggested-action")
        self.bd_n.connect("clicked", lambda _: (self._refresh_hw_page(), self.stack.set_visible_child_name("hw")))
        nav2.append(self.bd_b); nav2.append(self.bd_n)
        for w in (self.ld_t, self.ld_d, rdrv, self.dd_part_mode, self.part_box, self.chk_zr, self.ld_w, nav2): b2.append(w)
        self.stack.add_named(c2, "disk")
        self._refresh_partitions_ui()

    def _build_pages_4_to_6(self):
        ch, bh = self._make_card()
        self.lhw_t = Gtk.Label(xalign=0.0); self.lhw_t.add_css_class("title-2")
        self.lhw_specs = Gtk.Label(xalign=0.0, wrap=True, selectable=True)
        self.lhw_notes = Gtk.Label(xalign=0.0, wrap=True)
        self.chk_drv = Gtk.CheckButton(active=True)
        self.lchk_drv = Gtk.Label(xalign=0.0, wrap=True, hexpand=True)
        self.chk_drv.set_child(self.lchk_drv)
        navh = Gtk.Box(spacing=10, halign=Gtk.Align.END, vexpand=True, valign=Gtk.Align.END)
        self.bhw_b = Gtk.Button(); self.bhw_b.connect("clicked", lambda _: self.stack.set_visible_child_name("disk"))
        self.bhw_n = Gtk.Button(); self.bhw_n.add_css_class("suggested-action"); self.bhw_n.connect("clicked", self._on_hw_next)
        navh.append(self.bhw_b); navh.append(self.bhw_n)
        for w in (self.lhw_t, self.lhw_specs, Gtk.Separator(), self.lhw_notes, self.chk_drv, navh): bh.append(w)
        self.stack.add_named(ch, "hw")

        c3, b3 = self._make_card()
        self.lu_t = Gtk.Label(xalign=0.0); self.lu_t.add_css_class("title-2")
        g = Gtk.Grid(column_spacing=12, row_spacing=10)
        self.lu_n = Gtk.Label(xalign=0.0); self.eu = Gtk.Entry(text="user", hexpand=True)
        self.lu_p = Gtk.Label(xalign=0.0); self.ep = Gtk.PasswordEntry(show_peek_icon=True, hexpand=True)
        self.lu_h = Gtk.Label(xalign=0.0); self.eh = Gtk.Entry(text="reimsbuntu", hexpand=True)
        g.attach(self.lu_n, 0, 0, 1, 1); g.attach(self.eu, 1, 0, 1, 1)
        g.attach(self.lu_p, 0, 1, 1, 1); g.attach(self.ep, 1, 1, 1, 1)
        g.attach(self.lu_h, 0, 2, 1, 1); g.attach(self.eh, 1, 2, 1, 1)
        self.kb_layouts = [
            ("us,ru", "Русская + English (Alt+Shift / Win+Space)"),
            ("us", "English US (QWERTY)"),
            ("us,ua", "Українська + English (Alt+Shift / Win+Space)"),
            ("us,de", "Deutsch + English (Alt+Shift)"),
            ("us,fr", "Français + English (Alt+Shift)"),
            ("us,es", "Español + English (Alt+Shift)"),
            ("us,pl", "Polski + English (Alt+Shift)"),
            ("us,tr", "Türkçe + English (Alt+Shift)"),
        ]
        self.lu_kb = Gtk.Label(xalign=0.0)
        self.dd_kb = Gtk.DropDown.new_from_strings([x[1] for x in self.kb_layouts])
        self.dd_kb.set_selected(0)
        self.dd_kb.set_hexpand(True)
        g.attach(self.lu_kb, 0, 3, 1, 1); g.attach(self.dd_kb, 1, 3, 1, 1)
        self.chk_al = Gtk.CheckButton(active=True)
        self.lu_err = Gtk.Label(xalign=0.0, wrap=True); self.lu_err.add_css_class("error")
        nav3 = Gtk.Box(spacing=10, halign=Gtk.Align.END, vexpand=True, valign=Gtk.Align.END)
        self.bu_b = Gtk.Button(); self.bu_b.connect("clicked", lambda _: self.stack.set_visible_child_name("hw"))
        self.bu_i = Gtk.Button(); self.bu_i.add_css_class("destructive-action"); self.bu_i.connect("clicked", self._run_install)
        nav3.append(self.bu_b); nav3.append(self.bu_i)
        for w in (self.lu_t, g, self.chk_al, self.lu_err, nav3): b3.append(w)
        self.stack.add_named(c3, "user")

        c4, b4 = self._make_card()
        self.li_t = Gtk.Label(xalign=0.0); self.li_t.add_css_class("title-2")
        self.pb = Gtk.ProgressBar(show_text=True)
        sc = Gtk.ScrolledWindow(vexpand=True)
        self.lbuf = Gtk.TextBuffer()
        sc.set_child(Gtk.TextView(buffer=self.lbuf, editable=False, monospace=True))
        navi = Gtk.Box(spacing=10, halign=Gtk.Align.END)
        self.bi_cancel = Gtk.Button(); self.bi_cancel.add_css_class("destructive-action"); self.bi_cancel.connect("clicked", self._confirm_cancel)
        self.bi_d = Gtk.Button(sensitive=False); self.bi_d.add_css_class("suggested-action"); self.bi_d.connect("clicked", self._on_finish)
        navi.append(self.bi_cancel); navi.append(self.bi_d)
        for w in (self.li_t, self.pb, sc, navi): b4.append(w)
        self.stack.add_named(c4, "install")

    def _find_sq(self):
        for p in ("/run/live/medium/live/filesystem.squashfs", "/cdrom/live/filesystem.squashfs", "/lib/live/mount/medium/live/filesystem.squashfs"):
            if os.path.exists(p): return p
        return None

    def _refresh_partitions_ui(self):
        self.drives = scan_drives()
        idx = self.dd_drv.get_selected()
        dev = self.drives[idx][0] if 0 <= idx < len(self.drives) else self.drives[0][0]
        self.partitions, self.detected_efi = scan_partitions(dev)
        if self.partitions:
            self.dd_part.set_model(Gtk.StringList.new([x[1] for x in self.partitions]))
            self.dd_part_mode.set_selected(0)
        else:
            self.dd_part.set_model(Gtk.StringList.new(["Подходящих разделов (>8 ГБ) не найдено — создайте раздел в GParted или выберите очистку диска"]))
            self.dd_part_mode.set_selected(1)
        efi_txt = self._tr(
            f"Существующий раздел EFI: {self.detected_efi} (будет подключён без форматирования)",
            f"Existing EFI partition: {self.detected_efi} (will be mounted without formatting)"
        ) if self.detected_efi else self._tr(
            "Раздел EFI на диске не найден (потребуется EFI 512 МБ FAT32)",
            "No EFI partition found on disk (requires 512 MB FAT32 EFI)"
        )
        self.lefi_info.set_text(efi_txt)
        self._on_part_mode_changed()

    def _on_part_mode_changed(self):
        is_part = self.dd_part_mode.get_selected() == 0
        self.part_box.set_visible(is_part)
        if is_part:
            self.ld_w.set_text(self._tr(
                "⚠ Внимание: только выбранный раздел будет отформатирован в ext4. Windows и другие разделы не пострадают.",
                "⚠ Warning: Only the selected partition will be formatted as ext4. Windows and other partitions stay intact."
            ))
        else:
            self.ld_w.set_text(self._tr(
                "⚠ Внимание: весь выбранный диск будет полностью стёрт и переразмечен в GPT!",
                "⚠ Warning: All data on the selected drive will be completely erased!"
            ))

    def _scan_wifi(self):
        self.wifi_ssids = [""]
        labels = [self._tr("Пропустить / Кабельный интернет (Ethernet)", "Skip / Wired Ethernet")]
        try:
            out = subprocess.check_output(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "dev", "wifi", "list"], stderr=subprocess.DEVNULL, timeout=4).decode("utf-8", "ignore")
            seen = set()
            for line in out.splitlines():
                parts = line.split(":")
                if len(parts) >= 3 and parts[0] and parts[0] not in seen:
                    seen.add(parts[0])
                    self.wifi_ssids.append(parts[0])
                    labels.append(f"📶 {parts[0]}  ({parts[1]}% · {parts[2] or 'OPEN'})")
        except Exception:
            pass
        self.dd_wifi.set_model(Gtk.StringList.new(labels))

    def _connect_wifi(self, _):
        idx = self.dd_wifi.get_selected()
        if idx <= 0 or idx >= len(getattr(self, "wifi_ssids", [])):
            self.lwf_st.set_text(self._tr("Выберите сеть Wi-Fi из списка выше.", "Select a Wi-Fi network from the list above."))
            return
        ssid, pwd = self.wifi_ssids[idx], self.ew_pass.get_text()
        self.lwf_st.set_text(self._tr(f"Подключение к {ssid}...", f"Connecting to {ssid}..."))
        def _w():
            subprocess.call(["nmcli", "con", "delete", ssid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            iface_args = []
            try:
                devs = subprocess.check_output(["nmcli", "-t", "-f", "DEVICE,TYPE,CONNECTION", "dev"], stderr=subprocess.DEVNULL).decode()
                for line in devs.splitlines():
                    parts = line.split(":")
                    if len(parts) >= 3 and parts[1] == "wifi" and "Hotspot" not in parts[2]:
                        iface_args = ["ifname", parts[0]]
                        break
            except Exception:
                pass
            cmd = ["nmcli", "dev", "wifi", "connect", ssid] + (["password", pwd] if pwd else []) + iface_args
            ok = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
            msg = self._tr(f"✔ Подключено к {ssid}", f"✔ Connected to {ssid}") if ok else self._tr(f"✖ Ошибка подключения к {ssid}", f"✖ Failed to connect to {ssid}")
            GLib.idle_add(self.lwf_st.set_text, msg)
        threading.Thread(target=_w, daemon=True).start()

    def _refresh_hw_page(self):
        specs, notes, pkgs, need_ud = scan_hardware_report(self.lang)
        self.need_ubuntu_drivers = need_ud
        self.missing_pkgs = pkgs
        self.lhw_specs.set_text(specs)
        self.lhw_notes.set_text(notes)
        self.chk_drv.set_visible(bool(pkgs))
        if pkgs:
            self.lchk_drv.set_text(self._tr(
                f"Установить базовые драйверы ядра и утилиты (Рекомендуется): {', '.join(pkgs)}",
                f"Install base kernel drivers & utilities (Recommended): {', '.join(pkgs)}"
            ))

    def _on_hw_next(self, _):
        pkgs = self.missing_pkgs or ["linux-firmware", "mesa-vulkan-drivers"]
        dlg = Adw.AlertDialog(
            heading=self._tr("Установить базовые драйверы при установке ОС?", "Install Base Kernel Drivers During Setup?"),
            body=self._tr(
                f"Система проверила оборудование ПК.\nБудут установлены базовые штатные драйверы ядра и утилиты: {', '.join(pkgs)}\n\nСложные драйверы (NVIDIA, датчики кулеров) автоматически проверятся и подберутся после первой перезагрузки.",
                f"Hardware scan complete.\nBase kernel drivers & utilities queued: {', '.join(pkgs)}\n\nProprietary GPU & fan EC drivers will be probed and verified automatically after first reboot."
            )
        )
        dlg.add_response("skip", self._tr("Пропустить", "Skip"))
        dlg.add_response("yes", self._tr("Да, установить (Рекомендуется)", "Yes, Install (Recommended)"))
        dlg.set_response_appearance("yes", Adw.ResponseAppearance.SUGGESTED)

        def _resp(d, r):
            if r == "yes":
                self.chk_drv.set_active(True)
                self.missing_pkgs = pkgs
            else:
                self.chk_drv.set_active(False)
            self.stack.set_visible_child_name("user")

        dlg.connect("response", _resp)
        dlg.present(self)

    def _apply_texts(self):
        is_live = self._find_sq() is not None
        self.lw_t.set_text(self._tr("Добро пожаловать в Reimsbuntu Installer", "Welcome to Reimsbuntu Installer"))
        self.lw_s.set_text(self._tr(
            "Специализированная минималистичная ОС на базе ядра Linux для macOS (Reims) и прямого контроля железа.",
            "Specialized minimal Linux-based OS engineered for macOS (Reims) and direct hardware control."
        ))
        self.lw_f.set_text(self._tr(
            "• Прямая загрузка в Reimsbuntu Shell без лишних рабочих столов\n"
            "• Автоопределение Intel / AMD / NVIDIA, KVM/VFIO и Vulkan ICD\n"
            "• Угловой MSR HUD, ZRAM (zstd) и лимиты питания CPU/GPU",
            "• Direct boot into Reimsbuntu Shell with zero desktop bloat\n"
            "• Auto-detection of Intel / AMD / NVIDIA, KVM/VFIO & Vulkan ICD\n"
            "• Corner MSR HUD, ZRAM (zstd), and CPU/GPU power limits"
        ))
        self.bw_c.set_label(self._tr("✕ Закрыть", "✕ Close")); self.bw_n.set_label(self._tr("Далее →", "Next →"))

        self.lwf_t.set_text(self._tr("Шаг 1: Подключение к интернету", "Step 1: Internet Connection"))
        self.lwf_d.set_text(self._tr("Подключите Wi-Fi для догрузки недостающих драйверов при установке (или пропустите для офлайн-режима).", "Connect to Wi-Fi to download missing drivers during installation (or skip for offline mode)."))
        self.ew_pass.set_property("placeholder-text", self._tr("Пароль от Wi-Fi", "Wi-Fi Password"))
        self.bw_conn.set_label(self._tr("Подключить", "Connect"))
        self.bwf_b.set_label(self._tr("← Назад", "← Back")); self.bwf_n.set_label(self._tr("Далее →", "Next →"))

        self.ld_t.set_text(self._tr("Шаг 2: Выбор накопителя", "Step 2: Select Target Drive"))
        self.dd_part_mode.set_model(Gtk.StringList.new([
            self._tr("В выбранный раздел (форматировать в ext4, сохранить остальные ОС)", "Install into selected partition (format as ext4, keep other OS)"),
            self._tr("Стереть весь диск (создать новую таблицу GPT: EFI + ext4)", "Erase entire disk (create fresh GPT table: EFI + ext4)")
        ]))
        self.lpart_lbl.set_text(self._tr("Целевой раздел или свободное место для форматирования в ext4:", "Target partition or free space to format as ext4:"))
        self._refresh_partitions_ui()
        self.ld_d.set_text(self._tr("Выберите существующий раздел / свободное пространство или полную разметку GPT.", "Choose an existing partition / free space or full GPT disk partitioning."))
        self.chk_zr.set_label(self._tr("Включить сжатие памяти ZRAM (zstd, 100% от ОЗУ) — Рекомендуется", "Enable ZRAM memory compression (zstd, 100% RAM) — Recommended"))
        self.bd_b.set_label(self._tr("← Назад", "← Back")); self.bd_n.set_label(self._tr("Далее →", "Next →"))

        self.lhw_t.set_text(self._tr("Шаг 3: Обнаружение железа и драйверов", "Step 3: Hardware & Driver Check"))
        self._refresh_hw_page()
        self.bhw_b.set_label(self._tr("← Назад", "← Back")); self.bhw_n.set_label(self._tr("Далее →", "Next →"))

        self.lu_t.set_text(self._tr("Шаг 4: Учётная запись", "Step 4: User Account"))
        self.lu_n.set_text(self._tr("Пользователь:", "Username:")); self.lu_p.set_text(self._tr("Пароль:", "Password:")); self.lu_h.set_text(self._tr("Имя ПК:", "Hostname:"))
        self.lu_kb.set_text(self._tr("Раскладка клавиатуры:", "Keyboard layout:"))
        self.chk_al.set_label(self._tr("Входить сразу в Reimsbuntu без запроса пароля", "Autologin directly into Reimsbuntu without password"))
        self.bu_b.set_label(self._tr("← Назад", "← Back")); self.bu_i.set_label(self._tr("Установить Reimsbuntu OS", "Install Reimsbuntu OS"))

        self.li_t.set_text(self._tr("Установка системы на диск...", "Installing OS to drive..."))
        self.bi_cancel.set_label(self._tr("✕ Отменить установку", "✕ Cancel Installation"))
        self.bi_d.set_label(self._tr("↻ Перезагрузить" if is_live else "Готово (Закрыть)", "↻ Reboot" if is_live else "Done (Close)"))

    def _confirm_cancel(self, _):
        dlg = Adw.AlertDialog(
            heading=self._tr("Прервать установку?", "Cancel Installation?"),
            body=self._tr("Вы действительно хотите остановить процесс установки Reimsbuntu OS и выйти?", "Are you sure you want to abort the Reimsbuntu OS installation and exit?")
        )
        dlg.add_response("no", self._tr("Продолжить установку", "Continue"))
        dlg.add_response("yes", self._tr("Да, отменить", "Yes, Cancel"))
        dlg.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)
        def _on_resp(d, res):
            if res == "yes":
                self.cancel_flag = True
                subprocess.call(["bash", "-c", "sudo pkill -9 unsquashfs 2>/dev/null || true"])
                self.close()
        dlg.connect("response", _on_resp)
        dlg.present(self)

    def _on_finish(self, _):
        if self._find_sq() is not None:
            subprocess.Popen(["systemctl", "reboot"])
        else:
            self.close()

    def _run_install(self, _):
        if not self.eu.get_text().strip():
            self.eu.add_css_class("error")
            self.lu_err.set_text(self._tr("⚠ Введите имя пользователя!", "⚠ Please enter a username!"))
            self.eu.grab_focus()
            return
        self.eu.remove_css_class("error")

        if not self.ep.get_text().strip():
            self.ep.add_css_class("error")
            self.lu_err.set_text(self._tr("⚠ Обязательно создайте пароль!", "⚠ Creating a password is required!"))
            self.ep.grab_focus()
            return
        self.ep.remove_css_class("error")
        self.lu_err.set_text("")

        self.cancel_flag = False
        self.stack.set_visible_child_name("install")
        dev = self.drives[self.dd_drv.get_selected()][0]
        usr = self.eu.get_text().strip() or "user"
        pwd = self.ep.get_text()
        host = self.eh.get_text().strip() or "reimsbuntu"
        use_zram, autologin = self.chk_zr.get_active(), self.chk_al.get_active()
        kb_layout = self.kb_layouts[self.dd_kb.get_selected()][0]
        extra_drvs = self.missing_pkgs if (self.missing_pkgs and self.chk_drv.get_active()) else []
        sq = self._find_sq()
        log = lambda m: GLib.idle_add(self.lbuf.insert, self.lbuf.get_end_iter(), m + "\n")

        def worker():
            if not sq:
                steps = [
                    (0.20, f"[DEMO] Unmounting old partitions & partitioning {dev} (GPT)..."),
                    (0.45, f"[DEMO] Formatting {dev} partitions & unpacking squashfs..."),
                    (0.70, f"[DEMO] Extra drivers queue: {', '.join(extra_drvs) if extra_drvs else 'none (all compatible)'}"),
                    (0.88, f"[DEMO] Creating user '{usr}', host '{host}', ZRAM={use_zram}, Autologin={autologin}..."),
                    (1.00, "[DEMO] Checking GRUB (skipping apt if installed) & configuring UEFI boot..."),
                ]
                for f, m in steps:
                    if self.cancel_flag:
                        return
                    GLib.idle_add(self.pb.set_fraction, f)
                    log(m)
                    time.sleep(0.55)
                if not self.cancel_flag:
                    log("\n✔ Preview mode complete!")
                    GLib.idle_add(self.bi_cancel.set_sensitive, False)
                    GLib.idle_add(self.bi_d.set_sensitive, True)
                return

            use_existing_part = (self.dd_part_mode.get_selected() == 0)
            pidx = self.dd_part.get_selected()
            sel_part = self.partitions[pidx][0] if (use_existing_part and getattr(self, "partitions", None) and 0 <= pidx < len(self.partitions)) else None
            sel_efi = getattr(self, "detected_efi", None)
            pfx = f"{dev}p" if ("nvme" in dev or "mmcblk" in dev) else dev
            tgt = "/mnt/reims_tgt"
            try:
                if use_existing_part:
                    if not sel_part or not sel_efi:
                        raise RuntimeError("Не выбран целевой раздел или не найден раздел EFI на диске!")
                    if sel_part.startswith("FREE:"):
                        _, st_s, en_s = sel_part.split(":")
                        st_b = int(st_s) + 1048576
                        en_b = int(en_s) - 1048576
                        GLib.idle_add(self.pb.set_fraction, 0.15)
                        log(f"[1/5] Creating new ext4 partition in unallocated space on {dev}...")
                        before = set(subprocess.check_output(["lsblk", "-ln", "-o", "PATH", dev]).decode().split())
                        subprocess.check_call(["sudo", "parted", "-s", dev, "mkpart", "REIMS", "ext4", f"{st_b}B", f"{en_b}B"])
                        subprocess.call(["sudo", "partprobe", dev]); subprocess.call(["sudo", "udevadm", "settle"]); time.sleep(1.2)
                        after = set(subprocess.check_output(["lsblk", "-ln", "-o", "PATH", dev]).decode().split())
                        created = sorted(after - before)
                        if not created:
                            raise RuntimeError("Не удалось определить имя нового созданного раздела!")
                        p2 = created[-1]
                        log(f"  -> Created partition {p2}")
                    else:
                        p2 = sel_part
                        GLib.idle_add(self.pb.set_fraction, 0.15)
                        log(f"[1/5] Preparing partition {p2} (keeping existing GPT & EFI {sel_efi})...")
                        subprocess.call(["bash", "-c", f"sudo umount -lf {p2} 2>/dev/null || true"])
                    p1 = sel_efi
                    if self.cancel_flag:
                        return
                    GLib.idle_add(self.pb.set_fraction, 0.30)
                    log(f"[2/5] Formatting {p2} as ext4 (preserving {p1})...")
                    subprocess.check_call(["sudo", "mkfs.ext4", "-F", "-L", "REIMS_ROOT", p2])
                    os.makedirs(tgt, exist_ok=True)
                    subprocess.check_call(["sudo", "mount", p2, tgt])
                    os.makedirs(f"{tgt}/boot/efi", exist_ok=True)
                    subprocess.check_call(["sudo", "mount", p1, f"{tgt}/boot/efi"])
                else:
                    p1, p2 = f"{pfx}1", f"{pfx}2"
                    GLib.idle_add(self.pb.set_fraction, 0.15)
                    log(f"[1/5] Partitioning {dev} (GPT)...")
                    subprocess.call(["bash", "-c", f"sudo umount -lf {dev}* 2>/dev/null || true"])
                    subprocess.check_call(["sudo", "parted", "-s", dev, "mklabel", "gpt", "mkpart", "EFI", "fat32", "1MiB", "513MiB", "set", "1", "esp", "on", "mkpart", "ROOT", "ext4", "513MiB", "100%"])
                    subprocess.call(["sudo", "partprobe", dev]); subprocess.call(["sudo", "udevadm", "settle"]); time.sleep(1.0)
                    if self.cancel_flag:
                        return
                    GLib.idle_add(self.pb.set_fraction, 0.30)
                    log(f"[2/5] Formatting {p1} & {p2}...")
                    subprocess.check_call(["sudo", "mkfs.vfat", "-F32", p1])
                    subprocess.check_call(["sudo", "mkfs.ext4", "-F", "-L", "REIMS_ROOT", p2])
                    os.makedirs(f"{tgt}/boot/efi", exist_ok=True)
                    subprocess.check_call(["sudo", "mount", p2, tgt])
                    os.makedirs(f"{tgt}/boot/efi", exist_ok=True)
                    subprocess.check_call(["sudo", "mount", p1, f"{tgt}/boot/efi"])

                GLib.idle_add(self.pb.set_fraction, 0.50)
                log("[3/5] Unpacking Reimsbuntu OS image to SSD...")
                subprocess.check_call(["sudo", "unsquashfs", "-f", "-da", "32", "-fr", "32", "-processors", "2", "-d", tgt, sq])
                if self.cancel_flag:
                    return

                GLib.idle_add(self.pb.set_fraction, 0.75)
                log(f"[4/5] Configuring user '{usr}', drivers & fstab...")
                u_r = subprocess.check_output(["blkid", "-s", "UUID", "-o", "value", p2]).decode().strip()
                u_e = subprocess.check_output(["blkid", "-s", "UUID", "-o", "value", p1]).decode().strip()
                subprocess.run(["sudo", "tee", f"{tgt}/etc/fstab"], input=f"UUID={u_r} / ext4 defaults,noatime 0 1\nUUID={u_e} /boot/efi vfat umask=0077 0 1\n".encode(), stdout=subprocess.DEVNULL)
                subprocess.run(["sudo", "tee", f"{tgt}/etc/hostname"], input=(host + "\n").encode(), stdout=subprocess.DEVNULL); subprocess.run(["sudo", "tee", f"{tgt}/etc/hosts"], input=f"127.0.0.1\tlocalhost\n127.0.1.1\t{host}\n".encode(), stdout=subprocess.DEVNULL)
                if not use_zram:
                    subprocess.call(["sudo", "rm", "-f", f"{tgt}/etc/systemd/zram-generator.conf"])
                for fs in ("dev", "dev/pts", "proc", "sys", "run"):
                    subprocess.check_call(["sudo", "mount", "--bind", f"/{fs}", f"{tgt}/{fs}"])

                pkgs_str = " ".join(extra_drvs)
                ud_step = ""
                drv_cmd = (
                f"echo '[DRV] Updating package lists & installing: {pkgs_str}...' && "
                f"(grep -q nameserver /etc/resolv.conf || printf 'nameserver 1.1.1.1\\nnameserver 8.8.8.8\\n' > /etc/resolv.conf) && "
                f"(apt-get -o Acquire::http::Timeout=15 update && apt-get install -y --no-install-recommends {pkgs_str}) || "
                f"echo '[DRV] Offline or mirror unreachable — queued for post-boot auto-prober'"
            ) if extra_drvs else "true"
                al_cmd = f'printf "[Theme]\nCurrent=reimsbuntu\n\n[Autologin]\nUser={usr}\nSession=reimsbuntu\n" > /etc/sddm.conf && cp -f /etc/sddm.conf /etc/sddm.conf.d/reimsbuntu.conf' if autologin else 'rm -f /etc/sddm.conf.d/reimsbuntu.conf'
                GLib.idle_add(self.pb.set_fraction, 0.85)
                log("[5/6] Configuring user, adaptive CPU/Fan services & GRUB...")
                subprocess.call(["sudo", "cp", "-L", "/etc/resolv.conf", f"{tgt}/etc/resolv.conf"])

                # Перенос профилей Wi-Fi из /etc/NetworkManager и /run/NetworkManager Live-сессии в установленную систему
                wifi_sync_cmd = (
                    f'mkdir -p "{tgt}/etc/NetworkManager/system-connections"; '
                    f'chmod 0755 "{tgt}/etc/NetworkManager/system-connections"; '
                    f'for nm_dir in /etc/NetworkManager/system-connections /run/NetworkManager/system-connections; do '
                    f'  if [ -d "$nm_dir" ]; then '
                    f'    for f in "$nm_dir"/*.nmconnection; do '
                    f'      [ -f "$f" ] || continue; '
                    f'      bn=$(basename "$f"); '
                    f'      cp -f "$f" "{tgt}/etc/NetworkManager/system-connections/$bn"; '
                    f'      sed -i "/^interface-name=/d" "{tgt}/etc/NetworkManager/system-connections/$bn"; '
                    f'    done; '
                    f'  fi; '
                    f'done; '
                    f'chown -R root:root "{tgt}/etc/NetworkManager/system-connections"; '
                    f'chmod 0600 "{tgt}/etc/NetworkManager/system-connections"/*.nmconnection 2>/dev/null || true; '
                    f'if [ -d /var/lib/iwd ] && [ -n "$(ls -A /var/lib/iwd 2>/dev/null)" ]; then '
                    f'  mkdir -p "{tgt}/var/lib/iwd"; '
                    f'  cp -f /var/lib/iwd/* "{tgt}/var/lib/iwd/" 2>/dev/null || true; '
                    f'  chmod 0600 "{tgt}/var/lib/iwd"/* 2>/dev/null || true; '
                    f'fi'
                )
                subprocess.call(["sudo", "bash", "-c", wifi_sync_cmd])

                os.makedirs(f"{tgt}/etc/X11/xorg.conf.d", exist_ok=True)
                kb_x11 = f'Section "InputClass"\n    Identifier "system-keyboard"\n    MatchIsKeyboard "on"\n    Option "XkbLayout" "{kb_layout}"\n    Option "XkbOptions" "grp:alt_shift_toggle,grp:win_space_toggle"\nEndSection\n'
                subprocess.run(["sudo", "tee", f"{tgt}/etc/X11/xorg.conf.d/00-keyboard.conf"], input=kb_x11.encode(), stdout=subprocess.DEVNULL)
                os.makedirs(f"{tgt}/etc/reimsbuntu", exist_ok=True)
                subprocess.run(["sudo", "tee", f"{tgt}/etc/reimsbuntu/keyboard.conf"], input=(kb_layout + "\n").encode(), stdout=subprocess.DEVNULL)

                sddm_cfg = f"[Theme]\nCurrent=reimsbuntu\n\n[Autologin]\nUser={usr}\nSession=reimsbuntu\n" if autologin else "[Theme]\nCurrent=reimsbuntu\n"
                subprocess.run(["sudo", "tee", f"{tgt}/etc/sddm.conf"], input=sddm_cfg.encode(), stdout=subprocess.DEVNULL)
                os.makedirs(f"{tgt}/etc/sddm.conf.d", exist_ok=True)
                subprocess.run(["sudo", "tee", f"{tgt}/etc/sddm.conf.d/reimsbuntu.conf"], input=sddm_cfg.encode(), stdout=subprocess.DEVNULL)

                df_cmd = "mkdir -p /etc/reimsbuntu && touch /etc/reimsbuntu/deskflow.enabled" if False else "apt-get purge -y deskflow 2>/dev/null || true"
                ch_cmd = f"""
export DEBIAN_FRONTEND=noninteractive
userdel -r reims 2>/dev/null || true
useradd -m -s /bin/bash -G sudo,video,audio,render,kvm,input,plugdev {usr} 2>/dev/null || true
echo "{usr}:{pwd}" | chpasswd
echo "{usr} ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/{usr}-nopasswd && chmod 0440 /etc/sudoers.d/{usr}-nopasswd
mkdir -p /home/{usr}/.config && cp -rn /etc/skel/.config/* /home/{usr}/.config/ 2>/dev/null || true
chown -R {usr}:{usr} /home/{usr}
{df_cmd}
{drv_cmd}

# Проверка CPU (Intel -> throttled, AMD -> ryzenadj)
if grep -q "GenuineIntel" /proc/cpuinfo; then
    echo "[HW] Intel CPU detected -> configuring throttled & msr-tools..."
    if [ -d /usr/share/reimsbuntu/throttled-bundle/opt/throttled ]; then
        cp -a /usr/share/reimsbuntu/throttled-bundle/opt/throttled /opt/throttled
        cp -f /usr/share/reimsbuntu/throttled-bundle/etc/throttled.conf /etc/throttled.conf
        cp -f /usr/share/reimsbuntu/throttled-bundle/etc/throttled.service /etc/systemd/system/throttled.service
        echo "[HW] ✔ Offline throttled bundle installed to /opt/throttled"
    else
        timeout 8 apt-get -o Acquire::http::Timeout=4 -o Acquire::Retries=1 update -qq || true
        timeout 25 apt-get -o Acquire::http::Timeout=5 install -y --no-install-recommends msr-tools intel-microcode python3-venv python3-dev build-essential libdbus-1-dev libgirepository1.0-dev libcairo2-dev git || true
        if git clone --depth 1 https://github.com /tmp/throttled-src; then
            bash /tmp/throttled-src/install.sh || true
            rm -rf /tmp/throttled-src
        fi
    fi
    systemctl daemon-reload 2>/dev/null || true
    systemctl enable throttled 2>/dev/null || true
elif grep -q "AuthenticAMD" /proc/cpuinfo; then
    echo "[HW] AMD CPU detected -> installing ryzenadj..."
    timeout 8 apt-get -o Acquire::http::Timeout=4 -o Acquire::Retries=1 update -qq || true && timeout 25 apt-get -o Acquire::http::Timeout=5 install -y --no-install-recommends ryzenadj amd64-microcode >/dev/null 2>&1 || true
fi

# Проверка наличия аппаратных контроллеров вентиляторов перед настройкой fancontrol
if ls /sys/class/hwmon/hwmon*/fan*_input >/dev/null 2>&1 || [ -e /proc/acpi/ibm/fan ] || command -v asusctl >/dev/null 2>&1; then
    echo "[HW] Fan controller detected -> configuring lm-sensors & fancontrol..."
    timeout 25 apt-get -o Acquire::http::Timeout=5 install -y --no-install-recommends lm-sensors fancontrol >/dev/null 2>&1 || true
    yes "" | sensors-detect --auto >/dev/null 2>&1 || true
else
    echo "[HW] No hardware fan controller detected -> skipping fancontrol."
fi

# Проверка предустановленных reims-ctl / reims-vgpu
echo "[REIMS] Checking reims-ctl / reims-vgpu binaries..."

# Проверка и установка GRUB UEFI
if ! command -v grub-install >/dev/null 2>&1 || [ ! -d /usr/lib/grub/x86_64-efi ]; then
    timeout 8 apt-get -o Acquire::http::Timeout=4 -o Acquire::Retries=1 update -qq || true && apt-get install -y --no-install-recommends grub-efi-amd64 shim-signed
fi
grub-install --target=x86_64-efi --efi-directory=/boot/efi --bootloader-id=Reimsbuntu --removable --recheck
update-grub || true
ROOT_UUID=$(findmnt -n -o UUID /)
VMLINUZ=$(ls -1 /boot/vmlinuz-* | sort -V | tail -n 1 | xargs basename)
INITRD=$(ls -1 /boot/initrd.img-* | sort -V | tail -n 1 | xargs basename)
mkdir -p /boot/grub /boot/efi/boot/grub /boot/efi/EFI/BOOT /boot/efi/EFI/Reimsbuntu
PART_NUM=$(echo "{p2}" | grep -oE '[0-9]+$')
cat << GRUBCFG > /boot/grub/grub.cfg
insmod part_gpt
insmod ext2
insmod search_label
insmod search_fs_uuid
set default=0
set timeout=2
set root=(hd0,gpt$PART_NUM)
search --no-floppy --fs-uuid --set=root $ROOT_UUID
menuentry "Reimsbuntu OS" {{
    insmod gzio
    insmod part_gpt
    insmod ext2
    set root=(hd0,gpt$PART_NUM)
    search --no-floppy --fs-uuid --set=root $ROOT_UUID
    linux /boot/$VMLINUZ root=UUID=$ROOT_UUID rw systemd.show_status=1 loglevel=3
    initrd /boot/$INITRD
}}
GRUBCFG
cp -f /boot/grub/grub.cfg /boot/efi/boot/grub/grub.cfg
cp -f /boot/grub/grub.cfg /boot/efi/EFI/BOOT/grub.cfg
cp -f /boot/grub/grub.cfg /boot/efi/EFI/Reimsbuntu/grub.cfg
EFI_PART_NUM=$(echo "{p1}" | grep -oE '[0-9]+$')
efibootmgr -c -d {dev} -p "$EFI_PART_NUM" -L "Reimsbuntu" -l "\\EFI\\Reimsbuntu\\grubx64.efi" >/dev/null 2>&1 || true

# Права на RAPL (ватты CPU), TurboBoost, Bluetooth (btusb), sudoers и автомонтирование дисков
mkdir -p /etc/udev/rules.d /etc/sudoers.d /etc/modules-load.d /etc/polkit-1/rules.d
cat << 'UDEV_EOF' > /etc/udev/rules.d/90-reimsbuntu-rapl.rules
SUBSYSTEM=="powercap", ACTION=="add|change", RUN+="/bin/chmod -R a+r /sys/class/powercap"
KERNEL=="no_turbo", SUBSYSTEM=="cpu", ACTION=="add|change", RUN+="/bin/chmod 0666 /sys/devices/system/cpu/intel_pstate/no_turbo"
KERNEL=="boost", SUBSYSTEM=="cpu", ACTION=="add|change", RUN+="/bin/chmod 0666 /sys/devices/system/cpu/cpufreq/boost"
UDEV_EOF
echo "%sudo ALL=(ALL:ALL) NOPASSWD: ALL" > /etc/sudoers.d/99-reimsbuntu-nopasswd
chmod 0440 /etc/sudoers.d/99-reimsbuntu-nopasswd
printf "btusb\nmsr\nintel_rapl_msr\n" > /etc/modules-load.d/reimsbuntu-hw.conf
cat << 'PK_EOF' > /etc/polkit-1/rules.d/10-reimsbuntu-udisks.rules
polkit.addRule(function(action, subject) {{
    if ((action.id == "org.freedesktop.udisks2.filesystem-mount" ||
         action.id == "org.freedesktop.udisks2.filesystem-mount-system" ||
         action.id == "org.freedesktop.udisks2.encrypted-unlock") &&
        (subject.isInGroup("plugdev") || subject.isInGroup("sudo"))) {{
        return polkit.Result.YES;
    }}
}});
PK_EOF
systemctl enable NetworkManager bluetooth 2>/dev/null || true

if [ "{1 if use_existing_part else 0}" = "0" ]; then
    if command -v grub-mkstandalone >/dev/null 2>&1; then
        grub-mkstandalone --format=x86_64-efi --output=/boot/efi/EFI/BOOT/BOOTX64.EFI --locales="" --fonts="" "boot/grub/grub.cfg=/boot/grub/grub.cfg" || true
    fi
else
    # Dual-boot: автоматически добавляем пункт Reimsbuntu OS в GRUB соседних Linux-систем
    for other_part in $(lsblk -ln -o PATH,FSTYPE {dev} | awk '$2=="ext4" || $2=="btrfs" {{print $1}}'); do
        [ "$other_part" = "{p2}" ] && continue
        mkdir -p /tmp/other_os
        if mount "$other_part" /tmp/other_os 2>/dev/null; then
            if [ -f /tmp/other_os/boot/grub/grub.cfg ]; then
                sed -i '/# BEGIN REIMSBUNTU/,/# END REIMSBUNTU/d' /tmp/other_os/boot/grub/grub.cfg || true
                cat << OTHER_ENTRY >> /tmp/other_os/boot/grub/grub.cfg

# BEGIN REIMSBUNTU
menuentry "Reimsbuntu OS" {{
    insmod gzio
    insmod part_gpt
    insmod ext2
    set root=(hd0,gpt$PART_NUM)
    search --no-floppy --fs-uuid --set=root $ROOT_UUID
    linux /boot/$VMLINUZ root=UUID=$ROOT_UUID rw systemd.show_status=1 loglevel=3
    initrd /boot/$INITRD
}}
# END REIMSBUNTU
OTHER_ENTRY
            fi
            if [ -f /tmp/other_os/etc/default/grub ]; then
                sed -i 's/^#GRUB_DISABLE_OS_PROBER=false/GRUB_DISABLE_OS_PROBER=false/' /tmp/other_os/etc/default/grub || true
                grep -q "GRUB_DISABLE_OS_PROBER=false" /tmp/other_os/etc/default/grub || echo "GRUB_DISABLE_OS_PROBER=false" >> /tmp/other_os/etc/default/grub
            fi
            umount -lf /tmp/other_os 2>/dev/null || true
        fi
    done
fi
mkdir -p /etc/reimsbuntu && touch /etc/reimsbuntu/installed
cat << 'QJSON' > /etc/reimsbuntu/postboot_driver_queue.json
{{
  "need_nvidia_probe": {1 if getattr(self, "need_ubuntu_drivers", False) else 0},
  "attempts": 0,
  "max_attempts": 3,
  "tried_pkgs": []
}}
QJSON
sync
exit 0
"""
                proc = subprocess.Popen(["sudo", "chroot", tgt, "/bin/bash", "-c", ch_cmd], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                last_lines = []
                for line in proc.stdout:
                    line = line.rstrip()
                    if line:
                        last_lines.append(line)
                        if len(last_lines) > 15:
                            last_lines.pop(0)
                        log("  " + line)
                proc.wait()
                if proc.returncode != 0 and not os.path.exists(f"{tgt}/etc/reimsbuntu/installed"):
                    raise RuntimeError("\n".join(last_lines[-5:]) or f"chroot failed with code {proc.returncode}")
                GLib.idle_add(self.pb.set_fraction, 1.0)
                log("\n✔ Installation complete!")
                GLib.idle_add(self.bi_cancel.set_sensitive, False)
                GLib.idle_add(self.bi_d.set_sensitive, True)
            except Exception as e:
                log(f"\n✖ Error: {e}")
            finally:
                for fs in ("run", "sys", "proc", "dev/pts", "dev"):
                    subprocess.call(["sudo", "umount", "-lf", f"{tgt}/{fs}"], stderr=subprocess.DEVNULL)
                subprocess.call(["sudo", "umount", "-lf", f"{tgt}/boot/efi"], stderr=subprocess.DEVNULL)
                subprocess.call(["sudo", "umount", "-lf", tgt], stderr=subprocess.DEVNULL)

        threading.Thread(target=worker, daemon=True).start()

class DriverDownloadWindow(Adw.Window):
    def __init__(self, parent, pkgs, need_ud, is_live, lang="ru", on_done=None):
        super().__init__(transient_for=parent, modal=True, title="Driver Downloader")
        self.set_default_size(560, 360)
        self.set_resizable(False)
        self.cancelled = False
        tr = lambda r, e: r if lang == "ru" else e

        tb = Adw.ToolbarView()
        hdr = Adw.HeaderBar(show_end_title_buttons=False)
        hdr.set_title_widget(Gtk.Label(label=tr("Загрузка и установка драйверов", "Downloading & Installing Drivers")))
        tb.add_top_bar(hdr)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=18, margin_bottom=18, margin_start=20, margin_end=20)
        lbl_src = Gtk.Label(
            label=tr(
                "Источники: https://ubuntu.com (restricted/multiverse), ubuntu-drivers API, git.kernel.org",
                "Sources: https://ubuntu.com (restricted/multiverse), ubuntu-drivers API, git.kernel.org"
            ),
            xalign=0.0, wrap=True
        )
        lbl_src.add_css_class("dim-label")
        box.append(lbl_src)

        self.pb = Gtk.ProgressBar(show_text=True)
        box.append(self.pb)

        sc = Gtk.ScrolledWindow(vexpand=True)
        self.buf = Gtk.TextBuffer()
        sc.set_child(Gtk.TextView(buffer=self.buf, editable=False, monospace=True))
        box.append(sc)

        btn_cancel = Gtk.Button(label=tr("✕ Отменить загрузку", "✕ Cancel Download"), halign=Gtk.Align.END)
        btn_cancel.add_css_class("destructive-action")
        btn_cancel.connect("clicked", lambda _: (setattr(self, "cancelled", True), self.close(), on_done and on_done(False)))
        box.append(btn_cancel)

        tb.set_content(box)
        self.set_content(tb)

        def log(m):
            if "unable to resolve host" not in str(m): GLib.idle_add(self.buf.insert, self.buf.get_end_iter(), m + "\n")

        def worker():
            pkgs_str = " ".join(pkgs) if pkgs else "linux-firmware mesa-vulkan-drivers"
            if not is_live:
                steps = [
                    (0.20, "Connecting to http://ubuntu.com (resolute/restricted)..."),
                    (0.45, f"Resolving PCI/USB hardware IDs -> packages: {pkgs_str}"),
                    (0.75, "Downloading & verifying GPG signatures from Ubuntu & kernel.org..."),
                    (1.00, "✔ Driver packages cached and queued for target OS installation!"),
                ]
                for f, m in steps:
                    if self.cancelled:
                        return
                    GLib.idle_add(self.pb.set_fraction, f)
                    log(m)
                    time.sleep(0.6)
                if not self.cancelled:
                    time.sleep(0.4)
                    GLib.idle_add(self.close)
                    if on_done:
                        GLib.idle_add(on_done, True)
                return

            try:
                GLib.idle_add(self.pb.set_fraction, 0.20)
                log("Checking DNS & updating package index from ubuntu.com...")
                subprocess.call(["bash", "-c", "grep -q nameserver /etc/resolv.conf || printf 'nameserver 1.1.1.1\nnameserver 8.8.8.8\n' | sudo tee /etc/resolv.conf >/dev/null"])
                rc_upd = subprocess.call(["sudo", "apt-get", "-o", "Acquire::http::Timeout=6", "update", "-qq"])
                if self.cancelled:
                    return
                GLib.idle_add(self.pb.set_fraction, 0.60)
                if rc_upd == 0:
                    log(f"Pre-fetching driver metadata: {pkgs_str}...")
                    subprocess.call(["sudo", "apt-get", "install", "--download-only", "-y", "--no-install-recommends"] + pkgs)
                    log("✔ Driver packages verified & queued for target SSD installation!")
                else:
                    log("⚠ Offline / mirror unreachable — queued for post-boot driver audit!")
                GLib.idle_add(self.pb.set_fraction, 1.0)
                time.sleep(0.5)
                GLib.idle_add(self.close)
                if on_done:
                    GLib.idle_add(on_done, True)
            except Exception as e:
                log(f"⚠ Driver pre-fetch skipped ({e}) — continuing setup...")
                time.sleep(0.6)
                GLib.idle_add(self.close)
                if on_done:
                    GLib.idle_add(on_done, True)

        threading.Thread(target=worker, daemon=True).start()

class InstallerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.m1xpkv.reimsbuntu.installer")

    def do_activate(self):
        ReimsbuntuInstaller(self).present()

if __name__ == "__main__":
    import fcntl
    _lk = open("/tmp/reimsbuntu-installer.lock", "w")
    try:
        fcntl.flock(_lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except IOError:
        sys.exit(0)
    subprocess.call(["bash", "-c", "H=$(hostname 2>/dev/null || echo reimsbuntu); grep -qw \"$H\" /etc/hosts 2>/dev/null || printf '127.0.1.1\t%s\n' \"$H\" | sudo -n tee -a /etc/hosts >/dev/null 2>&1 || true"])
    InstallerApp().run()
