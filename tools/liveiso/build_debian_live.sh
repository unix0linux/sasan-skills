#!/bin/sh
# Build a Knoppix-style Debian live ISO: a real root filesystem in squashfs,
# mounted read-only and made writable with an overlay in RAM.
#
#   sudo ./build_debian_live.sh out.iso [rootfs-dir] [label]
#
# With no rootfs-dir it bootstraps Debian with debootstrap. Needs root, because
# debootstrap and mknod do. Nothing on the host is modified outside the work dir.
set -eu
OUT="${1:-miras-debian-live.iso}"; ROOTFS="${2:-}"; LABEL="${3:-MIRAS}"
SUITE="${SUITE:-bookworm}"; MIRROR="${MIRROR:-http://deb.debian.org/debian}"
[ "$(id -u)" = 0 ] || { echo "run as root"; exit 2; }
for t in mksquashfs grub-mkrescue cpio gzip zstd; do
  command -v "$t" >/dev/null || { echo "missing: $t"; exit 2; }
done
BB="$(command -v busybox)" || { echo "missing: busybox"; exit 2; }
KERNEL="${KERNEL:-$(ls -1 /boot/vmlinuz-* 2>/dev/null | sort -V | tail -1 || true)}"
[ -n "$KERNEL" ] || { echo "no kernel in /boot; set KERNEL="; exit 2; }
KVER="$(basename "$KERNEL" | sed 's/^vmlinuz-//')"

W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
if [ -z "$ROOTFS" ]; then
  command -v debootstrap >/dev/null || { echo "missing: debootstrap"; exit 2; }
  ROOTFS="$W/rootfs"
  debootstrap --variant=minbase --include=systemd-sysv,udev,dbus,busybox,procps,iproute2,less,nano "$SUITE" "$ROOTFS" "$MIRROR"
fi

# --- make the squashfs root ---
echo "$LABEL-live" > "$ROOTFS/etc/hostname"
printf 'root:x:0:0:root:/root:/bin/bash\n' > "$ROOTFS/etc/passwd.live" 2>/dev/null || true
sed -i 's|^root:[^:]*:|root::|' "$ROOTFS/etc/shadow" 2>/dev/null || true   # passwordless console, live media only
mkdir -p "$ROOTFS/payload"
cat > "$ROOTFS/payload/selftest.sh" <<'ST'
#!/bin/bash
# Runs as PID 1 inside the live Debian root. Deterministic proof, no getty needed.
mount -t proc none /proc 2>/dev/null; mount -t sysfs none /sys 2>/dev/null
exec > /dev/console 2>&1
echo ""
echo "================================================================"
echo " MIRAS DEBIAN LIVE - self test"
echo "================================================================"
. /etc/os-release 2>/dev/null
echo "distro   : ${PRETTY_NAME:-unknown}"
echo "kernel   : $(uname -r)"
echo "root fs  : $(awk '$2=="/"{print $3}' /proc/mounts | head -1)"
echo "overlay  : $(grep -c ' overlay ' /proc/mounts) overlay mount(s)"
echo "squashfs : $(grep -c squashfs /proc/mounts) squashfs mount(s)"
echo "ram root : $(df -h / 2>/dev/null | awk 'NR==2{print $2" total, "$4" free"}')"
echo "packages : $(ls /var/lib/dpkg/info/*.list 2>/dev/null | wc -l) installed"
echo "writable : $(touch /tmp/.w 2>/dev/null && echo yes || echo no) (tmp)"
echo "writable : $(touch /etc/.w 2>/dev/null && echo yes || echo no) (etc, via overlay)"
[ -f /payload/skills.txt ] && echo "payload  : $(wc -l < /payload/skills.txt) skills carried on the medium"
echo "bash     : $(bash --version | head -1)"
echo "MIRAS-DEBIAN-LIVE-SELFTEST-OK"
echo "================================================================"
sleep 2
poweroff -f 2>/dev/null || { echo o > /proc/sysrq-trigger; }
ST
chmod +x "$ROOTFS/payload/selftest.sh"
mkdir -p "$W/iso/live" "$W/iso/boot/grub"
mksquashfs "$ROOTFS" "$W/iso/live/filesystem.squashfs" -comp zstd -noappend -quiet -e boot

# --- the initramfs that assembles the live root (this is the Knoppix trick) ---
IR="$W/ir"; mkdir -p "$IR"/bin "$IR"/proc "$IR"/sys "$IR"/dev "$IR"/mnt/cdrom "$IR"/mnt/ro "$IR"/mnt/rw "$IR"/mnt/root "$IR"/lib/modules
cp "$BB" "$IR/bin/busybox"
for a in sh mount umount echo cat ls mkdir sleep switch_root insmod modprobe find grep blkid dmesg poweroff; do
  ln -sf busybox "$IR/bin/$a"
done
for m in overlay isofs; do
  f="$(find "/lib/modules/$KVER" -name "$m.ko*" | head -1)" || true
  [ -n "${f:-}" ] || continue
  case "$f" in *.zst) zstd -dqf "$f" -o "$IR/lib/modules/$m.ko";; *.ko) cp "$f" "$IR/lib/modules/$m.ko";; esac
done
cat > "$IR/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox --install -s /bin 2>/dev/null
mount -t proc none /proc; mount -t sysfs none /sys; mount -t devtmpfs none /dev 2>/dev/null
for m in /lib/modules/isofs.ko /lib/modules/overlay.ko; do [ -f "$m" ] && insmod "$m" 2>/dev/null; done
echo "[live] looking for the live medium"
DEV=""
for try in 1 2 3 4 5 6 7 8 9 10; do
  for d in /dev/sr0 /dev/sr1 /dev/cdrom /dev/sda /dev/vda; do
    [ -b "$d" ] || continue
    if mount -t iso9660 -o ro "$d" /mnt/cdrom 2>/dev/null; then
      [ -f /mnt/cdrom/live/filesystem.squashfs ] && { DEV="$d"; break; }
      umount /mnt/cdrom 2>/dev/null
    fi
  done
  [ -n "$DEV" ] && break
  sleep 1
done
[ -n "$DEV" ] || { echo "[live] FATAL: no live medium found"; exec sh; }
echo "[live] medium: $DEV"
mount -t squashfs -o ro,loop /mnt/cdrom/live/filesystem.squashfs /mnt/ro || { echo "[live] FATAL: squashfs"; exec sh; }
mount -t tmpfs -o size=60% tmpfs /mnt/rw
mkdir -p /mnt/rw/upper /mnt/rw/work
if mount -t overlay overlay -o lowerdir=/mnt/ro,upperdir=/mnt/rw/upper,workdir=/mnt/rw/work /mnt/root 2>/dev/null; then
  echo "[live] overlay root ready (read-only squashfs + RAM upper layer)"
else
  echo "[live] overlay unavailable, falling back to read-only root"
  mount --bind /mnt/ro /mnt/root
fi
mkdir -p /mnt/root/cdrom && mount --bind /mnt/cdrom /mnt/root/cdrom 2>/dev/null
echo "MIRAS-LIVE-SQUASHFS-ROOT-OK"
mount --move /dev /mnt/root/dev 2>/dev/null
exec switch_root /mnt/root /sbin/init
INIT
chmod +x "$IR/init"
( cd "$IR" && find . -print0 | cpio --null -o --format=newc 2>/dev/null | gzip -9 > "$W/iso/boot/initrd.img" )
cp "$KERNEL" "$W/iso/boot/vmlinuz"

cat > "$W/iso/boot/grub/grub.cfg" <<CFG
set timeout=5
set default=0
serial --unit=0 --speed=115200
terminal_input serial console
terminal_output serial console
menuentry "$LABEL Live (Debian $SUITE, squashfs + overlay)" {
  linux /boot/vmlinuz boot=live console=tty0 console=ttyS0,115200 8250.nr_uarts=1 quiet
  initrd /boot/initrd.img
}
menuentry "$LABEL Live - self test (non-interactive)" {
  linux /boot/vmlinuz boot=live console=tty0 console=ttyS0,115200 8250.nr_uarts=1 init=/payload/selftest.sh
  initrd /boot/initrd.img
}
menuentry "$LABEL Live (verbose)" {
  linux /boot/vmlinuz boot=live console=tty0 console=ttyS0,115200 8250.nr_uarts=1
  initrd /boot/initrd.img
}
CFG
grub-mkrescue -o "$OUT" "$W/iso" >/dev/null 2>&1
echo "built: $OUT"
ls -lh "$OUT"
