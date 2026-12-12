# Reimsbuntu OS — Key Features & Architecture

1. **Zero-Background Desktop Environment**: Custom **Openbox + GTK4 / Libadwaita** shell (`reimsbuntu-gui`) consuming minimal RAM/CPU overhead, engineered for low-latency virtualization and gaming workloads.
2. **Hardware-Aware macOS Virtualization (`reims-vgpu` / `reims-ctl`)**:
   - Powered by **Linux 7.3.0-1007-oem** kernel (`udmabuf`, KVM, VFIO).
   - Automatic host RAM, CPU topology, Vulkan GPU, and display resolution detection.
   - Pre-flight `reims-ctl doctor` readiness lock preventing broken VM launches.
   - Live USB device passthrough checkboxes (mouse, Bluetooth) and `evdev` hotkey toggle (`Ctrl+Alt+G`).
3. **Direct Silicon Telemetry & Power Control**:
   - Real-time Intel/AMD RAPL `PL1/PL2` power limits with auto-generated host presets (`Eco`, `Balanced`, `Performance`).
   - One-click **TURBOBOOST**, **TGPU** (dynamic GPU P0 max clock lock), and custom **PWM Fan Curve** control.
   - Corner hardware HUD overlay (`cpu-hud`) with FPS, temperatures, wattage, and clocks.
4. **Resilient OTA Update Center & Snapshot Rollback**:
   - GitHub-backed over-the-air updates (`reimsbuntu-update-ui`) with automatic pre-update snapshots (`reimsbuntu-ota-backup`).
   - Crash-debounced centered Failsafe Dock (`⏪ Rollback Shell`, Browser, Terminal) that remains completely invisible while the Shell or Installer is running.
5. **Custom Live ISO & Graphical Installer (`Reimsbuntu OS Installer`)**:
   - Minimalist dark **Plymouth** boot splash (`Reimsbuntu OS`).
   - Dual-boot friendly UEFI partitioning (`ext4` + `vfat` ESP), automatic ZRAM (`zstd`), and seamless migration of Live Wi-Fi profiles and keyboard layouts.
