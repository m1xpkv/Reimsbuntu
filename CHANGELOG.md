# Reimsbuntu OS v1.2.0 (Stable — 2026-12-13)

- **Linux 7.3.0-1007-oem Kernel & Latest NVIDIA 620-open+ Stack**: Upgraded out-of-the-box kernel to **7.3.0-1007-oem** for native `udmabuf`, KVM, and `reims-vgpu` Metal 3D acceleration; automatic detection and installation of the newest NVIDIA proprietary driver branch (`620-open+`) with `vm.max_map_count=2097152`.
- **Reims-ctl Readiness Guard & Honest Doctor Audit**: Startup audit checks kernel version, GPU drivers, QEMU hypervisor, and `reims-ctl doctor`; locks `Start VM` with clear warning until all required components are installed.
- **Smart TDP Presets & Live Service Setup Status**: Automatically generates host-tailored `Eco / Balanced / Performance` RAPL power limits on first boot and displays live progress while `throttled` and GPU services initialize.
- **Dynamic GPU Telemetry (`TGPU`) & Clean Window Switching**: Detects the user's actual GPU model with full EN/RU localization instead of hardcoded strings; tray window switcher cycles grouped windows and lifts them cleanly above Chromium.
- **Zero-Flicker Failsafe Rollback Dock & Plymouth Boot Splash**: Minimalist dark `Reimsbuntu OS` boot splash (`quiet splash`) replacing verbose systemd logs, plus an intelligent centered rollback dock that stays completely hidden during normal operation and surfaces only on a confirmed Shell crash.
- **Seamless Wi-Fi & Locale Migration in Reimsbuntu OS Installer**: Transfers saved Wi-Fi `.nmconnection` profiles from both `/etc` and `/run` NetworkManager stores with proper `0600` permissions and hardware-agnostic bindings.
