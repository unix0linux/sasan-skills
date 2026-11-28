#!/bin/sh
# Build a real bootable Linux live ISO: kernel + busybox initramfs + your payload.
# Unlike build_min.sh (GRUB only), this one reaches Linux userspace.
#
#   ./build_live.sh out.iso [payload-dir] [label]
#
# payload-dir, if given, is copied into /payload inside the live system and
# /payload/autorun.sh is executed if present. Everything runs from RAM; nothing
# on the host is mounted or modified.
set -eu
OUT="${1:-miras-live-linux.iso}"; PAYLOAD="${2:-}"; LABEL="${3:-MIRAS}"
for t in grub-mkrescue cpio gzip; do
  command -v "$t" >/dev/null || { echo "missing: $t"; exit 2; }
done
BB="$(command -v busybox || true)"
[ -n "$BB" ] || { echo "missing: busybox (apt install busybox-static)"; exit 2; }
KERNEL="${KERNEL:-$(ls -1 /boot/vmlinuz-* 2>/dev/null | sort -V | tail -1 || true)}"
[ -n "$KERNEL" ] && [ -r "$KERNEL" ] || { echo "no readable kernel in /boot; set KERNEL=/path/to/vmlinuz"; exit 2; }

W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
mkdir -p "$W/ir/bin" "$W/ir/proc" "$W/ir/sys" "$W/ir/dev" "$W/ir/payload" "$W/iso/boot/grub"
cp "$BB" "$W/ir/bin/busybox"
for a in sh mount umount echo cat ls mkdir sleep poweroff dmesg uname free df find grep ps vi wget; do
  ln -sf busybox "$W/ir/bin/$a"
done
[ -n "$PAYLOAD" ] && cp -a "$PAYLOAD/." "$W/ir/payload/" || true

cat > "$W/ir/init" <<INIT
#!/bin/busybox sh
/bin/busybox --install -s /bin 2>/dev/null
mount -t proc none /proc; mount -t sysfs none /sys; mount -t devtmpfs none /dev 2>/dev/null
echo ""
echo "================================================"
echo " $LABEL LIVE - userspace reached"
echo "================================================"
echo "kernel : \$(uname -r)"
echo "arch   : \$(uname -m)"
echo "memory : \$(free -m 2>/dev/null | awk '/Mem:/{print \$2" MB"}')"
echo "MIRAS-LIVE-USERSPACE-OK"
echo "================================================"
if [ -x /payload/autorun.sh ]; then
  echo "--- payload autorun.sh ---"
  /payload/autorun.sh || echo "payload exited \$?"
  echo "--- payload done ---"
fi
if grep -q miras.shell /proc/cmdline 2>/dev/null; then
  echo "interactive shell (miras.shell). exit to power off."
  setsid sh -c 'exec sh </dev/console >/dev/console 2>&1' || sh
else
  sleep 2
fi
poweroff -f
INIT
chmod +x "$W/ir/init"
( cd "$W/ir" && find . -print0 | cpio --null -o --format=newc 2>/dev/null | gzip -9 > "$W/iso/boot/initrd.img" )
cp "$KERNEL" "$W/iso/boot/vmlinuz"
cat > "$W/iso/boot/grub/grub.cfg" <<CFG
set timeout=3
set default=0
serial --unit=0 --speed=115200
terminal_input serial console
terminal_output serial console
menuentry "$LABEL Live (Linux + busybox)" {
  linux /boot/vmlinuz console=ttyS0,115200 quiet
  initrd /boot/initrd.img
}
menuentry "$LABEL Live - interactive shell" {
  linux /boot/vmlinuz console=ttyS0,115200 miras.shell
  initrd /boot/initrd.img
}
CFG
grub-mkrescue -o "$OUT" "$W/iso" >/dev/null 2>&1
echo "built: $OUT  (kernel $(basename "$KERNEL"))"
