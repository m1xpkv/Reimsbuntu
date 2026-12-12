#!/bin/bash
set -e

WORK_DIR="/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-OS-Builder/work"
ROOTFS="$WORK_DIR/rootfs"
cleanup_mounts() {
    for m in dev/pts run proc sys dev; do
        sudo umount -lf "$ROOTFS/$m" 2>/dev/null || true
    done
}
trap cleanup_mounts EXIT

SUITE="resolute"

MIRROR="http://archive.ubuntu.com/ubuntu"
SECMIR="http://security.ubuntu.com/ubuntu/"

echo "=== [1/4] Creating clean base rootfs ($SUITE amd64) ==="
sudo rm -rf "$ROOTFS"
sudo mkdir -p "$ROOTFS"
sudo debootstrap --arch=amd64 --variant=minbase "$SUITE" "$ROOTFS" "$MIRROR"

echo "=== [2/4] Configuring APT sources & mounting pseudo-filesystems ==="
cat << APTEOF | sudo tee "$ROOTFS/etc/apt/sources.list"
deb $MIRROR $SUITE main restricted universe multiverse
deb $MIRROR $SUITE-updates main restricted universe multiverse
deb $SECMIR $SUITE-security main restricted universe multiverse
APTEOF

for fs in dev proc sys run; do
    sudo mount --bind "/$fs" "$ROOTFS/$fs"
done
sudo mount -t devpts devpts "$ROOTFS/dev/pts"
sudo mount -t tmpfs tmpfs "$ROOTFS/run"
printf "nameserver 1.1.1.1\nnameserver 8.8.8.8\n" | sudo tee "$ROOTFS/etc/resolv.conf" > /dev/null

echo "=== [3/4] Installing Linux Kernel, Firmware, GPU/Vulkan Drivers & GTK4 Stack ==="
sudo chroot "$ROOTFS" /bin/bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    linux-image-generic linux-firmware intel-microcode amd64-microcode \
    systemd-sysv live-boot casper sudo locales xkb-data x11-xkb-utils console-setup kbd \
    network-manager systemd-timesyncd wpasupplicant iw \
    xorg xserver-xorg-video-all xserver-xorg-input-all x11-xserver-utils \
    openbox wmctrl picom sddm feh scrot xclip adwaita-icon-theme papirus-icon-theme xdotool fonts-noto-color-emoji fonts-dejavu-core \
    python3 python3-gi python3-gi-cairo python3-cairo \
    gir1.2-gtk-4.0 gir1.2-adw-1 libadwaita-1-0 \
    gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 \
    libx11-6 libxext6 libxdamage1 \
    mesa-vulkan-drivers libvulkan1 vulkan-tools \
    intel-media-va-driver va-driver-all \
    pipewire pipewire-pulse wireplumber pulseaudio-utils \
    qemu-system-x86 qemu-utils ovmf cpu-checker \
    msr-tools brightnessctl qterminal nautilus gvfs-backends gvfs-fuse udiskie udisks2 bluez rfkill network-manager wpasupplicant \
    systemd-zram-generator psmisc pciutils usbutils ubuntu-drivers-common curl wget git

locale-gen en_US.UTF-8 ru_RU.UTF-8 uk_UA.UTF-8 de_DE.UTF-8 fr_FR.UTF-8 es_ES.UTF-8 pl_PL.UTF-8 tr_TR.UTF-8
apt-get clean
'

echo "=== [4/4] Unmounting pseudo-filesystems ==="
for fs in run sys proc dev/pts dev; do
    sudo umount -lf "$ROOTFS/$fs" || true
done

echo "DONE: Base rootfs with Linux Kernel & Drivers is ready at $ROOTFS"


cat << 'UDEV_EOF' > "$ROOTFS/etc/udev/rules.d/99-reimsbuntu-show-drives.rules"
ENV{ID_FS_USAGE}=="filesystem", ENV{ID_FS_TYPE}!="squashfs", ENV{ID_FS_TYPE}!="vfat", ENV{UDISKS_IGNORE}="0"
SUBSYSTEM=="block", ENV{ID_PART_ENTRY_TYPE}=="c12a7328-f81f-11d2-ba4b-00a0c93ec93b", ENV{UDISKS_IGNORE}="1"
UDEV_EOF
