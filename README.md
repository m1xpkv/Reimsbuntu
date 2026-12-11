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

# Reimsbuntu 1.0 (x86_64)

A minimalist, ultra-fast Linux-based operating system (X11 / Openbox + GTK4 / Libadwaita) with zero background overhead, hardware cooling and power limit (`TDP`) control, a corner `HUD` overlay, automatic driver detection, and built-in **Reims (macOS KVM/VFIO)** virtualization support.

---

## Features

* **Zero-Background Architecture:** Built on a lightweight X11 / Openbox window manager paired with a custom **GTK4 / Libadwaita** control shell (`Reimsbuntu Shell`). No heavy desktop daemons run in the background — the file manager (`pcmanfm-qt` with `udisks2`/`gvfs` one-click disk mounting), web browser, media player (`mpv`), and archiver (`xarchiver`) launch strictly on demand.
* **Universal Hardware & Power Control:**
  * **CPU Power Limits (`TDP`):** Instant `PL1 / PL2` wattage tuning via kernel `intel-rapl` / `amd-rapl`, `throttled.conf`, and `ryzenadj` with custom user presets.
  * **Thermal & Fan Management:** Real-time temperature gauges, preset profiles (`Quiet`, `Balanced`, `Performance`, `Max`), and custom fan curve editing.
  * **Display & Night Light:** Smooth brightness adjustment for laptop panels (`sysfs`/`brightnessctl`) and external monitors (`DDC/CI`), combined with `Redshift` color temperature control (`6500K–2500K`).
* **Corner HUD Overlay:** A lightweight, non-intrusive X11 screen overlay displaying live CPU/GPU temperatures, clock speeds, fan RPM, active `TDP` limits, and RAM usage.
* **Integrated Reims Virtualization (KVM / VFIO):** Seamless launcher (`reims-ctl`, `reimsvgpu`) for running virtualized macOS environments with CPU pinning, memory pre-allocation, and discrete GPU passthrough (`VFIO`).
* **Smart GUI Installer & Dual-Boot:** Full-disk or partition-level installation alongside Windows/Linux (`os-prober`), automatic `ZRAM (zstd 100%)` memory compression, and post-boot hardware driver detection.

---

## Updates (OTA)

Reimsbuntu includes a built-in **Over-The-Air (OTA) Update System** (`reimsbuntu-updater`), eliminating the need to re-flash a USB drive after the initial installation:

* **Zero-Daemon Startup Check:** 6 seconds after the desktop session starts, Reimsbuntu performs a single lightweight HTTPS check against the GitHub repository API (`/commits/main`) and immediately closes the connection without leaving any background service in memory.
* **One-Click Manual Check:** Users can trigger an update check at any time by clicking the **`🔄`** button in the top bar of **Reimsbuntu Shell** or by running `reimsbuntu-updater` in the terminal.
* **Atomic & Safe Installation:** When an update is confirmed, the updater downloads the latest source archive directly from GitHub, compiles and validates the syntax of all Python and shell modules *before* replacing any system files, updates `/usr/lib/reimsbuntu` and `/usr/local/bin`, records the new build commit in `/etc/reimsbuntu-release`, and prompts to restart the shell.


---

## Credits & Acknowledgments

* **Reimsbuntu Shell:** Built upon the open-source **[GigaControl (`gigactl`)](https://github.com/smairio/gigactl)** project and extended with universal kernel control modules ( `RAPL/TDP`, `brightnessctl`, `Redshift`, Device Manager, and the X11 corner `CPU/GPU HUD` overlay ).
* **Virtualization & Launch (`reims-ctl`, `reimsvgpu`):** Virtual machine launch logic, memory/CPU core allocation, and GPU passthrough (`VFIO GPU Passthrough`) mechanisms are adapted from the open-source **[Reims (`reims-vgpu`)](https://github.com/steelbrain/reims-vgpu)** repository.
---

## System Requirements

### 1. Reimsbuntu 1.0 Operating System (x86_64)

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
> The `Reimsbuntu-1.0-x86_64.iso` image is a hybrid image (`isohybrid`). When flashing with **Rufus**, you must select **"Write in DD Image mode"** in the pop-up dialog after clicking *Start*. Writing in standard *ISO Image mode* will result in broken boot partitions.

* **Linux (`dd`):**
  ```bash
  sudo dd if=Reimsbuntu-1.0-x86_64.iso of=/dev/sdX bs=4M status=progress oflag=sync
  ```
* **Windows / macOS:** **Rufus (strictly DD Image mode)** or **BalenaEtcher**.

---

## Repository Structure

* `src/reimsbuntu_gui/` — Source code for the Reimsbuntu Shell (GTK4 / Libadwaita).
* `src/bin/` — System utilities (`reimsbuntu-session`, `cpu-hud`, `reims-ctl`, `reimsvgpu`, `reimsbuntu-driver-prober`, `clean-system`).
* `installer/` — Graphical OS installer (`Reimsbuntu-Installer.py`).
* `builder/` — Scripts for building the rootfs and packing the hybrid ISO (`01-build-rootfs.sh`, `02-inject-reimshub.sh`, `03-pack-iso.sh`).

---

## Legal Disclaimer

* **macOS Operating System:** The **Reimsbuntu** distribution does not include or distribute proprietary Apple macOS operating system images, bootloaders, or files. The **Reims** virtualization module solely provides a management interface for QEMU/KVM/VFIO.
* **Trademarks:** *Apple*, *macOS*, and *Tahoe* are registered trademarks of Apple Inc. **Reimsbuntu** is an independent open-source project and is not affiliated with Apple Inc.
* **Disclaimer (Use at Your Own Risk):** The **Reimsbuntu** software and operating system image are provided **"AS IS"**, without warranty of any kind, express or implied. You use the system, installer, disk partitioning tools, as well as power limit (`TDP/RAPL`), `MSR/EC` register, and fan curve controls **entirely at your own risk**. The author and contributors shall not be held liable for any data loss, partition corruption, or hardware damage.
