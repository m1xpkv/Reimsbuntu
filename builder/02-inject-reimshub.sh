#!/bin/bash
set -e

ROOTFS="/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-OS-Builder/work/rootfs"

cleanup_mounts() {
    for fs in run sys proc dev/pts dev; do
        sudo umount -lf "$ROOTFS/$fs" 2>/dev/null || true
    done
}
trap cleanup_mounts EXIT

echo "=== [1/5] Installing GRUB EFI/BIOS & Disk Tools into rootfs ==="
for fs in dev proc sys; do
    sudo mount --bind "/$fs" "$ROOTFS/$fs"
done
sudo mount -t devpts devpts "$ROOTFS/dev/pts"
sudo mount -t tmpfs tmpfs "$ROOTFS/run"
printf "nameserver 1.1.1.1\nnameserver 8.8.8.8\n" | sudo tee "$ROOTFS/etc/resolv.conf" > /dev/null

if [ -f /home/maxpkv/gigactl_1.0.2_amd64.deb ]; then
    sudo cp -f /home/maxpkv/gigactl_1.0.2_amd64.deb "$ROOTFS/tmp/gigactl.deb"
fi
if [ -d /usr/src/tuxedo-keyboard-3.2.10 ]; then
    sudo mkdir -p "$ROOTFS/usr/src"
    sudo cp -a /usr/src/tuxedo-keyboard-3.2.10 "$ROOTFS/usr/src/"
fi

sudo chroot "$ROOTFS" /bin/bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    grub-efi-amd64 grub-efi-amd64-bin grub-pc-bin efibootmgr dosfstools parted rsync squashfs-tools network-manager picom dkms linux-headers-7.3.0-1007-oem pciutils usbutils ubuntu-drivers-common
if [ -f /tmp/gigactl.deb ]; then
    dpkg -i /tmp/gigactl.deb || apt-get install -f -y --no-install-recommends || true
    rm -f /tmp/gigactl.deb
fi
if [ -d /usr/src/tuxedo-keyboard-3.2.10 ]; then
    KVER=$(ls -1 /lib/modules | sort -V | tail -n 1)
    dkms add -m tuxedo-keyboard -v 3.2.10 2>/dev/null || true
    dkms build -m tuxedo-keyboard -v 3.2.10 -k "$KVER" || true
    dkms install -m tuxedo-keyboard -v 3.2.10 -k "$KVER" || true
fi
apt-get clean
'

echo "=== [2/5] Copying Reimsbuntu GUI, Installer, HUD, TDP & Reims binaries into rootfs ==="
sudo rm -rf "$ROOTFS/usr/lib/reimsbuntu"
sudo mkdir -p "$ROOTFS/usr/lib/reimsbuntu" "$ROOTFS/usr/bin" "$ROOTFS/usr/local/bin" "$ROOTFS/usr/share/xsessions" "$ROOTFS/etc/sddm.conf.d" "$ROOTFS/etc/polkit-1/rules.d" "$ROOTFS/etc/modules-load.d"
sudo cp -a /home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-Source/reimsbuntu_gui "$ROOTFS/usr/lib/reimsbuntu/"
sudo cp -a /usr/bin/reimsbuntu-gui "$ROOTFS/usr/bin/"
sudo cp -a /home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-Source/bin/* "$ROOTFS/usr/local/bin/" 2>/dev/null || true
sudo chmod +x "$ROOTFS/usr/local/bin/"* 2>/dev/null || true
sudo ln -sf /usr/bin/nautilus "$ROOTFS/usr/local/bin/pcmanfm-qt"
sudo ln -sf /usr/bin/nautilus "$ROOTFS/usr/local/bin/pcmanfm"
sudo cp -a /home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-Installer.py "$ROOTFS/usr/local/bin/reimsbuntu-installer"
sudo chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-installer"

if [ -d /opt/throttled ] && [ -f /etc/systemd/system/throttled.service ]; then
    sudo mkdir -p "$ROOTFS/usr/share/reimsbuntu/throttled-bundle/opt" "$ROOTFS/usr/share/reimsbuntu/throttled-bundle/etc"
    sudo cp -a /opt/throttled "$ROOTFS/usr/share/reimsbuntu/throttled-bundle/opt/"
    sudo cp -f /etc/throttled.conf "$ROOTFS/usr/share/reimsbuntu/throttled-bundle/etc/"
    sudo cp -f /etc/systemd/system/throttled.service "$ROOTFS/usr/share/reimsbuntu/throttled-bundle/etc/"
fi

sudo cp -a /usr/local/bin/cpu-hud "$ROOTFS/usr/local/bin/" 2>/dev/null || true
sudo cp -a /usr/local/bin/tdp-* "$ROOTFS/usr/local/bin/" 2>/dev/null || true
sudo cp -f /usr/local/bin/remisbuntu-bg.py "$ROOTFS/usr/local/bin/reimsbuntu-bg.py" 2>/dev/null || true

for bin in ; do
    BIN_PATH=$(which "$bin" 2>/dev/null || find /home/maxpkv /usr/local /opt -name "$bin" -type f 2>/dev/null | head -n 1)
    if [ -n "$BIN_PATH" ] && [ -f "$BIN_PATH" ]; then
        sudo cp -a "$BIN_PATH" "$ROOTFS/usr/local/bin/$bin"
        sudo chmod +x "$ROOTFS/usr/local/bin/$bin"
    fi
done

printf "tuxedo_keyboard\nclevo_acpi\nclevo_wmi\n" | sudo tee "$ROOTFS/etc/modules-load.d/reimsbuntu-fans.conf" > /dev/null

cat << 'POLKIT_EOF' | sudo tee "$ROOTFS/etc/polkit-1/rules.d/49-reimsbuntu-power.rules" > /dev/null
polkit.addRule(function(action, subject) {
    if (action.id.indexOf("org.freedesktop.login1.") === 0 && subject.isInGroup("sudo")) {
        return polkit.Result.YES;
    }
});
POLKIT_EOF

sudo python3 - << 'PYOB'
import pathlib
rc = pathlib.Path("/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-OS-Builder/work/rootfs/etc/xdg/openbox/rc.xml")
if rc.exists():
    s = rc.read_text(encoding="utf-8")
    tag = "</applications>"
    rule = '<!-- ReimsbuntuMaximize --><application type="normal"><maximized>yes</maximized></application>' + tag
    if "ReimsbuntuMaximize" not in s and tag in s:
        s = s.replace(tag, rule)
        rc.write_text(s, encoding="utf-8")
        sk = pathlib.Path("/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-OS-Builder/work/rootfs/etc/skel/.config/openbox")
        sk.mkdir(parents=True, exist_ok=True)
        (sk / "rc.xml").write_text(s, encoding="utf-8")
PYOB

echo "=== [3/5] Creating direct X11 session (Wizard on Live ISO, Shell after install) ==="
sudo cp -f /home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-Source/bin/reimsbuntu-session "$ROOTFS/usr/local/bin/reimsbuntu-session"

# Включаем системные службы NetworkManager и Bluetooth (без лишних GUI-апплетов)
sudo chroot "$ROOTFS" systemctl enable NetworkManager bluetooth 2>/dev/null || true

# Разрешаем пользователям групп plugdev/sudo монтировать любые разделы (внутренние и USB) через udisks2 без пароля
sudo mkdir -p "$ROOTFS/etc/polkit-1/rules.d"
cat << 'PKEOF' | sudo tee "$ROOTFS/etc/polkit-1/rules.d/10-reimsbuntu-udisks.rules" >/dev/null
polkit.addRule(function(action, subject) {
    if ((action.id == "org.freedesktop.udisks2.filesystem-mount" ||
         action.id == "org.freedesktop.udisks2.filesystem-mount-system" ||
         action.id == "org.freedesktop.udisks2.encrypted-unlock") &&
        (subject.isInGroup("plugdev") || subject.isInGroup("sudo"))) {
        return polkit.Result.YES;
    }
});
PKEOF

sudo chroot "$ROOTFS" apt-get purge -y blueman network-manager-gnome 2>/dev/null || true


# Патчим системный шаблон Openbox (/etc/xdg/openbox/rc.xml и /etc/skel) для всех новых пользователей
if [ -f "$ROOTFS/etc/xdg/openbox/rc.xml" ]; then
    sudo python3 - "$ROOTFS/etc/xdg/openbox/rc.xml" <<'PY'
import sys, pathlib, re, xml.etree.ElementTree as ET
p = pathlib.Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
if "reimsbuntu-screenshot" not in txt and "<keyboard>" in txt:
    keys = """  <keybind key="Print">
    <action name="Execute"><command>/usr/local/bin/reimsbuntu-screenshot</command></action>
  </keybind>
  <keybind key="0x6b">
    <action name="Execute"><command>/usr/local/bin/reimsbuntu-screenshot</command></action>
  </keybind>
  <keybind key="S-Print">
    <action name="Execute"><command>/usr/local/bin/reimsbuntu-screenshot --area</command></action>
  </keybind>
  <keybind key="S-0x6b">
    <action name="Execute"><command>/usr/local/bin/reimsbuntu-screenshot --area</command></action>
  </keybind>"""
    txt = txt.replace("<keyboard>", "<keyboard>\n" + keys, 1)
if "ReimsbuntuRulesApplied" not in txt and "<applications>" in txt:
    txt = re.sub(r"<focusNew>.*?</focusNew>", "<focusNew>yes</focusNew>", txt)
    txt = re.sub(r"<followMouse>.*?</followMouse>", "<followMouse>no</followMouse>", txt)
    txt = re.sub(r"<raiseOnFocus>.*?</raiseOnFocus>", "<raiseOnFocus>yes</raiseOnFocus>", txt)
    rules = """  <!-- ReimsbuntuRulesApplied -->
  <application title="Reimsbuntu*"><layer>below</layer></application>
  <application name="__main__.py"><layer>below</layer></application>
  <application title="ReimsbuntuTray"><decor>no</decor><layer>above</layer><skip_taskbar>yes</skip_taskbar></application>
  <application name="qterminal"><maximized>no</maximized></application>"""
    txt = txt.replace("<applications>", "<applications>\n" + rules, 1)
ET.fromstring(txt)
p.write_text(txt, encoding="utf-8")
PY
    sudo mkdir -p "$ROOTFS/etc/skel/.config/openbox"
    sudo cp -f "$ROOTFS/etc/xdg/openbox/rc.xml" "$ROOTFS/etc/skel/.config/openbox/rc.xml"
fi

sudo chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-session"
sudo chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-session"

cat << 'XSEOF' | sudo tee "$ROOTFS/usr/share/xsessions/reimsbuntu.desktop" > /dev/null
[Desktop Entry]
Name=Reimsbuntu Shell
Comment=Direct Reimsbuntu GTK4 Desktop & VM Hub
Exec=/usr/local/bin/reimsbuntu-session
Type=Application
XSEOF

echo "=== [4/5] Branding OS as Reimsbuntu 1.1-beta & configuring ZRAM / SDDM ==="
cat << 'OSEOF' | sudo tee "$ROOTFS/etc/os-release" > /dev/null
PRETTY_NAME="Reimsbuntu 1.1-beta (x86_64)"
NAME="Reimsbuntu"
VERSION_ID="1.0"
VERSION="1.0 (Resolute Core)"
ID=reimsbuntu
ID_LIKE=ubuntu
HOME_URL="https://github.com"
OSEOF

cat << 'ZRAMEOF' | sudo tee "$ROOTFS/etc/systemd/zram-generator.conf" > /dev/null
[zram0]
zram-size = ram
compression-algorithm = zstd
swap-priority = 100
ZRAMEOF

cat << 'CASPEOF' | sudo tee "$ROOTFS/etc/casper.conf" > /dev/null
export USERNAME="reims"
export USERFULLNAME="Reimsbuntu Live"
export HOST="reimsbuntu"
export BUILD_SYSTEM="Ubuntu"
CASPEOF

cat << 'SDDMEOF' | sudo tee "$ROOTFS/etc/sddm.conf.d/reimsbuntu.conf" > /dev/null
[Autologin]
User=reims
Session=reimsbuntu
SDDMEOF

echo "=== [5/5] Setting up live user 'reims' & enabling services ==="
sudo chroot "$ROOTFS" /bin/bash -c '
id -u reims &>/dev/null || useradd -m -s /bin/bash -G sudo,video,audio,render,kvm,plugdev reims
echo "reims:reims" | chpasswd
echo "reims ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/reims-nopasswd
chmod 0440 /etc/sudoers.d/reims-nopasswd
systemctl enable NetworkManager sddm
systemctl enable gigactl.service
rm -f /etc/xdg/autostart/*giga* /usr/share/applications/*giga* /usr/bin/gigactl-gui /usr/local/bin/gigactl-gui
 2>/dev/null || true
systemctl mask casper-md5check.service 2>/dev/null || true
'

sudo chown -R 1000:1000
cleanup_mounts

grep -q "^VERSION_CODENAME=" "$ROOTFS/etc/os-release" || echo "VERSION_CODENAME=resolute" >> "$ROOTFS/etc/os-release"
# Установка on-demand утилит полноценной ОС (0 фоновых демонов)
if ! chroot "$ROOTFS" which mpv >/dev/null 2>&1; then
    echo "=== [6/5] Installing zero-background desktop tools (ntfs/exfat, mpv, xarchiver, scrot, fonts) ==="
    mount --bind /dev "$ROOTFS/dev" 2>/dev/null || true
    mount --bind /proc "$ROOTFS/proc" 2>/dev/null || true
    mount --bind /sys "$ROOTFS/sys" 2>/dev/null || true
    cp -L /etc/resolv.conf "$ROOTFS/etc/resolv.conf" 2>/dev/null || true
    chroot "$ROOTFS" bash -c "DEBIAN_FRONTEND=noninteractive apt-get update -qq && apt-get install -y --no-install-recommends udisks2 gvfs ntfs-3g exfatprogs dosfstools xarchiver p7zip-full unzip mpv scrot xclip fonts-noto-color-emoji"
    umount -lf "$ROOTFS/sys" "$ROOTFS/proc" "$ROOTFS/dev" 2>/dev/null || true
fi


# Разрешаем монтирование внутренних разделов и USB-дисков в nautilus без пароля
mkdir -p "$ROOTFS/etc/polkit-1/rules.d"
cat << 'PKRULE' > "$ROOTFS/etc/polkit-1/rules.d/49-reimsbuntu-udisks.rules"
polkit.addRule(function(action, subject) {
    if (action.id.indexOf("org.freedesktop.udisks2.") === 0 && subject.active) {
        return polkit.Result.YES;
    }
});
PKRULE


# Фиксируем текущую версию и коммит для OTA-обновлений с GitHub
CUR_SHA=$(git -C /home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-GitHub rev-parse HEAD 2>/dev/null || echo "")
cat << RELEOF > "$ROOTFS/etc/reimsbuntu-release"
VERSION="1.0.0-beta"
COMMIT="$CUR_SHA"
RELEOF

echo "STEP_2_INJECT_REIMSHUB_OK"

# Очистка кэша apt и man-страниц для компактного ISO (< 2 GiB)
sudo rm -rf "$ROOTFS/var/cache/apt/archives/"*.deb "$ROOTFS/var/lib/apt/lists/"* "$ROOTFS/usr/share/doc/"* "$ROOTFS/usr/share/man/"* 2>/dev/null || true

# Системная раскладка X11 (us,ru + Alt+Shift / Win+Space) из коробки
sudo mkdir -p "$ROOTFS/etc/X11/xorg.conf.d"
cat << 'KBDEOF' | sudo tee "$ROOTFS/etc/X11/xorg.conf.d/00-keyboard.conf" >/dev/null
Section "InputClass"
        Identifier "system-keyboard"
        MatchIsKeyboard "on"
        Option "XkbLayout" "us,ru"
        Option "XkbModel" "pc105"
        Option "XkbOptions" "grp:alt_shift_toggle,grp:win_space_toggle"
EndSection
KBDEOF


# Вшиваем плагин Nautilus ("Все диски и разделы" со шкалой памяти) и правила udev/polkit
if [ -f "$SRC_DIR/nautilus-ext/reimsbuntu_drives.py" ]; then
    mkdir -p "$ROOTFS/usr/share/nautilus-python/extensions"
    cp -f "$SRC_DIR/nautilus-ext/reimsbuntu_drives.py" "$ROOTFS/usr/share/nautilus-python/extensions/reimsbuntu_drives.py"
fi
cat << 'UDEV_DRV' > "$ROOTFS/etc/udev/rules.d/99-reimsbuntu-show-drives.rules"
ENV{ID_FS_USAGE}=="filesystem", ENV{ID_FS_TYPE}!="squashfs", ENV{ID_FS_TYPE}!="vfat", ENV{UDISKS_IGNORE}="0"
SUBSYSTEM=="block", ENV{ID_PART_ENTRY_TYPE}=="c12a7328-f81f-11d2-ba4b-00a0c93ec93b", ENV{UDISKS_IGNORE}="1"
UDEV_DRV
mkdir -p "$ROOTFS/etc/polkit-1/rules.d"
cat << 'POL_DRV' > "$ROOTFS/etc/polkit-1/rules.d/10-reimsbuntu-udisks.rules"
polkit.addRule(function(action, subject) {
    if ((action.id == "org.freedesktop.udisks2.filesystem-mount" ||
         action.id == "org.freedesktop.udisks2.filesystem-mount-system" ||
         action.id == "org.freedesktop.udisks2.encrypted-unlock") &&
        subject.isInGroup("sudo")) {
        return polkit.Result.YES;
    }
});
POL_DRV
mkdir -p "$ROOTFS/etc/skel/.config/gtk-3.0" "$ROOTFS/home/reimsbuntu/.config/gtk-3.0"
echo 'file:///home/reimsbuntu/.local/share/reimsbuntu/Drives Все диски и разделы' > "$ROOTFS/home/reimsbuntu/.config/gtk-3.0/bookmarks"
chown -R 1000:1000 "$ROOTFS/home/reimsbuntu/.config" 2>/dev/null || true

# Вшиваем правило udev для проброса USB/Bluetooth в QEMU/reims-ctl
cat << 'UDEV_USB' > "$ROOTFS/etc/udev/rules.d/70-reims-ctl-usb.rules"
SUBSYSTEM=="usb", MODE="0666"
UDEV_USB

# Устанавливаем ядро Linux 7.3 OEM (требуется для 3D-ускорения reims-vgpu) и удаляем старое ядро 7.0* из rootfs
echo "=== Replacing Kernel 7.0 with Linux 7.3 OEM inside rootfs ==="
mount --bind /dev "$ROOTFS/dev" || true
mount --bind /proc "$ROOTFS/proc" || true
mount --bind /sys "$ROOTFS/sys" || true
cp -f /etc/resolv.conf "$ROOTFS/etc/resolv.conf" 2>/dev/null || true
chroot "$ROOTFS" apt-get update -qq
DEBIAN_FRONTEND=noninteractive chroot "$ROOTFS" apt-get install -y --no-install-recommends linux-image-7.3.0-1007-oem linux-headers-7.3.0-1007-oem linux-modules-7.3.0-1007-oem
if ls "$ROOTFS/boot/vmlinuz-7.3."* >/dev/null 2>&1; then
    DEBIAN_FRONTEND=noninteractive chroot "$ROOTFS" apt-get purge -y 'linux-image-7.0*' 'linux-headers-7.0*' 'linux-modules-7.0*' 'linux-modules-extra-7.0*' 'linux-headers-generic' 'linux-image-generic' || true
    DEBIAN_FRONTEND=noninteractive chroot "$ROOTFS" apt-get autoremove -y --purge || true
fi
chroot "$ROOTFS" apt-get clean
rm -rf "$ROOTFS/var/lib/apt/lists/"*
umount -lf "$ROOTFS/dev" "$ROOTFS/proc" "$ROOTFS/sys" 2>/dev/null || true

# Разрешаем беспарольное управление Turbo Boost (sysfs) и службой throttled из Reimsbuntu Shell
cat << 'SUDO_TB' > "$ROOTFS/etc/sudoers.d/reimsbuntu-turbo"
%sudo ALL=(ALL) NOPASSWD: /usr/bin/tee /sys/devices/system/cpu/intel_pstate/no_turbo, /usr/bin/tee /sys/devices/system/cpu/cpufreq/boost, /usr/bin/tee /sys/devices/system/cpu/cpufreq/policy*/boost, /usr/bin/systemctl start throttled, /usr/bin/systemctl stop throttled, /usr/bin/systemctl restart throttled
SUDO_TB
chmod 0440 "$ROOTFS/etc/sudoers.d/reimsbuntu-turbo"

# Разрешаем сброс захвата ввода (XF86Ungrab) для оконного режима reims-vgpu
mkdir -p "$ROOTFS/etc/X11/xorg.conf.d"
cat << 'XORG_UNGRAB' > "$ROOTFS/etc/X11/xorg.conf.d/10-reims-ungrab.conf"
Section "ServerFlags"
    Option "AllowDeactivateGrabs" "true"
EndSection
XORG_UNGRAB

# Вшиваем графическую утилиту обновления reims-ctl и vGPU
cp -f "$SRC_DIR/bin/reimsbuntu-reims-updater" "$ROOTFS/usr/local/bin/reimsbuntu-reims-updater"
chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-reims-updater"

# Вшиваем менеджер установки и обновления Deskflow
cp -f "$SRC_DIR/bin/reimsbuntu-deskflow-mgr" "$ROOTFS/usr/local/bin/reimsbuntu-deskflow-mgr"
chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-deskflow-mgr"

# Глобальное отключение всплывающего окна автообновления в Deskflow
mkdir -p "$ROOTFS/etc/xdg/Deskflow"
cat << 'DF_CFG' > "$ROOTFS/etc/xdg/Deskflow/Deskflow.conf"
[General]
enableUpdateCheck=false

[core]
lastVersion=1.27.0.0
DF_CFG

# Автоматическая синхронизация версии Deskflow после любого обновления пакета
cp -f "$SRC_DIR/bin/reimsbuntu-sync-deskflow-ver" "$ROOTFS/usr/local/bin/reimsbuntu-sync-deskflow-ver"
chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-sync-deskflow-ver"
echo 'DPkg::Post-Invoke { "/usr/local/bin/reimsbuntu-sync-deskflow-ver || true"; };' > "$ROOTFS/etc/apt/apt.conf.d/99-reimsbuntu-deskflow"

# Вшиваем лаунчер/автоустановщик диспетчера задач Resources (нулевая фоновая нагрузка)
cp -f "$SRC_DIR/bin/reimsbuntu-taskmgr" "$ROOTFS/usr/local/bin/reimsbuntu-taskmgr"
chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-taskmgr"

# Независимый аварийный док отката Shell и авто-бекап перед OTA-обновлением
cp -f "$SRC_DIR/bin/reimsbuntu-ota-backup" "$ROOTFS/usr/local/bin/reimsbuntu-ota-backup"
cp -f "$SRC_DIR/bin/reimsbuntu-failsafe-dock" "$ROOTFS/usr/local/bin/reimsbuntu-failsafe-dock"
chmod +x "$ROOTFS/usr/local/bin/reimsbuntu-ota-backup" "$ROOTFS/usr/local/bin/reimsbuntu-failsafe-dock"
echo '%sudo ALL=(ALL) NOPASSWD: /usr/local/bin/reimsbuntu-ota-backup' > "$ROOTFS/etc/sudoers.d/reimsbuntu-ota-backup"
chmod 0440 "$ROOTFS/etc/sudoers.d/reimsbuntu-ota-backup"

# SECURITY_CLEAN_ISO: защита системного кода (root:root) и удаление любых приватных следов среды сборки
chown -R root:root "$ROOTFS/usr/lib/reimsbuntu" "$ROOTFS/usr/local/bin"
find "$ROOTFS/usr/lib/reimsbuntu" -type d -exec chmod 755 {} +
find "$ROOTFS/usr/lib/reimsbuntu" -type f -exec chmod 644 {} +
chmod 755 "$ROOTFS/usr/local/bin/"reimsbuntu-* "$ROOTFS/usr/local/bin/rb-save" "$ROOTFS/usr/local/bin/rb-back" 2>/dev/null || true

rm -rf "$ROOTFS/home/m1xpkv" "$ROOTFS/root/.config/gh" "$ROOTFS/root/.ssh" "$ROOTFS/root/.bash_history" "$ROOTFS/var/backups/reimsbuntu-ota"
mkdir -p "$ROOTFS/etc/skel/.config/openbox"
cat << 'OB_AUTO' > "$ROOTFS/etc/skel/.config/openbox/autostart"
setsid /usr/local/bin/reimsbuntu-failsafe-dock >/dev/null 2>&1 &
OB_AUTO

# Гарантированный автовход Live-сессии SDDM без пароля
chroot "$ROOTFS" id -u reims >/dev/null 2>&1 || chroot "$ROOTFS" useradd -m -s /bin/bash -G sudo,adm,video,audio,plugdev,netdev,kvm reims
chroot "$ROOTFS" passwd -d reims >/dev/null 2>&1 || true
chroot "$ROOTFS" chown -R reims:reims /home/reims
mkdir -p "$ROOTFS/etc/sddm.conf.d"
cat << 'SDDM_AUTO' > "$ROOTFS/etc/sddm.conf.d/autologin.conf"
[Autologin]
User=reims
Session=reimsbuntu.desktop
Relogin=true
SDDM_AUTO

echo "ALL ALL=(ALL) NOPASSWD: /usr/sbin/rdmsr, /usr/bin/rdmsr" > "$ROOTFS/etc/sudoers.d/reimsbuntu-rdmsr"
chmod 0440 "$ROOTFS/etc/sudoers.d/reimsbuntu-rdmsr"

echo "ALL ALL=(ALL) NOPASSWD: /usr/bin/timedatectl, /usr/sbin/hwclock, /sbin/hwclock, /usr/bin/systemctl restart systemd-timesyncd, /usr/bin/systemctl enable --now systemd-timesyncd" > "$ROOTFS/etc/sudoers.d/reimsbuntu-time"
chmod 0440 "$ROOTFS/etc/sudoers.d/reimsbuntu-time"
