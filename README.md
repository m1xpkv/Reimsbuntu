# Reimsbuntu OS (`v1.2.0 Stable`)

**Reimsbuntu OS** is a specialized, minimalist x86_64 Linux distribution built on Ubuntu Resolute (26.04 base) with the **Linux 7.3.0-1007-oem** kernel, a custom **GTK4 / Libadwaita + Openbox** zero-background shell, direct hardware telemetry/TDP controls, and seamless **macOS (`reims-vgpu`)** virtualization.

## Highlights in v1.2.0
- **Out-of-the-Box Kernel 7.3 & Latest NVIDIA (`620-open+`) Support**: Native `udmabuf` and Vulkan/Metal 3D acceleration readiness, automatic latest NVIDIA driver provisioning, and `vm.max_map_count=2097152`.
- **Pre-Flight VM Readiness Guard**: Automatically runs `reims-ctl doctor` on Shell startup and locks `Start VM` with actionable diagnostics until QEMU and hypervisor dependencies are ready.
- **Adaptive TDP & Thermal Control**: Auto-calibrated `Eco / Balanced / Performance` RAPL power presets on first boot, live background driver/service setup indicator, dynamic GPU model detection in `TGPU`, and custom fan curves.
- **Minimalist Boot Splash & Crash-Proof OTA Updates**: Custom dark `Reimsbuntu OS` Plymouth boot splash, GitHub OTA Update Center with one-click snapshot rollback, and a zero-flicker centered Failsafe Dock.
- **Streamlined Graphical Installer**: Clean `Reimsbuntu OS Installer` with automatic Wi-Fi profile migration (`/etc` & `/run` NetworkManager) and dual-boot GRUB integration.

See [FEATURES.md](FEATURES.md) for full architectural details and [CHANGELOG.md](CHANGELOG.md) for the complete release history.
