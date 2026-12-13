# Reimsbuntu OS v1.3.0 (x86_64)

**Reimsbuntu OS** is a lightweight, high-performance autonomous Linux distribution based on **Ubuntu 26.04 LTS**, engineered specifically for running **macOS (Sonoma / Sequoia / Tahoe)** natively via **QEMU/KVM (`reims-ctl` / `reims-vgpu`)** alongside a custom **OLED GTK4 / Libadwaita Hardware & VM Control Shell**.

---

## ✨ Key Features

- **Custom OLED GTK4 / Libadwaita Control Shell:**
  - **macOS-Inspired Top Menu Bar:** Live active application indicator (`Browser`, `Terminal`, `macOS VM`, etc.) with one-click window actions (*Always on Top*, *Toggle Fullscreen*, *Minimize*, *Close*), quick tools, display brightness, Night Light color temperature, and hardware toggles (`HUD`, `TURBOBOOST`, `TGPU`).
  - **Unified Glass Pill Docks & Vector UI:** Crisp Adwaita symbolic vector icons inside floating dark glass capsules for bottom-left power controls (*Shutdown*, *Reboot*, *Suspend*) and bottom-right system tray (*Running Apps*, *Network*, *Battery %*, *Date & Time*, *Keyboard Layout*).
  - **Custom `Reimsbuntu-OLED` Window Theme:** Minimalist flat dark Openbox window borders with macOS-style traffic light controls (`#ff5f56`, `#ffbd2e`, `#27c93f`).
  - **Collapsible Telemetry & Hardware Sections:** Expandable/collapsible *Corner HUD Overlay*, *CPU Telemetry*, and *Keyboard Light* panels with persistent state and zero layout shift.
- **Full macOS Virtualization Suite (`reims-ctl` / `reims-vgpu`):**
  - **One-Click VM Lifecycle & Hardware Tuning:** Configure RAM, CPU cores, GPU passthrough (`VirGL` / `reims-vgpu`), display resolution, multi-monitor count, disk controller (`nvme`, `virtio`, `ahci`), audio backend (`pipewire`, `pa`, `alsa`), and USB device passthrough.
  - **Shared Drop (`~/MacOS-Share`):** Built-in zero-config HTTP file exchange server (`http://10.0.2.2:8899`) with dedicated toggle switch, instant folder shortcut, and bilingual setup guide for seamless two-way file transfers with macOS Safari.
  - **VM Snapshots (`qcow2`):** Save, restore, and delete disk snapshots with automatic snapshot size calculation directly from the sidebar.
  - **OpenCore Bootloader Updater:** Rebuild the VM's OpenCore image (`reims-ctl update-opencore`) in one click while preserving Mac serial numbers, MLB, and SystemUUID for iCloud/iMessage stability.
  - **Installer & Diagnostics Suite:** Attach/eject macOS `.dmg`/`.img`/`.iso` installers (`reims-ctl insert` / `eject`), inspect live QEMU boot logs, and export diagnostic bug-report ZIP archives to `~/Downloads`.
- **Hardware Telemetry & Thermal Control:**
  - **Real-Time Sensors & Fan Curves:** Live CPU/GPU temperatures, fan RPM/duty telemetry, custom thermal curves, Intel/AMD RAPL power limits (PL1/PL2), and per-key/zone RGB keyboard backlight control.
  - **Corner HUD Overlay:** Click-through X11 hardware overlay displaying live GPU/CPU load, clocks, TDP, network speed, RAM, and FPS with full X/Y positioning and opacity controls.
- **Built-In OTA Update Center:**
  - Instant over-the-air updates directly from GitHub (`v1.3.0` / `main`) without reinstalling the OS.

---

## 🚀 What's New & Updates in v1.3.0

### Major UI & Window Manager Redesign
- **macOS Top Bar Active App Switcher:** Replaced static header clock with a live active window tracker and popover menu (*Always on Top*, *Toggle Fullscreen*, *Minimize*, *Close*).
- **Unified Glass Capsule Docks & Vector Icons:** Redesigned both the bottom-left power dock and bottom-right system tray into dark translucent glass pills (`rgba(14, 17, 23, 0.94)`) using crisp monochrome Adwaita symbolic vector icons, moving the battery percentage indicator and formatted date (`DD Mon · HH:MM`) into the bottom tray.
- **`Reimsbuntu-OLED` Window Theme:** Introduced a native flat dark Openbox theme (`Reimsbuntu-OLED`) featuring 1px borders, taller OLED titlebars, and color-coded circular window buttons.
- **Collapsible Center Panels & Responsive Layout:** Made *Corner HUD Overlay*, *CPU Telemetry*, and *Keyboard Light* sections collapsible with persistent state; locked sidebar widths and added scrollable clearance (`76px`) on the right sidebar so lower controls never overlap the bottom tray on `1366×768` displays.

### New Functional Capabilities
- **Shared Drop (macOS HTTP File Exchange):** Added `/usr/local/bin/reimsbuntu-shared-drop` (`port 8899`) with a dedicated toggle switch, quick `📂` folder launcher (`~/MacOS-Share`), and `?` instruction dialog with one-click URL copy.
- **QCOW2 VM Snapshots Manager:** Added live snapshot creation (`+ Save`), rollback (`↺`), deletion (`✕`), and disk footprint display in the VM sidebar.
- **One-Click OpenCore Rebuild (`⚙ Update OpenCore`):** Added safe bootloader regeneration under *Update reims-ctl* with usage guidance to preserve Apple ID / iCloud serials.
- **Installer Mount/Eject & Diagnostics:** Added `💿 Mount` / `⏏ Eject` for `.dmg`/`.img` images, `📄 VM Logs` viewer, and `📦 Bug Report` ZIP exporter at the bottom of the VM sidebar.
- **Direct X11 Corner HUD Positioning:** Upgraded `cpu-hud` to move override-redirect windows directly via `XMoveWindow` with unrestricted negative/positive `X` and `Y` offsets.

---

## 🛠 Installation & OTA Updates

- **Fresh Install:** Flash `Reimsbuntu-1.3.0-x86_64.iso` to a USB drive (Rufus / BalenaEtcher / `dd`), boot in UEFI mode, and launch **Install Reimsbuntu** from the desktop.
- **Existing Users (OTA):** Open **Reimsbuntu Shell** and click **`↻ Update`** in the top-right corner to pull all v1.3.0 features and UI updates automatically.
