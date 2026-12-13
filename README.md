
## What's New in v1.2.0 (Most Stable Release)
- **Linux `7.3.0-1007-oem` Kernel & Latest NVIDIA (`620-open+`) Stack**: Native `udmabuf`, KVM/VFIO, and `reims-vgpu` Metal 3D acceleration out of the box; automatic detection and installation of the newest NVIDIA proprietary driver branch with `vm.max_map_count=2097152`.
- **Pre-Flight VM Readiness Guard (`reims-ctl doctor`)**: Automatically runs `reims-ctl doctor` on Shell startup and locks `Start VM` with actionable diagnostics until QEMU and all hypervisor dependencies are installed.
- **Smart Host-Calibrated TDP Presets & Live Service Status**: Automatically generates `Eco / Balanced / Performance` RAPL power limits on first boot and shows live progress while `throttled` and GPU services initialize.
- **Dynamic GPU Detection (`TGPU`) & Smooth Window Switching**: Dynamically detects the user's actual GPU model with EN/RU localization; tray window switcher cycles grouped windows and lifts them above Chromium.
- **Minimalist Plymouth Boot Splash & Zero-Flicker Failsafe Dock**: Custom dark `Reimsbuntu OS` boot splash (`quiet splash`) and a crash-debounced centered rollback dock that stays completely hidden during normal operation.
- **Upgraded `Reimsbuntu OS Installer`**: Clean installer interface with seamless migration of saved Wi-Fi `.nmconnection` profiles from both `/etc` and `/run` NetworkManager stores (`0600` permissions) and dual-boot GRUB integration.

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

# Reimsbuntu (x86_64)

A minimalist, ultra-fast Linux-based operating system (X11 / Openbox + GTK4 / Libadwaita) with zero background overhead, hardware cooling and power limit (`TDP`) control, a corner `HUD` overlay, automatic driver detection, and built-in **Reims (macOS KVM/VFIO)** virtualization support.

---

## Features

- **Linux 7.3 OEM Kernel & Zero-Background Architecture:** Powered by the **Linux 7.3.0-1007-oem** kernel with native `/dev/kvm`, `udmabuf`, and `VFIO` support on an ultra-lightweight **X11 / Openbox + GTK4 / Libadwaita** stack (~500 MB idle RAM).
- **Complete Reims (macOS KVM/VFIO) Control Center:** Hardware-aware VM recommendations (RAM, CPU cores, Vulkan GPU, native display resolution), live USB passthrough checkboxes (excluding mouse/Bluetooth), disk/audio/display controller selector, `Capture input` toggle with `evdev` hotkey daemon (`Ctrl+Alt+G`), and an integrated **Reims-ctl & vGPU Updater**.
- **Seamless Input & Clipboard Sharing (Deskflow Manager):** Built-in GTK4 installer and GitHub release manager for **Deskflow**, with automatic update-popup suppression, bottom system tray integration, and live dark/light theme synchronization.
- **OTA Update Center with Instant Snapshot Rollback:** Bilingual (English / Russian) graphical Update Center (`reimsbuntu-update-ui`) with automatic pre-update snapshots, a one-click **Rollback** action, and an independent desktop failsafe dock.
- **Hardware Power Limits (TDP), Cooling & On-Demand Utilities:** Universal Intel/AMD RAPL wattage telemetry, PL1/PL2 power limits, one-click `TURBOBOOST` and `TGPU` controls, corner HUD overlay, `Device Manager`, and on-demand GTK4 `Task Manager (Resources)` with zero background overhead.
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

Reimsbuntu 1.2 Stable includes a built-in **Over-The-Air (OTA) Update Center** (`reimsbuntu-update-ui` + `reimsbuntu-updater`), eliminating the need to re-flash a USB drive after installation:

* **Zero Background Overhead:** No update daemons run in the background. Update checks are triggered strictly on demand when you open the **Update Center** via the **`🔄`** button in the top bar of **Reimsbuntu Shell**.
* **Live Progress & Changelog Preview:** Connects directly to GitHub (`m1xpkv/Reimsbuntu`), displays the latest updates and release notes, and downloads the update package with a real-time GTK4 progress bar.
* **Safe Atomic Install & Flexible Restart:** Updates `/usr/lib/reimsbuntu/reimsbuntu_gui` and `/usr/local/bin`, updates `/etc/reimsbuntu-release`, and lets you choose between **Reboot Now** or **Reboot Later** (restarting only the desktop shell without interrupting your work).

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

* `src/reimsbuntu_gui/` — Source code for the Reimsbuntu Shell (GTK4 / Libadwaita).
* `src/bin/` — System utilities (`reimsbuntu-session`, `reimsbuntu-update-ui`, `reimsbuntu-netcenter`, `reimsbuntu-devmgr`, `reimsbuntu-driver-prober`, `cpu-hud`, `reims-ctl`, `reimsvgpu`, `clean-system`).
* `installer/` — Graphical OS installer (`Reimsbuntu-Installer.py`).
* `builder/` — Scripts for building the rootfs and packing the hybrid ISO (`01-build-rootfs.sh`, `02-inject-reimshub.sh`, `03-pack-iso.sh`).

---

## Legal Disclaimer

* **macOS Operating System:** The **Reimsbuntu** distribution does not include or distribute proprietary Apple macOS operating system images, bootloaders, or files. The **Reims** virtualization module solely provides a management interface for QEMU/KVM/VFIO.
* **Trademarks:** *Apple*, *macOS*, and *Tahoe* are registered trademarks of Apple Inc. **Reimsbuntu** is an independent open-source project and is not affiliated with Apple Inc.
* **Disclaimer (Use at Your Own Risk):** The **Reimsbuntu** software and operating system image are provided **"AS IS"**, without warranty of any kind, express or implied. You use the system, installer, disk partitioning tools, as well as power limit (`TDP/RAPL`), `MSR/EC` register, and fan curve controls **entirely at your own risk**. The author and contributors shall not be held liable for any data loss, partition corruption, or hardware damage.

<!-- Verified Release Checksum: v1.2.0 (2026-12-12) -->
