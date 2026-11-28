#!/bin/sh
# Build a minimal hybrid BIOS+UEFI bootable ISO with GRUB, and nothing else.
# This is the part that can be verified anywhere in minutes. For a full Debian
# live system see the live-build path in skills/linux-live-iso-builder.
#   ./build_min.sh out.iso [label]
set -eu
OUT="${1:-miras-live.iso}"; LABEL="${2:-MIRAS}"
command -v grub-mkrescue >/dev/null || { echo "need grub-mkrescue (grub-pc-bin, grub-efi-amd64-bin, mtools, xorriso)"; exit 2; }
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
mkdir -p "$W/iso/boot/grub" "$W/iso/live"
cat > "$W/iso/boot/grub/grub.cfg" <<CFG
set timeout=3
set default=0
serial --unit=0 --speed=115200
terminal_input serial console
terminal_output serial console
menuentry "$LABEL Live - boot check" {
  echo "MIRAS-LIVE-ISO-BOOT-OK"
  sleep 3
  halt
}
menuentry "Halt" { halt }
CFG
echo "$LABEL live payload goes here (squashfs, kernel, initrd)" > "$W/iso/live/README.txt"
grub-mkrescue -o "$OUT" "$W/iso" >/dev/null 2>&1
echo "built: $OUT"
