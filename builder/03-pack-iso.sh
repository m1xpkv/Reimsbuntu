#!/bin/bash
set -e

WORK_DIR="/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-OS-Builder/work"
ROOTFS="$WORK_DIR/rootfs"
ISO_DIR="$WORK_DIR/iso"
OUT_ISO="/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-1.2.0-x86_64.iso"

echo "=== [1/4] Preparing ISO staging directory & extracting Kernel/Initrd ==="
sudo rm -rf "$ISO_DIR"
mkdir -p "$ISO_DIR/live" "$ISO_DIR/boot/grub" "$ISO_DIR/EFI/BOOT"

VMLINUZ=$(ls -1 "$ROOTFS/boot/vmlinuz-"* | sort -V | tail -n 1)
INITRD=$(ls -1 "$ROOTFS/boot/initrd.img-"* | sort -V | tail -n 1)
sudo cp "$VMLINUZ" "$ISO_DIR/live/vmlinuz"
sudo cp "$INITRD" "$ISO_DIR/live/initrd"

echo "=== [2/4] Compressing rootfs into filesystem.squashfs (zstd) ==="
sudo mksquashfs "$ROOTFS" "$ISO_DIR/live/filesystem.squashfs" \
    -comp zstd -Xcompression-level 19 -b 1M \
    -e boot/vmlinuz* boot/initrd.img*

echo "=== [3/4] Creating GRUB UEFI & BIOS bootloaders ==="
cat << 'GRUBEOF' > "$ISO_DIR/boot/grub/grub.cfg"
search --no-floppy --set=root --label REIMSBUNTU_1_2
set default=0
set timeout=5

menuentry "Reimsbuntu OS (Boot to Reimsbuntu Shell)" {
    linux /live/vmlinuz boot=live components fsck.mode=skip casper-md5check.skip quiet splash plymouth.enable=1 loglevel=3 vt.global_cursor_default=0 nvidia.NVreg_PreserveVideoMemoryAllocations=0
    initrd /live/initrd
}

menuentry "Reimsbuntu OS (Safe Graphics / nomodeset)" {
    linux /live/vmlinuz boot=live components nomodeset quiet splash
    initrd /live/initrd
}
GRUBEOF

grub-mkstandalone \
    --format=x86_64-efi \
    --output="$ISO_DIR/EFI/BOOT/BOOTX64.EFI" \
    --locales="" \
    --fonts="" \
    "boot/grub/grub.cfg=$ISO_DIR/boot/grub/grub.cfg"

dd if=/dev/zero of="$ISO_DIR/boot/grub/efiboot.img" bs=1M count=10
mkfs.vfat "$ISO_DIR/boot/grub/efiboot.img"
mmd -i "$ISO_DIR/boot/grub/efiboot.img" ::/EFI ::/EFI/BOOT
mcopy -i "$ISO_DIR/boot/grub/efiboot.img" "$ISO_DIR/EFI/BOOT/BOOTX64.EFI" ::/EFI/BOOT/BOOTX64.EFI

echo "=== [4/4] Building hybrid bootable ISO image ==="
(cd "$ISO_DIR" && find . -type f ! -name md5sum.txt -exec md5sum {} + > md5sum.txt)
xorriso -as mkisofs \
    -iso-level 3 \
    -full-iso9660-filenames \
    -volid "REIMSBUNTU_1_2" \
    -eltorito-alt-boot \
    -e boot/grub/efiboot.img \
    -no-emul-boot \
    -isohybrid-gpt-basdat \
    -output "$OUT_ISO" \
    "$ISO_DIR"

ls -lh "$OUT_ISO"
echo "DONE: Bootable Reimsbuntu OS ISO created at $OUT_ISO"
