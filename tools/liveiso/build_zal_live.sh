#!/bin/bash
# build_zal_live.sh — Debian 13 (trixie) live ISO with the ZAL payload.
#
# Every workaround here corresponds to a numbered defect in
# LIVE-BUILD-DEFECTS.md, observed while building, not read in a manual.
#
# Verified: ISO builds, boots in QEMU to a login prompt, user logs in, the
# payload runs. See LIVE-BUILD-DEFECTS.md §14 for the transcript.
#
# Requires: live-build, grub-mkrescue (grub-common + grub-pc-bin + grub-efi-amd64-bin),
#           xorriso, mtools, sudo, qemu-system-x86_64 (for verify).
set -euo pipefail

WORK="${1:-$PWD/zal-live}"
PAYLOAD="${2:-}"                  # optional dir copied to /opt/zal in the image
OUT="${OUT:-$PWD/zal-live.iso}"
DIST=trixie
ARCH=amd64
USERNAME="${USERNAME:-zal}"       # login user; default password is "live"
HOSTNAME_="${HOSTNAME_:-iranvij}"

say() { printf '\n== %s\n' "$*"; }

# --- defect 6: live-build can overwrite the host's /bin/true ------------------
# Patch the local copy before it runs. Idempotent.
SSD_LINE='		ln -fs /bin/true chroot/usr/sbin/start-stop-daemon'
if grep -qxF "$SSD_LINE" /usr/lib/live/build/lb_chroot_dpkg 2>/dev/null; then
	say "patching lb_chroot_dpkg (defect 6: stub escapes the chroot)"
	sudo cp -n /usr/lib/live/build/lb_chroot_dpkg /usr/lib/live/build/lb_chroot_dpkg.orig
	sudo python3 - <<-'PY'
	p = '/usr/lib/live/build/lb_chroot_dpkg'
	s = open(p).read()
	bad = "\t\tln -fs /bin/true chroot/usr/sbin/start-stop-daemon\n"
	good = ("\t\tprintf '#!/bin/sh\\nexit 0\\n' > chroot/usr/sbin/start-stop-daemon\n"
	        "\t\tchmod 755 chroot/usr/sbin/start-stop-daemon\n")
	assert bad in s
	open(p, 'w').write(s.replace(bad, good))
	PY
fi

rm -rf "$WORK"; mkdir -p "$WORK"; cd "$WORK"

say "lb config"
lb config \
	--mode debian \
	--distribution "$DIST" \
	--architectures "$ARCH" \
	--archive-areas 'main non-free-firmware' \
	--binary-images iso \
	--initsystem systemd \
	--security false \
	--firmware-chroot false \
	--debian-installer false \
	--bootappend-live "boot=live components username=${USERNAME} hostname=${HOSTNAME_}" \
	--iso-application 'ZAL Live OS' \
	--iso-volume 'ZAL_LIVE' >/dev/null

sed -i 's/^LB_WIN32_LOADER=.*/LB_WIN32_LOADER="false"/' config/binary   # defect 5

mkdir -p config/archives config/package-lists config/hooks/normal \
         config/includes.chroot/opt/zal

# defect 1
printf 'deb http://security.debian.org/debian-security %s-security main\n' "$DIST" \
	> config/archives/security.list.chroot

# defect 15: ship the means to verify the image from inside the image
cat > config/package-lists/zal.list.chroot <<'EOF'
live-boot
linux-image-amd64
systemd-sysv
python3
python3-pytest
sqlite3
sudo
nano
ca-certificates
EOF

# defect 9
cat > config/hooks/normal/0010-rsvg-shim.hook.chroot <<'EOF'
#!/bin/sh
set -e
[ -x /usr/bin/rsvg ] && exit 0
cat > /usr/bin/rsvg <<'SHIM'
#!/bin/sh
opts=""; files=""
while [ $# -gt 0 ]; do
  case "$1" in
    --format) opts="$opts --format=$2"; shift 2 ;;
    --height) opts="$opts -h $2"; shift 2 ;;
    --width)  opts="$opts -w $2"; shift 2 ;;
    *)        files="$files $1"; shift ;;
  esac
done
set -- $files
exec rsvg-convert $opts -o "$2" "$1"
SHIM
chmod 755 /usr/bin/rsvg
EOF
chmod 755 config/hooks/normal/0010-rsvg-shim.hook.chroot

if [ -n "$PAYLOAD" ] && [ -d "$PAYLOAD" ]; then
	cp -a "$PAYLOAD"/. config/includes.chroot/opt/zal/
	say "payload: $(find config/includes.chroot/opt/zal -type f | wc -l) files -> /opt/zal"
fi

say "lb build (chroot + squashfs; ~15 min, downloads ~1 GB)"
sudo lb build

# --- defects 10-14: build the ISO ourselves -----------------------------------
# live-build's syslinux path is broken for --mode debian and its grub2 El Torito
# image does not boot. grub-mkrescue produces BIOS + UEFI entries that do.
say "assembling the ISO with grub-mkrescue"
TREE="$WORK/isotree"
rm -rf "$TREE"; mkdir -p "$TREE/live" "$TREE/boot/grub"

SRC=""
for cand in "$WORK/binary/live" "$WORK/chroot/binary/live"; do
	[ -d "$cand" ] && SRC="$cand" && break
done
if [ -z "$SRC" ]; then
	ISO=$(ls "$WORK"/*.iso 2>/dev/null | head -1)
	[ -n "$ISO" ] || { echo "no binary/live tree and no ISO to extract from" >&2; exit 1; }
	xorriso -osirrox on -indev "$ISO" -extract /live "$TREE/live" >/dev/null
else
	sudo cp -a "$SRC"/. "$TREE/live/"
fi
sudo chown -R "$(id -u):$(id -g)" "$TREE"; chmod -R u+w "$TREE"
mv "$TREE"/live/vmlinuz-*  "$TREE/live/vmlinuz"
mv "$TREE"/live/initrd.img-* "$TREE/live/initrd.img"

# serial console turns "it boots" into an assertion a script can check
cat > "$TREE/boot/grub/grub.cfg" <<EOF
serial --unit=0 --speed=115200
terminal_input console serial
terminal_output console serial
set timeout=3
set default=0
menuentry "ZAL Live OS" {
    linux /live/vmlinuz boot=live components username=${USERNAME} hostname=${HOSTNAME_} console=tty0 console=ttyS0,115200
    initrd /live/initrd.img
}
menuentry "ZAL Live OS (no serial)" {
    linux /live/vmlinuz boot=live components username=${USERNAME} hostname=${HOSTNAME_}
    initrd /live/initrd.img
}
EOF

grub-mkrescue -o "$OUT" "$TREE" -- -volid ZAL_LIVE
say "built: $OUT ($(du -h "$OUT" | cut -f1))"
xorriso -indev "$OUT" -report_el_torito plain 2>/dev/null | grep -E 'El Torito boot img' || true
say "verify with: tools/liveiso/verify.py --mode zalos --iso $OUT"
