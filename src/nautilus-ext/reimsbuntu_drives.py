import os, json, shutil, subprocess, urllib.parse, gi
gi.require_version("Nautilus", "4.1")
from gi.repository import GObject, Nautilus

DRIVE_DIR = os.path.expanduser("~/.local/share/reimsbuntu/Drives")
ICON_DIR = os.path.expanduser("~/.local/share/reimsbuntu/DriveIcons")
SVG_NS = "http://" + "www.w3.org" + "/2000/svg"

def _fmt_bytes(b: int) -> str:
    if not b or b <= 0:
        return "0 ГБ"
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if b < 1024.0:
            return f"{b:.1f} {unit}"
        b /= 1024.0
    return f"{b:.1f} ПБ"

def _render_drive_svg(pname: str, pct: float, top_text: str, sub_text: str, is_unalloc: bool = False) -> str:
    os.makedirs(ICON_DIR, exist_ok=True)
    svg_path = os.path.join(ICON_DIR, f"{pname}.svg")
    pct = max(0.0, min(100.0, pct))
    fill_w = int(round((pct / 100.0) * 68))
    bar_color = "#64748b" if is_unalloc else ("#ef4444" if pct >= 90 else ("#f59e0b" if pct >= 75 else "#38bdf8"))
    dash = 'stroke-dasharray="5,4"' if is_unalloc else ""
    svg = f'''<svg xmlns="{SVG_NS}" width="96" height="96" viewBox="0 0 96 96">
  <rect x="8" y="14" width="80" height="68" rx="12" fill="#1e293b" stroke="#475569" stroke-width="2.5" {dash}/>
  <circle cx="19" cy="28" r="3.5" fill="{bar_color}"/>
  <text x="53" y="32" font-family="system-ui,-apple-system,sans-serif" font-size="11" font-weight="800" fill="#f8fafc" text-anchor="middle">{top_text}</text>
  <text x="48" y="47" font-family="system-ui,-apple-system,sans-serif" font-size="8.5" font-weight="600" fill="#94a3b8" text-anchor="middle">{sub_text}</text>
  <rect x="14" y="56" width="68" height="11" rx="5.5" fill="#0f172a"/>
  <rect x="14" y="56" width="{fill_w}" height="11" rx="5.5" fill="{bar_color}"/>
</svg>'''
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg)
    return svg_path

def sync_drives_view():
    os.makedirs(DRIVE_DIR, exist_ok=True)
    expected = set()
    try:
        out = subprocess.check_output(
            ["lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,FSTYPE,LABEL,SIZE,FSUSED,FSAVAIL,MOUNTPOINT,PARTTYPENAME"],
            stderr=subprocess.DEVNULL
        ).decode("utf-8")
        data = json.loads(out)
    except Exception:
        return

    for dev in data.get("blockdevices", []):
        disk_name = dev.get("name", "")
        if dev.get("type") != "disk" or disk_name.startswith(("zram", "loop", "ram")):
            continue
        disk_size = int(dev.get("size") or 0)
        parts = dev.get("children") or []
        used_by_parts = 0

        for idx, p in enumerate(parts, 1):
            if p.get("type") != "part":
                continue
            psize = int(p.get("size") or 0)
            used_by_parts += psize
            pname = p.get("name", "")
            ppath = p.get("path", f"/dev/{pname}")
            fstype = (p.get("fstype") or "RAW").upper()
            label = p.get("label") or ("Lubuntu" if pname == "nvme0n1p5" else (p.get("parttypename") or f"Раздел {idx}"))
            mp = p.get("mountpoint") or ""
            fsused = int(p.get("fsused") or 0)
            fsavail = int(p.get("fsavail") or 0)

            if mp:
                pct = (fsused / psize * 100.0) if psize > 0 else 0.0
                svg_icon = _render_drive_svg(pname, pct, f"{int(round(pct))}%", f"{_fmt_bytes(fsavail)} своб.")
                name = f"{label} ({pname})"
                expected.add(name)
                fpath = os.path.join(DRIVE_DIR, name)
                if os.path.lexists(fpath) and os.readlink(fpath) != mp:
                    os.unlink(fpath)
                if not os.path.lexists(fpath):
                    os.symlink(mp, fpath)
                subprocess.call(["gio", "set", "-t", "string", fpath, "metadata::custom-icon", f"file://{svg_icon}"], stderr=subprocess.DEVNULL)
            else:
                svg_icon = _render_drive_svg(pname, 0.0, fstype, _fmt_bytes(psize))
                name = f"{label} ({pname}).desktop"
                expected.add(name)
                fpath = os.path.join(DRIVE_DIR, name)
                exec_cmd = f'bash -c \'udisksctl mount -b "{ppath}"; MP=$(lsblk -no MOUNTPOINT "{ppath}" | head -n1); [ -n "$MP" ] && nautilus "$MP" || gnome-disks\''
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(f"[Desktop Entry]\nType=Application\nName={label} ({pname})\nIcon={svg_icon}\nExec={exec_cmd}\nTerminal=false\n")
                os.chmod(fpath, 0o755)
                subprocess.call(["gio", "set", "-t", "string", fpath, "metadata::trusted", "true"], stderr=subprocess.DEVNULL)

        unalloc = disk_size - used_by_parts
        if unalloc > 64 * 1024 * 1024:
            svg_icon = _render_drive_svg(f"{disk_name}_unalloc", 0.0, "Свободно", _fmt_bytes(unalloc), is_unalloc=True)
            name = f"Незанятое пространство ({disk_name}).desktop"
            expected.add(name)
            fpath = os.path.join(DRIVE_DIR, name)
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(f"[Desktop Entry]\nType=Application\nName=Незанятое пространство ({disk_name})\nIcon={svg_icon}\nExec=gnome-disks\nTerminal=false\n")
            os.chmod(fpath, 0o755)
            subprocess.call(["gio", "set", "-t", "string", fpath, "metadata::trusted", "true"], stderr=subprocess.DEVNULL)

    for old in os.listdir(DRIVE_DIR):
        if old not in expected:
            full_p = os.path.join(DRIVE_DIR, old)
            try:
                os.unlink(full_p)
            except Exception:
                shutil.rmtree(full_p, ignore_errors=True)

class ReimsbuntuDrivesExtension(GObject.GObject, Nautilus.InfoProvider, Nautilus.MenuProvider):
    def __init__(self):
        super().__init__()
        sync_drives_view()

    def update_file_info(self, file_info):
        uri = file_info.get_uri()
        if uri and "reimsbuntu/Drives" in urllib.parse.unquote(uri):
            sync_drives_view()
        return Nautilus.OperationResult.COMPLETE

    def get_background_items(self, *args):
        sync_drives_view()
        item = Nautilus.MenuItem(
            name="ReimsbuntuDrives::Refresh",
            label="🔄 Обновить список дисков и разделов",
            tip="Пересканировать диски и незанятое пространство"
        )
        item.connect("activate", lambda _m: sync_drives_view())
        return [item]
