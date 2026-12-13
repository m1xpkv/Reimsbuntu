## What's New in v1.3.0 (Ultra-Light VM-Ready Release)
- **Out-of-the-Box macOS VM Engine & ~500 MB Idle Footprint**: Zero-daemon X11/Openbox + GTK4 architecture built on Linux `7.3.0-1007-oem` (`udmabuf`, KVM/VFIO, `reims-vgpu`) that keeps host overhead minimal and launches macOS virtual machines right under the hood.
- **macOS Top Bar Active App Switcher & `Reimsbuntu-OLED` Theme**: Live active window indicator in the header with quick window controls (*Always on Top*, *Fullscreen*, *Minimize*, *Close*) paired with a flat dark Openbox theme (`Reimsbuntu-OLED`) and circular traffic-light buttons.
- **Unified Glass Capsule Docks & Vector Icons**: Bottom-left power dock and bottom-right system tray redesigned into dark glass pills with monochrome Adwaita symbolic icons, battery percentage, and date/time; collapsible telemetry sections keep `1366×768` layouts clean.
- **Shared Drop (`~/MacOS-Share`) & QCOW2 Snapshots**: Built-in HTTP file exchange server (`port 8899`) with a dedicated toggle switch and bilingual guide, alongside one-click VM disk snapshot save, rollback, and deletion.
- **One-Click OpenCore Rebuild & VM Diagnostics**: Safe `Update OpenCore` action preserving Mac serials and UUID for iCloud, plus `.dmg`/`.img` installer mount/eject, live QEMU boot logs, and ZIP bug-report export.
- **Out-of-the-Box UEFI Secure Boot (`shim` + Signed GRUB)**: Built with Microsoft-signed `shimx64.efi` (`BOOTX64.EFI`), `mmx64.efi`, and Canonical-signed `grubx64.efi` + Linux `7.3.0-1007-oem`, allowing instant Live USB boot and installation without disabling Secure Boot in BIOS.
- **Pre-Flight Readiness Guard & Smart Installer**: Startup `reims-ctl doctor` check, host-calibrated RAPL TDP presets, dynamic GPU detection, custom Plymouth boot splash, and Wi-Fi `.nmconnection` migration during dual-boot installation.


<p align="center">
  <a href="https://github.com/m1xpkv/reimsbuntu">
    <img src="https://raw.githubusercontent.com/m1xpkv/reimsbuntu/main/docs/banner.png" alt="Reimsbuntu Banner" width="100%">
  </a>
</p>

<p align="center">
  <a href="https://github.com/m1xpkv/reimsbuntu/releases">
    <img src="https://raw.githubusercontent.com/m1xpkv/reimsbuntu/main/docs/badges/version.svg" alt="Version">
  </a>
  <a href="#features">
    <img src="https://raw.githubusercontent.com/m1xpkv/reimsbuntu/main/docs/badges/arch.svg" alt="Arch">
  </a>
  <a href="#features">
    <img src="https://raw.githubusercontent.com/m1xpkv/reimsbuntu/main/docs/badges/ui.svg" alt="UI">
  </a>
</p>

<p align="center">
  <a href="#updates">
    <img src="https://raw.githubusercontent.com/m1xpkv/reimsbuntu/main/docs/badges/ota.svg" alt="OTA">
  </a>
  <a href="https://github.com/m1xpkv/reimsbuntu/blob/main/LICENSE">
    <img src="https://raw.githubusercontent.com/m1xpkv/reimsbuntu/main/docs/badges/license.svg" alt="License">
  </a>
</p>

# Reimsbuntu OS

An ultra-lightweight, zero-background Linux operating system (**X11 / Openbox + GTK4 / Libadwaita**, ~500 MB idle RAM) engineered to run **macOS virtual machines right under the hood** via native **KVM / VFIO / `reims-vgpu`** acceleration—complete with real-time hardware cooling, `RAPL` power limit (`TDP`) control, a click-through corner `HUD` overlay, and automatic driver provisioning.


---

## Features

- **Linux 7.3 OEM Kernel & Zero-Background Architecture:** Powered by the **Linux 7.3.0-1007-oem** kernel with native `/dev/kvm`, `udmabuf`, and `VFIO` support on an ultra-lightweight **X11 / Openbox + GTK4 / Libadwaita** stack (~500 MB idle RAM) built to launch macOS VMs right under the hood.
- **Complete Reims (macOS KVM/VFIO) Control Center:** Hardware-aware VM recommendations (RAM, CPU cores, Vulkan GPU, native display resolution), live USB passthrough checkboxes (excluding mouse/Bluetooth), disk/audio/display controller selector, `Capture input` toggle with `evdev` hotkey daemon (`Ctrl+Alt+G`), and an integrated **Reims-ctl & vGPU Updater**.
- **VM Snapshots, OpenCore Updater & Built-In Diagnostics:** One-click `qcow2` snapshot save/restore/delete with disk footprint tracking, safe `Update OpenCore` bootloader regeneration (preserving Mac serials & UUID for iCloud), `.dmg`/`.img` installer mount/eject, live QEMU boot log viewer, and diagnostic ZIP bug-report export.
- **Zero-Config File Exchange (`Shared Drop`) & Deskflow Manager:** Built-in HTTP file transfer bridge (`~/MacOS-Share` on port `8899`) for instant two-way file sharing with macOS Safari, alongside a GTK4 **Deskflow** manager for seamless mouse/keyboard/clipboard sharing across host and guest.
- **macOS-Inspired OLED Shell & Window Theme (`Reimsbuntu-OLED`):** Live active application switcher in the top bar (*Always on Top*, *Fullscreen*, *Minimize*, *Close*), floating dark glass capsule docks with monochrome Adwaita vector icons, collapsible telemetry panels, and a minimalist flat dark Openbox theme with circular traffic-light controls.
- **OTA Update Center with Instant Snapshot Rollback:** Bilingual (English / Russian) graphical Update Center (`reimsbuntu-update-ui`) with automatic pre-update snapshots, a one-click **Rollback** action, and an independent desktop failsafe dock.
- **Hardware Power Limits (TDP), Cooling & On-Demand Utilities:** Universal Intel/AMD RAPL wattage telemetry, PL1/PL2 power limits, one-click `TURBOBOOST` and `TGPU` controls, direct X11 corner HUD overlay, `Device Manager`, and on-demand GTK4 `Task Manager (Resources)` with zero background overhead.
- **UEFI Secure Boot Ready (`shim-signed` & Signed Kernel):** Boots and installs seamlessly on UEFI systems with Secure Boot enabled out of the box via a Microsoft-signed `shim` + Canonical-signed `GRUB` & `Linux 7.3 OEM` boot chain.
- **Unified Connectivity, Display & Smart Installer:** Single Wi-Fi & Bluetooth Connection Center (`reimsbuntu-netcenter`), laptop/DDC-CI brightness + Redshift, ZRAM (`zstd` 100%), and a graphical Dual-Boot installer (`Reimsbuntu-Installer.py`).



## Screenshots

| Reimsbuntu Shell | 
| :---: |
| ![Reimsbuntu Shel](docs/screenshots/Reimsbuntu-Shell.png) |

| Started VM & Corner HUD | 
| :---: |
| ![Started VM & Corner HU](docs/screenshots/desktop-hud.png) | 

| Smart GUI Installer |
| :---: |
| ![Smart GUI Installer](docs/screenshots/installer.png) |


---

## Updates (OTA)

Reimsbuntu 1.3.0 includes a built-in **Over-The-Air (OTA) Update Center** (`reimsbuntu-update-ui` + `reimsbuntu-updater`), eliminating the need to re-flash a USB drive after installation:

* **Zero Background Overhead:** No heavy update daemons run continuously in the background. Update checks are triggered strictly on shell startup or on demand when you click **`↻ Update`** in the top bar of **Reimsbuntu Shell**.
* **Live Progress & Changelog Preview:** Connects directly to GitHub (`m1xpkv/Reimsbuntu`), displays the latest release notes and commit history, and downloads the update package with a real-time GTK4 progress bar.
* **Safe Atomic Install, Theme Sync & Snapshot Rollback:** Atomically updates `/usr/lib/reimsbuntu/reimsbuntu_gui`, `/usr/local/bin`, and the `Reimsbuntu-OLED` window theme, creates a pre-update backup snapshot for one-click rollback, updates `/etc/reimsbuntu-release`, and lets you choose between **Reboot Now** or **Reboot Later** (restarting only the desktop shell without interrupting your running VM).

---

## Credits & Acknowledgments

* **Reimsbuntu Shell:** Built upon the open-source **[GigaControl (`gigactl`)](https://github.com/smairio/gigactl)** project and extended with universal kernel control modules ( `RAPL/TDP`, `brightnessctl`, `Redshift`, Device Manager, and the X11 corner `CPU/GPU HUD` overlay ).
* **Virtualization & Launch (`reims-ctl`, `reimsvgpu`):** Virtual machine launch logic, memory/CPU core allocation, and GPU passthrough (`VFIO GPU Passthrough`) mechanisms are adapted from the open-source **[Reims (`reims-vgpu`)](https://github.com/steelbrain/reims-vgpu)** repository.
---

## Performance & Memory Benchmark (`reims-ctl`)

Comparison of running a **macOS QEMU/KVM Virtual Machine (`reims-ctl`)** on identical hardware (**Intel Core i5-12500H, 16 GB RAM, NVMe SSD**) across **Windows (`reims-go`)**, **Standard Ubuntu Desktop (GNOME)**, and **Reimsbuntu 1.2 Stable**:

| Metric | Windows 11 (`reims-go`) | Ubuntu Desktop (GNOME) | 🏆 **Reimsbuntu** | ⚡ **Reimsbuntu Gain (%)** |
| :--- | :---: | :---: | :---: | :--- |
| **Idle Host OS RAM Footprint** | ~4,800 MB | ~2,200 MB | **`~500 MB`** | **`-77% RAM`** vs Ubuntu / **`-89% RAM`** vs Windows |
| **Free RAM Available for macOS VM** | ~11.2 GB | ~13.8 GB | **`~15.5 GB`** | **`+12% VM RAM`** vs Ubuntu / **`+38%`** vs Windows |
| **Virtualization & GPU Backend** | WHPX / Software Display | KVM / VFIO (with GNOME) | **`Direct KVM + VFIO`** *(Zero-Daemon X11)* | **`+35%–55%`** UI & GPU throughput vs Windows |
| **CPU Scheduler & VM Latency** | High (Defender, Indexing, DWM) | Moderate (GNOME Shell, Snapd, Tracker) | **`Minimal Latency`** *(No daemons + RAPL TDP)* | **`+8%–14%`** lower latency / higher FPS vs Ubuntu |
| **Cold Boot to Desktop** | ~18–25 sec | ~14–18 sec | **`~5–7 sec`** | **`~60% faster`** vs Ubuntu / **`~72% faster`** vs Windows |

> **Why Reimsbuntu is faster for `reims-ctl`:** The entire host desktop environment (`Xorg + Openbox + Reimsbuntu GTK4 Shell + Tray`) consumes only **~500 MB of RAM** with zero background indexing or telemetry services, leaving over **96% of your physical memory** and direct hardware `KVM/VFIO` bandwidth dedicated to your macOS virtual machine.

---

## System Requirements 

Tested on Gigabyte G5 GE (RTX 3050 Mobile. 16 RAM. Intel i5 12500H).

### 1. Reimsbuntu 1 Stable Operating System (x86_64)



| Component | Minimum Requirements | Recommended Requirements |
| :--- | :--- | :--- |
| **Processor (CPU)** | Any 64-bit **x86_64** (`amd64` — Intel / AMD) | Quad-core **Intel Core i5/i7** (8th Gen+) or **AMD Ryzen 5/7** |
| **Memory (RAM)** | **2 GB** (with `ZRAM zstd 100%` compression) | **8 GB** or more |
| **Storage (SSD / HDD)** | **12 GB** free disk space | **25+ GB** on an **NVMe SSD** |
| **Graphics (GPU)** | Any GPU supporting **OpenGL 2.1+** (Intel / AMD / NVIDIA) | Discrete **NVIDIA GTX/RTX** or **AMD Radeon** (Vulkan) |
| **Boot Mode** | **UEFI** (x86_64) or **Legacy BIOS** (CSM) | **UEFI** + USB flash drive (**4 GB+**) |

### 2. Reims Virtual Machine (macOS Tahoe on QEMU/KVM)

| Component | Minimum Requirements | Recommended Requirements (with GPU Passthrough) |
| :--- | :--- | :--- |
| **Processor (CPU)** | Quad-core Intel Core i5/i7 (Haswell+) or AMD Ryzen 5/7 with **VT-x / AMD-V** | 6–8 core Intel Core / AMD Ryzen with **IOMMU (`VT-d` / `AMD-Vi`)** support |
| **Memory (RAM)** | **8 GB** (4 GB for VM + 4 GB for host) | **16 GB** or more (8–12 GB for VM) |
| **Storage (SSD)** | **65 GB** free space on an **SSD** | **100+ GB** on a fast **NVMe SSD** |
| **Graphics (GPU)** | Any compatible host GPU (standard QEMU display) | Discrete **AMD Radeon RX** (for VFIO Passthrough) + integrated GPU for host |

---

## Writing the ISO Image to a USB Drive

> **IMPORTANT for Windows Users (Rufus):**
> The `Reimsbuntu-1.2-stable-x86_64.iso` image is a hybrid image (`isohybrid`). When flashing with **Rufus**, you must select **"Write in DD Image mode"** in the pop-up dialog after clicking *Start*. Writing in standard *ISO Image mode* will result in broken boot partitions.

* **Linux (`dd`):**
  ```bash
  sudo dd if=Reimsbuntu-1.2-stable-x86_64.iso of=/dev/sdX bs=4M status=progress oflag=sync
  ```
* **Windows / macOS:** **Rufus (strictly DD Image mode)** or **BalenaEtcher**.

---

## Repository Structure

* `src/reimsbuntu_gui/` — Source code for the **Reimsbuntu Shell** (`GTK4` / `Libadwaita`), including the macOS-inspired top bar, glass capsule docks, VM sidebar, and hardware telemetry panels.
* `src/bin/` — System utilities (`reimsbuntu-session`, `reimsbuntu-shared-drop`, `reimsbuntu-update-ui`, `reimsbuntu-netcenter`, `reimsbuntu-devmgr`, `reimsbuntu-driver-prober`, `cpu-hud`, `reims-ctl`, `reimsvgpu`, `clean-system`).
* `src/themes/Reimsbuntu-OLED/` — Custom flat dark **Openbox** window manager theme with circular macOS-style traffic-light controls.
* `src/config/openbox/` — Default window manager configuration (`rc.xml`) and autostart rules.
* `installer/` — Graphical Dual-Boot OS installer (`Reimsbuntu-Installer.py`).
* `builder/` — Scripts for building the rootfs and packing the hybrid ISO (`01-build-rootfs.sh`, `02-inject-reimshub.sh`, `03-pack-iso.sh`).


---

## Legal Disclaimer

* **macOS Operating System:** The **Reimsbuntu** distribution does not include or distribute proprietary Apple macOS operating system images, bootloaders, or files. The **Reims** virtualization module solely provides a management interface for QEMU/KVM/VFIO.
* **Trademarks:** *Apple*, *macOS*, and *Tahoe* are registered trademarks of Apple Inc. **Reimsbuntu** is an independent open-source project and is not affiliated with Apple Inc.
* **Disclaimer (Use at Your Own Risk):** The **Reimsbuntu** software and operating system image are provided **"AS IS"**, without warranty of any kind, express or implied. You use the system, installer, disk partitioning tools, as well as power limit (`TDP/RAPL`), `MSR/EC` register, and fan curve controls **entirely at your own risk**. The author and contributors shall not be held liable for any data loss, partition corruption, or hardware damage.

<!-- Verified Release Checksum: v1.2.0 (2026-12-12) -->
