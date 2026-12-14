#!/usr/bin/env python3
import glob, os, subprocess, time

_HW_CACHE: tuple[float, dict] | None = None

def detect_hardware(force: bool = False) -> dict:
    global _HW_CACHE
    now = time.monotonic()
    if not force and _HW_CACHE is not None and (now - _HW_CACHE[0]) < 15.0:
        return _HW_CACHE[1]
    info = {
        "cpu_vendor": "unknown",
        "cpu_model": "Unknown CPU",
        "gpu_vendor": "unknown",
        "drm_card": None,
        "fan_backend": "none",
        "hwmon_fans": sorted(glob.glob("/sys/class/hwmon/hwmon*/fan*_input")),
        "hwmon_pwms": sorted(glob.glob("/sys/class/hwmon/hwmon*/pwm[0-9]")),
        "has_throttled": subprocess.call(["systemctl", "is-active", "--quiet", "throttled"]) == 0,
        "has_ryzenadj": subprocess.call(["which", "ryzenadj"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0,
    }
    try:
        for line in open("/proc/cpuinfo", encoding="utf-8", errors="ignore"):
            if line.startswith("vendor_id"):
                val = line.split(":", 1)[1].strip()
                if "Intel" in val: info["cpu_vendor"] = "intel"
                elif "AMD" in val: info["cpu_vendor"] = "amd"
            elif line.startswith("model name") and info["cpu_model"] == "Unknown CPU":
                info["cpu_model"] = line.split(":", 1)[1].strip()
    except Exception:
        pass

    for vpath in sorted(glob.glob("/sys/bus/pci/devices/*/vendor")):
        try:
            vid = open(vpath).read().strip().lower()
            cls = open(os.path.join(os.path.dirname(vpath), "class")).read().strip().lower()
            if cls.startswith("0x03"):
                if vid == "0x10de":
                    info["gpu_vendor"] = "nvidia"
                    break
                elif vid == "0x1002" and info["gpu_vendor"] != "nvidia":
                    info["gpu_vendor"] = "amd"
                elif vid == "0x8086" and info["gpu_vendor"] == "unknown":
                    info["gpu_vendor"] = "intel"
        except Exception:
            pass

    cards = sorted(glob.glob("/sys/class/drm/card[0-9]"))
    if cards:
        info["drm_card"] = cards[0]

    if os.path.exists("/proc/acpi/ibm/fan"):
        info["fan_backend"] = "thinkpad_acpi"
    elif subprocess.call(["which", "asusctl"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        info["fan_backend"] = "asusctl"
    elif info["hwmon_pwms"] or info["hwmon_fans"]:
        info["fan_backend"] = "hwmon"

    _HW_CACHE = (now, info)
    return info

def _turbo_paths():
    import glob
    p_intel = "/sys/devices/system/cpu/intel_pstate/no_turbo"
    p_amd = "/sys/devices/system/cpu/cpufreq/boost"
    pols = sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*/boost"))
    return p_intel, p_amd, pols

def has_turbo_support() -> bool:
    p_intel, p_amd, pols = _turbo_paths()
    return os.path.exists(p_intel) or os.path.exists(p_amd) or bool(pols)

def set_turbo_boost(enabled: bool) -> bool:
    import subprocess
    p_intel, p_amd, pols = _turbo_paths()
    ok = False
    if os.path.exists(p_intel):
        val = "0\n" if enabled else "1\n"
        rc = subprocess.run(["sudo", "-n", "/usr/bin/tee", p_intel], input=val.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        ok = (rc == 0)
        if os.path.exists("/etc/systemd/system/throttled.service") or os.path.exists("/usr/lib/systemd/system/throttled.service"):
            act = "start" if enabled else "stop"
            subprocess.Popen(["sudo", "-n", "/usr/bin/systemctl", act, "throttled"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif os.path.exists(p_amd):
        val = "1\n" if enabled else "0\n"
        rc = subprocess.run(["sudo", "-n", "/usr/bin/tee", p_amd], input=val.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        ok = (rc == 0)
    elif pols:
        val = "1\n" if enabled else "0\n"
        for pol in pols:
            rc = subprocess.run(["sudo", "-n", "/usr/bin/tee", pol], input=val.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
            if rc == 0:
                ok = True
    return ok

def get_turbo_boost() -> bool:
    p_intel, p_amd, pols = _turbo_paths()
    if os.path.exists(p_intel):
        try:
            return open(p_intel).read().strip() == "0"
        except Exception:
            pass
    if os.path.exists(p_amd):
        try:
            return open(p_amd).read().strip() == "1"
        except Exception:
            pass
    if pols:
        try:
            return open(pols[0]).read().strip() == "1"
        except Exception:
            pass
    return True

def set_power_limits(pl1_w: int, pl2_w: int) -> None:
    hw = detect_hardware()
    # 1. AMD Ryzen (ryzenadj + powercap fallback)
    if hw["cpu_vendor"] == "amd":
        if hw["has_ryzenadj"]:
            subprocess.Popen(
                ["sudo", "-n", "ryzenadj", f"--stapm-limit={pl1_w*1000}", f"--slow-limit={pl1_w*1000}", f"--fast-limit={pl2_w*1000}"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        for base in ("/sys/class/powercap/amd-rapl:0", "/sys/class/powercap/intel-rapl:0"):
            for idx, w in ((0, pl1_w), (1, pl2_w)):
                c = f"{base}/constraint_{idx}_power_limit_uw"
                if os.path.exists(c):
                    subprocess.run(["sudo", "-n", "tee", c], input=str(w * 1_000_000).encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return

    # 2. Intel (мгновенная запись в RAPL + обновление /etc/throttled.conf при наличии)
    for idx, w in ((0, pl1_w), (1, pl2_w)):
        c = f"/sys/class/powercap/intel-rapl:0/constraint_{idx}_power_limit_uw"
        if os.path.exists(c):
            subprocess.run(["sudo", "-n", "tee", c], input=str(w * 1_000_000).encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if hw["has_throttled"] or os.path.exists("/etc/throttled.conf"):
        cfg = (
            f"[GENERAL]\nEnabled: True\nSysfs_Power_Path: /sys/class/powercap/intel-rapl:0\n\n"
            f"[AC]\nUpdate_Rate_s: 5\nPL1_TDP_W: {pl1_w}\nPL1_Duration_s: 28\nPL2_TDP_W: {pl2_w}\nPL2_Duration_S: 0.002\n\n"
            f"[BATTERY]\nUpdate_Rate_s: 30\nPL1_TDP_W: {min(pl1_w, 25)}\nPL1_Duration_s: 28\nPL2_TDP_W: {min(pl2_w, 35)}\nPL2_Duration_S: 0.002\n"
        )
        subprocess.run(["sudo", "-n", "tee", "/etc/throttled.conf"], input=cfg.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.Popen(["sudo", "-n", "systemctl", "restart", "throttled"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def set_gpu_performance(locked_mhz: int) -> None:
    hw = detect_hardware()
    if hw["gpu_vendor"] == "nvidia":
        if locked_mhz > 0:
            subprocess.Popen(["sudo", "-n", "nvidia-smi", "-lgc", f"300,{locked_mhz}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["sudo", "-n", "nvidia-smi", "-rgc"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif hw["gpu_vendor"] == "amd" and hw["drm_card"]:
        dpm = os.path.join(hw["drm_card"], "device", "power_dpm_force_performance_level")
        if os.path.exists(dpm):
            val = b"high" if locked_mhz > 0 else b"auto"
            subprocess.run(["sudo", "-n", "tee", dpm], input=val, stdout=subprocess.DEVNULL)
    elif hw["gpu_vendor"] == "intel" and hw["drm_card"]:
        mx = os.path.join(hw["drm_card"], "gt_max_freq_mhz")
        if os.path.exists(mx) and locked_mhz > 0:
            subprocess.run(["sudo", "-n", "tee", mx], input=str(locked_mhz).encode(), stdout=subprocess.DEVNULL)

def set_fan_profile(mode: str) -> bool:
    hw = detect_hardware()
    b = hw["fan_backend"]
    if b == "thinkpad_acpi":
        lv_map = {"quiet": b"level 1", "balanced": b"level auto", "performance": b"level 5", "max": b"level full-speed", "firmware": b"level auto"}
        return subprocess.run(["sudo", "-n", "tee", "/proc/acpi/ibm/fan"], input=lv_map.get(mode, b"level auto"), stdout=subprocess.DEVNULL).returncode == 0
    if b == "asusctl":
        pr_map = {"quiet": "Quiet", "balanced": "Balanced", "performance": "Performance", "max": "Performance", "firmware": "Balanced"}
        return subprocess.call(["asusctl", "profile", "-P", pr_map.get(mode, "Balanced")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    if b == "hwmon" and hw["hwmon_pwms"]:
        pwm_map = {"quiet": 80, "balanced": 140, "performance": 200, "max": 255}
        for pwm in hw["hwmon_pwms"]:
            en = f"{pwm}_enable"
            if mode == "firmware":
                if os.path.exists(en): subprocess.run(["sudo", "-n", "tee", en], input=b"2", stdout=subprocess.DEVNULL)
            else:
                if os.path.exists(en): subprocess.run(["sudo", "-n", "tee", en], input=b"1", stdout=subprocess.DEVNULL)
                subprocess.run(["sudo", "-n", "tee", pwm], input=str(pwm_map.get(mode, 140)).encode(), stdout=subprocess.DEVNULL)
        return True
    return False

def read_fan_rpms() -> tuple:
    hw = detect_hardware()
    if hw["fan_backend"] == "thinkpad_acpi":
        try:
            for l in open("/proc/acpi/ibm/fan"):
                if l.startswith("speed:"):
                    return int(l.split(":")[1].strip()), None
        except Exception:
            pass
    rpms = []
    for f in hw["hwmon_fans"][:2]:
        try: rpms.append(int(open(f).read().strip()))
        except Exception: pass
    return (rpms[0] if len(rpms) >= 1 else None), (rpms[1] if len(rpms) >= 2 else None)

def has_laptop_backlight() -> bool:
    return len(glob.glob("/sys/class/backlight/*/brightness")) > 0

def has_battery() -> bool:
    return len(glob.glob("/sys/class/power_supply/BAT*")) > 0

def set_display_brightness(pct: int) -> None:
    pct = max(5, min(100, int(pct)))
    if has_laptop_backlight():
        subprocess.Popen(["brightnessctl", "set", f"{pct}%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif subprocess.call(["which", "ddcutil"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        subprocess.Popen(["sudo", "-n", "ddcutil", "--noverify", "setvcp", "10", str(pct)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def _kbd_led_dir() -> str | None:
    leds = sorted(glob.glob("/sys/class/leds/*kbd_backlight*"))
    return leds[0] if leds else None

def get_keyboard_state() -> tuple[bool, int, int, int, int] | None:
    led = _kbd_led_dir()
    if led:
        try:
            cur = int(open(f"{led}/brightness").read().strip())
            mx = max(1, int(open(f"{led}/max_brightness").read().strip()))
            pct = max(0, min(100, round(cur * 100 / mx)))
            r, g, b = 255, 255, 255
            mi = f"{led}/multi_intensity"
            if os.path.exists(mi):
                parts = open(mi).read().strip().split()
                if len(parts) >= 3:
                    r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
            return (cur > 0, r, g, b, pct if cur > 0 else 100)
        except Exception:
            pass
    if subprocess.call(["which", "asusctl"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        return (True, 255, 255, 255, 100)
    return None

def set_keyboard_brightness_hw(percent: int) -> bool:
    pct = max(0, min(100, int(percent)))
    led = _kbd_led_dir()
    if led:
        try:
            mx = max(1, int(open(f"{led}/max_brightness").read().strip()))
            val = max(0, min(mx, round(pct * mx / 100)))
            return subprocess.run(["sudo", "-n", "tee", f"{led}/brightness"], input=str(val).encode(), stdout=subprocess.DEVNULL).returncode == 0
        except Exception:
            pass
    if subprocess.call(["which", "asusctl"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        lvl = "off" if pct == 0 else ("low" if pct <= 35 else ("med" if pct <= 70 else "high"))
        return subprocess.call(["asusctl", "-k", lvl], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    return False

def set_keyboard_color_hw(r: int, g: int, b: int) -> bool:
    led = _kbd_led_dir()
    if led and os.path.exists(f"{led}/multi_intensity"):
        return subprocess.run(["sudo", "-n", "tee", f"{led}/multi_intensity"], input=f"{int(r)} {int(g)} {int(b)}".encode(), stdout=subprocess.DEVNULL).returncode == 0
    if subprocess.call(["which", "asusctl"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        hex_c = f"{int(r):02x}{int(g):02x}{int(b):02x}"
        return subprocess.call(["asusctl", "led-mode", "static", "-c", hex_c], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    return False
