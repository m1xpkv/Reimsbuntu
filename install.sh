#!/bin/bash
set -e

echo "=== Installing Reimsbuntu & Reimsbuntu 1.1-beta Shell (by m1xpkv) ==="

if [ "$EUID" -ne 0 ]; then
    echo "Please run with sudo: sudo ./install.sh"
    exit 1
fi

echo "[1/4] Detecting CPU & GPU hardware..."
CPU_VENDOR=$(grep -m1 "vendor_id" /proc/cpuinfo | awk '{print $3}')
EXTRA_PKGS=""

if [[ "$CPU_VENDOR" == *"Intel"* ]]; then
    echo " -> Detected Intel CPU (enabling msr-tools & intel-microcode)"
    EXTRA_PKGS="$EXTRA_PKGS msr-tools intel-microcode"
elif [[ "$CPU_VENDOR" == *"AMD"* ]]; then
    echo " -> Detected AMD CPU (enabling amd64-microcode & ryzenadj)"
    EXTRA_PKGS="$EXTRA_PKGS amd64-microcode ryzenadj"
fi

if lspci | grep -iE "vga|3d" | grep -qi "nvidia"; then
    echo " -> Detected NVIDIA GPU (adding nvidia-utils / Vulkan ICD support)"
fi

echo "[2/4] Installing system dependencies & GTK4 libraries..."
apt-get update
apt-get install -y --no-install-recommends \
    xorg x11-xserver-utils picom sddm feh \
    python3 python3-gi python3-gi-cairo python3-cairo \
    gir1.2-gtk-4.0 gir1.2-adw-1 libadwaita-1-0 \
    gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 \
    libx11-6 libxext6 libxdamage1 \
    mesa-vulkan-drivers libvulkan1 vulkan-tools \
    pipewire-pulse pulseaudio-utils network-manager-gnome \
    brightnessctl qterminal nautilus \
    systemd-zram-generator psmisc pciutils usbutils fonts-noto-color-emoji \
    $EXTRA_PKGS || true

echo "[3/4] Copying Reimsbuntu files & hardware init service..."
mkdir -p /usr/lib/reimsbuntu /usr/local/bin /usr/share/xsessions /etc/systemd/system
cp -rf reimsbuntu_gui /usr/lib/reimsbuntu/
cp -f bin/reimsbuntu-gui /usr/bin/reimsbuntu-gui
cp -f bin/cpu-hud bin/reimsbuntu-session bin/reimsbuntu-bg.py bin/reimsbuntu-hw-init.sh /usr/local/bin/
[ -f bin/reimsbuntu-installer ] && cp -f bin/reimsbuntu-installer /usr/local/bin/reimsbuntu-installer
chmod +x /usr/bin/reimsbuntu-gui /usr/local/bin/cpu-hud /usr/local/bin/reimsbuntu-*

cat << 'SVCEOF' > /etc/systemd/system/reimsbuntu-hw-init.service
[Unit]
Description=Reimsbuntu Hardware & Kernel Module Initialization
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/reimsbuntu-hw-init.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
SVCEOF

cat << 'XSEOF' > /usr/share/xsessions/reimsbuntu.desktop
[Desktop Entry]
Name=Reimsbuntu Shell
Comment=Standalone Reimsbuntu & macOS VM Environment
Exec=/usr/local/bin/reimsbuntu-session
Type=Application
XSEOF

echo "[4/4] Enabling ZRAM & Hardware Service..."
cat << 'ZEOF' > /etc/systemd/zram-generator.conf
[zram0]
zram-size = ram
compression-algorithm = zstd
swap-priority = 100
ZEOF

systemctl daemon-reload
systemctl enable reimsbuntu-hw-init.service

echo "=== Installation complete! Run 'reimsbuntu-gui' or select 'Reimsbuntu Shell' at login. ==="
if [ -d "$SCRIPT_DIR/src/themes/Reimsbuntu-OLED" ]; then mkdir -p /usr/share/themes ~/.local/share/themes && cp -rf "$SCRIPT_DIR/src/themes/Reimsbuntu-OLED" /usr/share/themes/ && cp -rf "$SCRIPT_DIR/src/themes/Reimsbuntu-OLED" ~/.local/share/themes/; fi
