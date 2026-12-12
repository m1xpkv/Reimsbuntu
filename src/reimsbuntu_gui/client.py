"""Hybrid hardware client for Reimsbuntu 1.1-beta.

Connects to the system D-Bus daemon (reimsbuntu / gigactl) when available, and
seamlessly falls back to direct Linux kernel interfaces (hwmon, platform_profile,
power-profiles-daemon, asusctl, thinkpad_acpi, nvidia-smi) via ``hw_backend``
so the UI works out of the box on any laptop or desktop without requiring a
vendor-specific root daemon.
"""
from __future__ import annotations

import glob
import os
import subprocess
from dataclasses import dataclass
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

from . import errors, hw_backend

BUS_NAMES = (
    "io.github.m1xpkv.reimsbuntu",
    "io.github.smairio.gigactl",
)
OBJECT_PATHS = {
    "io.github.m1xpkv.reimsbuntu": ("/io/github/m1xpkv/reimsbuntu", "io.github.m1xpkv.reimsbuntu.Control"),
    "io.github.smairio.gigactl": ("/io/github/smairio/gigactl", "io.github.smairio.gigactl.Control"),
}


@dataclass(frozen=True)
class Telemetry:
    """One poll from the daemon or local sysfs/hwmon sensors."""
    cpu_temp: int
    gpu_temp: int
    fan1_rpm: int
    fan2_rpm: int
    fan1_duty_pct: int
    fan2_duty_pct: int

    @classmethod
    def from_tuple(cls, values) -> Telemetry:
        if len(values) != 6:
            raise ValueError(f"expected 6 telemetry fields, got {len(values)}")
        return cls(*(int(v) for v in values))


@dataclass(frozen=True)
class KeyboardSnapshot:
    enabled: bool
    r: int
    g: int
    b: int
    brightness_pct: int

    @classmethod
    def from_tuple(cls, values) -> KeyboardSnapshot:
        if len(values) != 5:
            raise ValueError(f"expected 5 keyboard fields, got {len(values)}")
        enabled, r, g, b, pct = values
        return cls(bool(enabled), int(r), int(g), int(b), int(pct))

    @property
    def rgb(self) -> tuple[int, int, int]:
        return (self.r, self.g, self.b)


@dataclass(frozen=True)
class CurveSnapshot:
    linked: bool
    cpu: list[tuple[int, int]]
    gpu: list[tuple[int, int]]

    @classmethod
    def from_tuple(cls, values) -> CurveSnapshot:
        if len(values) != 3:
            raise ValueError(f"expected 3 curve fields, got {len(values)}")
        linked, cpu, gpu = values
        return cls(
            bool(linked),
            [(int(t), int(d)) for t, d in cpu],
            [(int(t), int(d)) for t, d in gpu],
        )


def _read_cpu_temp() -> int:
    preferred = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz")
    by_name: dict[str, int] = {}
    for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        try:
            name = open(os.path.join(hw, "name"), encoding="utf-8").read().strip().lower()
        except Exception:
            continue
        for tfile in sorted(glob.glob(os.path.join(hw, "temp*_input"))):
            try:
                val = int(open(tfile).read().strip()) // 1000
                if 5 <= val <= 130:
                    by_name.setdefault(name, val)
                    break
            except Exception:
                pass
    for key in preferred:
        if key in by_name:
            return by_name[key]
    return next(iter(by_name.values()), 0)


def _read_gpu_temp() -> int:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=0.5,
        ).strip()
        if out:
            return int(out.splitlines()[0].strip())
    except Exception:
        pass
    for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        try:
            name = open(os.path.join(hw, "name"), encoding="utf-8").read().strip().lower()
            if name in ("amdgpu", "nouveau", "i915", "xe"):
                tfile = os.path.join(hw, "temp1_input")
                if os.path.exists(tfile):
                    return int(open(tfile).read().strip()) // 1000
        except Exception:
            pass
    return 0


def _read_pwm_duties() -> tuple[int, int]:
    duties: list[int] = []
    for pwm in sorted(glob.glob("/sys/class/hwmon/hwmon*/pwm[0-9]"))[:2]:
        try:
            raw = int(open(pwm).read().strip())
            duties.append(max(0, min(100, round(raw * 100 / 255))))
        except Exception:
            pass
    return (duties[0] if len(duties) >= 1 else 0), (duties[1] if len(duties) >= 2 else 0)


def _detect_system_profile() -> str:
    pp = "/sys/firmware/acpi/platform_profile"
    if os.path.exists(pp):
        try:
            val = open(pp, encoding="utf-8").read().strip().lower()
            if "quiet" in val or "low" in val:
                return "quiet"
            if "perf" in val:
                return "performance"
            return "balanced"
        except Exception:
            pass
    try:
        out = subprocess.check_output(["powerprofilesctl", "get"], stderr=subprocess.DEVNULL, text=True, timeout=0.5).strip()
        if out == "power-saver":
            return "quiet"
        if out == "performance":
            return "performance"
        if out == "balanced":
            return "balanced"
    except Exception:
        pass
    return "balanced"


def _apply_system_profile(mode: str) -> bool:
    applied = hw_backend.set_fan_profile(mode)
    pp_map = {"quiet": "quiet", "balanced": "balanced", "performance": "performance", "max": "performance", "firmware": "balanced"}
    pp = "/sys/firmware/acpi/platform_profile"
    if os.path.exists(pp):
        try:
            res = subprocess.run(["sudo", "-n", "tee", pp], input=pp_map.get(mode, "balanced").encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                applied = True
        except Exception:
            pass
    ppd_map = {"quiet": "power-saver", "balanced": "balanced", "performance": "performance", "max": "performance", "firmware": "balanced"}
    try:
        if subprocess.call(["powerprofilesctl", "set", ppd_map.get(mode, "balanced")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
            applied = True
    except Exception:
        pass
    return applied


class DaemonClient:
    """Hybrid hardware backend: uses system D-Bus daemon if active, otherwise
    polls native Linux sensors (hwmon/nvidia-smi) and controls profiles via
    hw_backend / platform_profile / powerprofilesctl."""

    def __init__(
        self,
        on_telemetry: Callable[[Telemetry], None] | None = None,
        on_availability: Callable[[bool], None] | None = None,
        on_state: Callable[[], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self._on_telemetry = on_telemetry
        self._on_availability = on_availability
        self._on_state = on_state
        self._on_error = on_error
        self._proxy: Gio.DBusProxy | None = None
        self._bus_idx = 0
        self._fallback_timer: int | None = None
        self._fallback_profile: str = _detect_system_profile()
        self._fallback_curves: CurveSnapshot = CurveSnapshot(
            linked=True,
            cpu=[(40, 25), (55, 45), (70, 70), (85, 100)],
            gpu=[(40, 25), (55, 45), (70, 70), (85, 100)],
        )
        self._last_telemetry: Telemetry | None = None

    def start(self) -> None:
        self._try_next_bus()

    def _try_next_bus(self) -> None:
        if self._bus_idx >= len(BUS_NAMES):
            self._enable_fallback_mode()
            return
        bus_name = BUS_NAMES[self._bus_idx]
        obj_path, iface = OBJECT_PATHS[bus_name]
        Gio.DBusProxy.new_for_bus(
            Gio.BusType.SYSTEM,
            Gio.DBusProxyFlags.NONE,
            None,
            bus_name,
            obj_path,
            iface,
            None,
            self._on_proxy_ready,
        )

    def _on_proxy_ready(self, _source, result) -> None:
        try:
            proxy = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error:
            self._bus_idx += 1
            self._try_next_bus()
            return

        if proxy.get_name_owner():
            self._proxy = proxy
            self._proxy.connect("g-signal", self._on_signal)
            self._proxy.connect("notify::g-name-owner", lambda *_: self._on_owner_changed())
            self._proxy.connect("g-properties-changed", self._on_properties_changed)
            self._notify_availability()
            self._notify_state()
        else:
            self._bus_idx += 1
            self._try_next_bus()

    def _on_owner_changed(self) -> None:
        if not self._dbus_available():
            self._proxy = None
            self._enable_fallback_mode()
        else:
            self._notify_availability()

    def _enable_fallback_mode(self) -> None:
        if self._fallback_timer is None:
            self._poll_fallback()
            self._fallback_timer = GLib.timeout_add_seconds(2, self._poll_fallback)
        self._notify_availability()
        self._notify_state()

    def _poll_fallback(self) -> bool:
        if self._dbus_available():
            self._fallback_timer = None
            return False
        cpu_t = _read_cpu_temp()
        gpu_t = _read_gpu_temp()
        fan1, fan2 = hw_backend.read_fan_rpms()
        duty1, duty2 = _read_pwm_duties()
        t = Telemetry(
            cpu_temp=cpu_t,
            gpu_temp=gpu_t,
            fan1_rpm=fan1 or 0,
            fan2_rpm=fan2 or 0,
            fan1_duty_pct=duty1,
            fan2_duty_pct=duty2,
        )
        self._last_telemetry = t
        if self._fallback_profile == "custom":
            temp = max(cpu_t or 50, gpu_t or 50)
            duty = self._interpolate_duty(self._fallback_curves.cpu, temp)
            self._apply_custom_pwm(duty)
        self._safe("telemetry", self._on_telemetry, t)
        return True

    def _dbus_available(self) -> bool:
        return bool(self._proxy and self._proxy.get_name_owner())

    @property
    def available(self) -> bool:
        return self._dbus_available() or self._fallback_timer is not None

    def _safe(self, what: str, callback, *args) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception as exc:
            print(f"reimsbuntu-gui: {what} handler failed: {exc}", flush=True)

    def _notify_availability(self) -> None:
        self._safe("availability", self._on_availability, self.available)

    def _notify_state(self) -> None:
        self._safe("state", self._on_state)

    def _on_properties_changed(self, _proxy, _changed, _invalidated) -> None:
        self._notify_state()

    def active_profile(self) -> str | None:
        if self._dbus_available():
            v = self._proxy.get_cached_property("ActiveProfile")
            return v.get_string() if v is not None else None
        return self._fallback_profile

    def ec_status(self) -> str:
        if self._dbus_available():
            v = self._proxy.get_cached_property("EcStatus")
            return v.get_string() if v is not None else ""
        return ""

    def curves(self) -> CurveSnapshot | None:
        if self._dbus_available():
            v = self._proxy.get_cached_property("Curves")
            if v is None:
                return None
            try:
                return CurveSnapshot.from_tuple(v.unpack())
            except (ValueError, TypeError) as exc:
                print(f"reimsbuntu-gui: bad Curves property: {exc}", flush=True)
                return None
        return self._fallback_curves

    def keyboard_state(self) -> KeyboardSnapshot | None:
        if self._dbus_available():
            v = self._proxy.get_cached_property("KeyboardState")
            if v is None:
                return None
            try:
                return KeyboardSnapshot.from_tuple(v.unpack())
            except (ValueError, TypeError) as exc:
                print(f"reimsbuntu-gui: bad KeyboardState property: {exc}", flush=True)
                return None
        hw_kbd = hw_backend.get_keyboard_state()
        return KeyboardSnapshot(*hw_kbd) if hw_kbd is not None else None

    def turbo_state(self) -> tuple[bool, bool] | None:
        if self._dbus_available():
            avail = self._proxy.get_cached_property("TurboAvailable")
            enabled = self._proxy.get_cached_property("TurboBoost")
            if avail is None or enabled is None:
                return None
            return (avail.get_boolean(), enabled.get_boolean())
        has_turbo = os.path.exists("/sys/devices/system/cpu/intel_pstate/no_turbo") or os.path.exists("/sys/devices/system/cpu/cpufreq/boost")
        return (has_turbo, hw_backend.get_turbo_boost())

    def set_turbo_boost(self, enabled: bool) -> None:
        if self._dbus_available():
            self._call("SetTurboBoost", GLib.Variant("(b)", (enabled,)))
        else:
            hw_backend.set_turbo_boost(enabled)
            self._notify_state()

    def set_profile(self, name: str) -> None:
        if self._dbus_available():
            self._call("SetProfile", GLib.Variant("(s)", (name,)))
        else:
            self._fallback_profile = name
            _apply_system_profile(name)
            self._notify_state()

    def restore_firmware(self) -> None:
        if self._dbus_available():
            self._call("RestoreFirmware", None)
        else:
            self._fallback_profile = "firmware"
            _apply_system_profile("firmware")
            self._notify_state()

    def set_curve(self, which: str, points: list[tuple[int, int]], linked: bool) -> None:
        if self._dbus_available():
            self._call("SetCurve", GLib.Variant("(sa(uu)b)", (which, points, linked)))
        else:
            cpu_pts = points if which in ("cpu", "both") else self._fallback_curves.cpu
            gpu_pts = points if which in ("gpu", "both") or linked else self._fallback_curves.gpu
            self._fallback_curves = CurveSnapshot(linked=linked, cpu=cpu_pts, gpu=gpu_pts)
            self._fallback_profile = "custom"
            temp = max(
                self._last_telemetry.cpu_temp if self._last_telemetry else 50,
                self._last_telemetry.gpu_temp if self._last_telemetry else 50,
            )
            duty = self._interpolate_duty(cpu_pts, temp)
            self._apply_custom_pwm(duty)
            self._notify_state()

    @staticmethod
    def _interpolate_duty(points: list[tuple[int, int]], temp: int) -> int:
        if not points:
            return 50
        pts = sorted(points)
        if temp <= pts[0][0]:
            return pts[0][1]
        if temp >= pts[-1][0]:
            return pts[-1][1]
        for (t0, d0), (t1, d1) in zip(pts, pts[1:]):
            if t0 <= temp <= t1 and t1 > t0:
                ratio = (temp - t0) / (t1 - t0)
                return round(d0 + ratio * (d1 - d0))
        return pts[-1][1]

    @staticmethod
    def _apply_custom_pwm(duty_pct: int) -> None:
        hw = hw_backend.detect_hardware()
        pwm_val = max(0, min(255, round(duty_pct * 255 / 100)))
        for pwm in hw.get("hwmon_pwms", []):
            en = f"{pwm}_enable"
            if os.path.exists(en):
                subprocess.run(["sudo", "-n", "tee", en], input=b"1", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["sudo", "-n", "tee", pwm], input=str(pwm_val).encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def set_keyboard_color(self, r: int, g: int, b: int) -> None:
        if self._dbus_available():
            self._call("SetKeyboardColor", GLib.Variant("(uuu)", (r, g, b)))
        else:
            hw_backend.set_keyboard_color_hw(r, g, b)
            self._notify_state()

    def set_keyboard_brightness(self, percent: int) -> None:
        if self._dbus_available():
            self._call("SetKeyboardBrightness", GLib.Variant("(u)", (percent,)))
        else:
            self._last_kbd_pct = max(10, int(percent))
            hw_backend.set_keyboard_brightness_hw(percent)
            self._notify_state()

    def set_keyboard_enabled(self, on: bool) -> None:
        if self._dbus_available():
            self._call("SetKeyboardEnabled", GLib.Variant("(b)", (on,)))
        else:
            pct = getattr(self, "_last_kbd_pct", 100) if on else 0
            hw_backend.set_keyboard_brightness_hw(pct)
            self._notify_state()

    def _call(self, method: str, params: GLib.Variant | None) -> None:
        if not self._dbus_available():
            self._report(errors.NO_DAEMON)
            return
        self._proxy.call(method, params, Gio.DBusCallFlags.NONE, -1, None, self._on_call_done, method)

    def _on_call_done(self, proxy, result, method) -> None:
        try:
            proxy.call_finish(result)
        except GLib.Error as exc:
            self._report(errors.human_message(exc.message))
        except Exception as exc:
            print(f"reimsbuntu-gui: {method} failed oddly: {exc}", flush=True)
            self._report(errors.human_message(""))

    def _report(self, message: str) -> None:
        if self._on_error:
            self._on_error(message)
        else:
            print(f"reimsbuntu-gui: {message}", flush=True)

    def _on_signal(self, _proxy, _sender, signal_name, params) -> None:
        if signal_name != "Telemetry":
            return
        self._safe("telemetry", self._deliver_telemetry, params)

    def _deliver_telemetry(self, params) -> None:
        if self._on_telemetry:
            self._on_telemetry(Telemetry.from_tuple(params.unpack()))
