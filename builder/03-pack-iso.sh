#!/bin/bash
set -e

WORK_DIR="/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-OS-Builder/work"
ROOTFS="$WORK_DIR/rootfs"
ISO_DIR="$WORK_DIR/iso"
OUT_ISO="/home/m1xpkv/Reimsbuntu-Project/Reimsbuntu-1.3.0-x86_64.iso"

echo "=== [1/4] Preparing ISO staging directory & extracting Kernel/Initrd ==="
sudo rm -rf "$ISO_DIR"
mkdir -p "$ISO_DIR/live" "$ISO_DIR/boot/grub" "$ISO_DIR/EFI/BOOT" "$ISO_DIR/EFI/ubuntu"

VMLINUZ=$(ls -1 "$ROOTFS/boot/vmlinuz-"* | sort -V | tail -n 1)
INITRD=$(ls -1 "$ROOTFS/boot/initrd.img-"* | sort -V | tail -n 1)
sudo cp "$VMLINUZ" "$ISO_DIR/live/vmlinuz"
sudo cp "$INITRD" "$ISO_DIR/live/initrd"

echo "=== [2/4] Compressing rootfs into filesystem.squashfs (zstd) ==="
sudo mksquashfs "$ROOTFS" "$ISO_DIR/live/filesystem.squashfs" \
    -comp zstd -Xcompression-level 19 -b 1M \
    -e boot/vmlinuz* boot/initrd.img*

echo "=== [3/4] Creating Signed Shim + GRUB UEFI Secure Boot loaders ==="
cat << 'GRUBEOF' > "$ISO_DIR/boot/grub/grub.cfg"
search --no-floppy --set=root --label REIMSBUNTU_1_3
set default=0
set timeout=5

menuentry "Reimsbuntu OS 1.3.0 (Boot to Reimsbuntu Shell)" {
    linux /live/vmlinuz boot=live components fsck.mode=skip casper-md5check.skip quiet splash plymouth.enable=1 loglevel=3 vt.global_cursor_default=0 nvidia.NVreg_PreserveVideoMemoryAllocations=0
    initrd /live/initrd
}

menuentry "Reimsbuntu OS 1.3.0 (Safe Graphics / nomodeset)" {
    linux /live/vmlinuz boot=live components nomodeset quiet splash
    initrd /live/initrd
}
GRUBEOF

cat << 'STUBEOF' > "$ISO_DIR/EFI/BOOT/grub.cfg"
search --no-floppy --set=root --label REIMSBUNTU_1_3
set prefix=($root)/boot/grub
configfile $prefix/grub.cfg
STUBEOF
cp -f "$ISO_DIR/EFI/BOOT/grub.cfg" "$ISO_DIR/EFI/ubuntu/grub.cfg"

SHIM_BIN="$ROOTFS/usr/lib/shim/shimx64.efi.signed"
[ -f "$SHIM_BIN" ] || SHIM_BIN="/usr/lib/shim/shimx64.efi.signed"

MM_BIN="$ROOTFS/usr/lib/shim/mmx64.efi"
[ -f "$MM_BIN" ] || MM_BIN="/usr/lib/shim/mmx64.efi"

GRUB_SIGNED="$ROOTFS/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed"
[ -f "$GRUB_SIGNED" ] || GRUB_SIGNED="/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed"

cp -f "$SHIM_BIN" "$ISO_DIR/EFI/BOOT/BOOTX64.EFI"
cp -f "$MM_BIN" "$ISO_DIR/EFI/BOOT/mmx64.efi"
cp -f "$GRUB_SIGNED" "$ISO_DIR/EFI/BOOT/grubx64.efi"
cp -f "$GRUB_SIGNED" "$ISO_DIR/EFI/ubuntu/grubx64.efi"

dd if=/dev/zero of="$ISO_DIR/boot/grub/efiboot.img" bs=1M count=16
mkfs.vfat "$ISO_DIR/boot/grub/efiboot.img"
mmd -i "$ISO_DIR/boot/grub/efiboot.img" ::/EFI ::/EFI/BOOT ::/EFI/ubuntu
mcopy -i "$ISO_DIR/boot/grub/efiboot.img" "$ISO_DIR/EFI/BOOT/BOOTX64.EFI" ::/EFI/BOOT/BOOTX64.EFI
mcopy -i "$ISO_DIR/boot/grub/efiboot.img" "$ISO_DIR/EFI/BOOT/mmx64.efi" ::/EFI/BOOT/mmx64.efi
mcopy -i "$ISO_DIR/boot/grub/efiboot.img" "$ISO_DIR/EFI/BOOT/grubx64.efi" ::/EFI/BOOT/grubx64.efi
mcopy -i "$ISO_DIR/boot/grub/efiboot.img" "$ISO_DIR/EFI/BOOT/grub.cfg" ::/EFI/BOOT/grub.cfg
mcopy -i "$ISO_DIR/boot/grub/efiboot.img" "$ISO_DIR/EFI/ubuntu/grubx64.efi" ::/EFI/ubuntu/grubx64.efi
mcopy -i "$ISO_DIR/boot/grub/efiboot.img" "$ISO_DIR/EFI/ubuntu/grub.cfg" ::/EFI/ubuntu/grub.cfg

echo "=== [4/4] Building hybrid bootable ISO image ==="
(cd "$ISO_DIR" && find . -type f ! -name md5sum.txt -exec md5sum {} + > md5sum.txt)
xorriso -as mkisofs \
    -iso-level 3 \
    -full-iso9660-filenames \
    -volid "REIMSBUNTU_1_3" \
    -eltorito-alt-boot \
    -e boot/grub/efiboot.img \
    -no-emul-boot \
    -isohybrid-gpt-basdat \
    -output "$OUT_ISO" \
    "$ISO_DIR"

ls -lh "$OUT_ISO"
echo "DONE: Secure Boot (Shim) enabled Reimsbuntu OS ISO created at $OUT_ISO"
