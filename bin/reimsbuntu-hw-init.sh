#!/bin/bash
modprobe msr 2>/dev/null || true
modprobe zram 2>/dev/null || true
modprobe vfio-pci 2>/dev/null || true
modprobe i2c-dev 2>/dev/null || true

if grep -q "GenuineIntel" /proc/cpuinfo; then
    modprobe kvm_intel nested=1 2>/dev/null || true
    modprobe coretemp 2>/dev/null || true
elif grep -q "AuthenticAMD" /proc/cpuinfo; then
    modprobe kvm_amd nested=1 2>/dev/null || true
    modprobe k10temp 2>/dev/null || true
fi

for mod in nct6775 it87 dell_smm_hwmon thinkpad_acpi asus_wmi gigabyte_wmi; do
    modprobe "$mod" 2>/dev/null || true
done

chmod a+r /dev/cpu/*/msr 2>/dev/null || true
chmod -R a+r /sys/class/powercap/ 2>/dev/null || true
