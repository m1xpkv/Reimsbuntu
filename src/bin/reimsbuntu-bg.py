#!/usr/bin/env python3
import subprocess, cairo

W, H = 1920, 1080
OUT = "/tmp/reimsbuntu_wallpaper.png"

surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
cr = cairo.Context(surf)

pat = cairo.LinearGradient(0, 0, W, H)
pat.add_color_stop_rgb(0.0, 0.055, 0.058, 0.072)
pat.add_color_stop_rgb(1.0, 0.035, 0.038, 0.048)
cr.set_source(pat)
cr.paint()

lines = [
    ("Reimsbuntu — Hotkeys", True),
    ("Ctrl + Alt + G   Open Reimsbuntu", False),
    ("Ctrl + Alt + K   Force Kill Tahoe VM", False),
    ("Ctrl + Alt + T   Open Terminal", False),
]

x = W - 440
y = H - 180

cr.set_source_rgba(1.0, 1.0, 1.0, 0.04)
cr.rectangle(x - 18, y - 28, 415, 148)
cr.fill()

for text, is_hdr in lines:
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if is_hdr else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(14 if is_hdr else 13)
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.55 if is_hdr else 0.35)
    cr.move_to(x, y)
    cr.show_text(text)
    y += 26

surf.write_to_png(OUT)

for cmd in (["feh", "--bg-fill", OUT], ["xloadimage", "-onroot", "-fullscreen", OUT]):
    if subprocess.call(["which", cmd[0]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        subprocess.call(cmd)
        break
else:

    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import Gdk, GdkPixbuf
    scr = Gdk.Screen.get_default()
    if scr:
        root = scr.get_root_window()
        pb = GdkPixbuf.Pixbuf.new_from_file(OUT)
        surf_x = Gdk.cairo_surface_create_from_pixbuf(pb, 1, root)
        root.set_background_pattern(cairo.SurfacePattern(surf_x))
        root.clear()
        Gdk.flush()
