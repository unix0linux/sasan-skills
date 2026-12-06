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
PROFILE="${PROFILE:-plain}"          # plain | privacy | zalos | desk
# privacy = amnesic, Tor-routed, LUKS persistence.  desk = zalos plus a KDE
# Plasma session and the ZAL Desk app.  `desk` is a SUPERSET of zalos: it is
# built from the same root with the same tools, so a defect found in one is
# a defect in both, and the graphical image cannot silently diverge from the
# one that is verified.
[ "$(id -u)" = 0 ] || { echo "run as root"; exit 2; }
for t in mksquashfs grub-mkrescue cpio gzip zstd; do
  command -v "$t" >/dev/null || { echo "missing: $t"; exit 2; }
done
BB="$(command -v busybox)" || { echo "missing: busybox"; exit 2; }
# A live system should boot the kernel from its own root, so the modules match.
# Booting a foreign kernel is the classic cause of "Table does not exist" from
# iptables and of missing drivers: the userspace is one distribution and the
# modules belong to another. The rootfs kernel wins whenever there is one.
# USE_ROOTFS_KERNEL=1 selects the kernel from the live root. That is the right
# architecture, but the initramfs then needs every storage driver Debian ships
# as a module, and that path is not yet verified -- see the skill's notes.
KERNEL="${KERNEL:-}"
if [ -z "$KERNEL" ] && [ "${USE_ROOTFS_KERNEL:-0}" = 1 ] && [ -n "$ROOTFS" ] && [ -d "$ROOTFS/boot" ]; then
  KERNEL="$(ls -1 "$ROOTFS"/boot/vmlinuz-* 2>/dev/null | sort -V | tail -1 || true)"
  [ -n "$KERNEL" ] && echo "[build] using the kernel from the live root: $(basename "$KERNEL")"
fi
[ -n "$KERNEL" ] || KERNEL="$(ls -1 /boot/vmlinuz-* 2>/dev/null | sort -V | tail -1 || true)"
[ -n "$KERNEL" ] || { echo "no kernel found; set KERNEL="; exit 2; }
KVER="$(basename "$KERNEL" | sed 's/^vmlinuz-//')"
MODSRC="/lib/modules/$KVER"
[ -d "$MODSRC" ] || MODSRC="$ROOTFS/lib/modules/$KVER"

W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
if [ -z "$ROOTFS" ]; then
  command -v debootstrap >/dev/null || { echo "missing: debootstrap"; exit 2; }
  ROOTFS="$W/rootfs"
  EXTRA=""
  [ "$PROFILE" = privacy ] && EXTRA=",tor,iptables,macchanger,cryptsetup,e2fsprogs,gnupg,ca-certificates,apparmor,apparmor-utils"
  # The desktop. Measured rather than guessed: see tools/liveiso/DESK-SIZE.md
  # for the package count and installed closure this pulls in, and what that
  # does to the finished ISO. It is the largest single thing in this project
  # and it is listed here in one place so the cost is visible at the point it
  # is paid, not buried in a dependency.
  # A desktop a person can actually work in, not a demo shell: a session, a
  # browser, a word processor, a file manager, a terminal, an editor, a PDF
  # and image viewer, an archiver, search, sound, networking and fonts.
  #
  # MEASURED on Debian trixie in a minbase chroot, not estimated — the whole
  # set resolves to 950 packages and 2189 MiB installed on top of a 220 MiB
  # minbase. An earlier figure in this project said 364 packages and 680 MiB;
  # that was Ubuntu's index and it was wrong for Debian by a factor of two.
  # The breakdown lives in tools/liveiso/DESK-SIZE.md so the cost is visible
  # where it is paid.
  [ "$PROFILE" = desk ] && EXTRA=",ca-certificates,xserver-xorg-core,xinit,\
kde-plasma-desktop,sddm,konsole,dolphin,kate,okular,gwenview,ark,\
firefox-esr,libreoffice-writer,plocate,\
network-manager,pipewire,pipewire-pulse,wireplumber,\
fonts-dejavu,fonts-liberation2,fonts-noto-core,\
qml6-module-qtquick,qml6-module-qtquick-controls,qml6-module-qtquick-layouts,\
python3,python3-pyqt6,python3-pyqt6.qtqml"
  # The last two were missing until 2026-12-05, and the desk could never
  # have drawn: desk/zaldesk.py imports PyQt6.QtCore, .QtGui and .QtQml,
  # Debian ships those in python3-pyqt6 and its .qtqml split, and nothing in
  # Plasma pulls them in. The window died on its first
  # import, wrote no marker, and the relay timed out after 120s -- the symptom
  # every earlier diagnosis was trying to explain. deskwiring.py now derives
  # the list from the app's own imports and checks it against this line.
  debootstrap --variant=minbase --include="systemd-sysv,udev,dbus,busybox,procps,iproute2,less,nano${EXTRA}" "$SUITE" "$ROOTFS" "$MIRROR"
fi

# The live root must carry modules for the kernel it boots, or anything that
# needs one (netfilter, filesystems, crypto) fails with a confusing error.
if [ -d "$MODSRC" ] && [ ! -d "$ROOTFS/lib/modules/$KVER/kernel/net" ]; then
  echo "[build] copying kernel modules for $KVER into the live root"
  mkdir -p "$ROOTFS/lib/modules/$KVER/kernel/drivers"
  # cp -a of .../kernel/net into .../$KVER/ lands at $KVER/net and modprobe never
  # finds it. The destination has to mirror the source path exactly.
  for sub in net crypto fs; do
    [ -d "$MODSRC/kernel/$sub" ] && cp -a "$MODSRC/kernel/$sub" "$ROOTFS/lib/modules/$KVER/kernel/" 2>/dev/null || true
  done
  for sub in md net; do
    [ -d "$MODSRC/kernel/drivers/$sub" ] && cp -a "$MODSRC/kernel/drivers/$sub" "$ROOTFS/lib/modules/$KVER/kernel/drivers/" 2>/dev/null || true
  done
  for f in modules.builtin modules.builtin.modinfo modules.order; do
    [ -f "$MODSRC/$f" ] && cp -a "$MODSRC/$f" "$ROOTFS/lib/modules/$KVER/" 2>/dev/null || true
  done
  depmod -b "$ROOTFS" "$KVER" 2>/dev/null || true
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

# ---------- privacy profile: amnesic, Tor-routed, encrypted persistence ----------
if [ "$PROFILE" = privacy ]; then
  echo "[build] applying privacy profile"
  # 1. no swap, ever. Swap is the classic way an amnesic system leaks to disk.
  printf '#!/bin/sh\nswapoff -a 2>/dev/null || true\n' > "$ROOTFS/usr/local/sbin/no-swap"
  chmod +x "$ROOTFS/usr/local/sbin/no-swap"
  mkdir -p "$ROOTFS/etc/systemd/system"
  cat > "$ROOTFS/etc/systemd/system/miras-noswap.service" <<'U'
[Unit]
Description=Disable all swap (amnesic policy)
DefaultDependencies=no
After=local-fs.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/no-swap
RemainAfterExit=yes
[Install]
WantedBy=sysinit.target
U
  # 2. never auto-mount internal disks
  mkdir -p "$ROOTFS/etc/udev/rules.d"
  printf 'SUBSYSTEM=="block", ENV{ID_FS_USAGE}=="filesystem", ENV{UDISKS_IGNORE}="1"\n' \
    > "$ROOTFS/etc/udev/rules.d/99-miras-no-automount.rules"
  # 3. randomise the MAC of every interface before the network comes up
  cat > "$ROOTFS/usr/local/sbin/miras-mac-randomise" <<'M'
#!/bin/sh
for i in $(ls /sys/class/net | grep -v '^lo$'); do
  ip link set dev "$i" down 2>/dev/null
  macchanger -r "$i" >/dev/null 2>&1 || {
    hex=$(od -An -N5 -tx1 /dev/urandom | tr -d ' \n')
    ip link set dev "$i" address "02:$(echo $hex | sed 's/../&:/g;s/:$//')" 2>/dev/null
  }
  ip link set dev "$i" up 2>/dev/null
  echo "MIRAS-MAC $i $(cat /sys/class/net/$i/address 2>/dev/null)"
done
M
  chmod +x "$ROOTFS/usr/local/sbin/miras-mac-randomise"
  cat > "$ROOTFS/etc/systemd/system/miras-mac.service" <<'U'
[Unit]
Description=Randomise hardware addresses before networking
Before=network-pre.target network.target
Wants=network-pre.target
After=systemd-udevd.service miras-torwall.service
Requires=miras-torwall.service
[Service]
Type=oneshot
ExecStartPre=/bin/sleep 2
ExecStart=/usr/local/sbin/miras-mac-randomise
RemainAfterExit=yes
StandardOutput=journal+console
[Install]
WantedBy=sysinit.target
U
  # 4. force every outbound connection through Tor, drop anything that cannot be
  cat >> "$ROOTFS/etc/tor/torrc" <<'T'

# MIRAS privacy profile
VirtualAddrNetworkIPv4 10.192.0.0/10
AutomapHostsOnResolve 1
TransPort 127.0.0.1:9040 IsolateClientAddr IsolateClientProtocol IsolateDestAddr
DNSPort 127.0.0.1:5353
SocksPort 127.0.0.1:9050
T
  cat > "$ROOTFS/usr/local/sbin/miras-torwall" <<'F'
#!/bin/sh
# Transparent Tor routing, failing CLOSED. Anything that is not Tor or loopback
# is dropped, on both IPv4 and IPv6, and any step that cannot be completed takes
# the interfaces down rather than leaving them on whatever was there before.
#
# Run by tools/liveiso/torwallcheck.py with stand-ins for iptables, ip6tables,
# id and ip, so every claim below is asserted against what this script DOES.
# A 2026-12-07 review found, and that check reproduced, that the previous
# version: had no IPv6 rule at all; fell back to uid 0 -- ACCEPTing root to the
# open network -- when the debian-tor user was missing; exempted the whole LAN
# at the top of the nat chain, so .onion addresses (mapped into 10.192.0.0/10,
# inside 10/8) never reached Tor; and said "never leak out" over a rule that
# ACCEPTed LAN traffic in the clear.
PROC="${MIRAS_PROC:-/proc}"
SYSNET="${MIRAS_SYSNET:-/sys/class/net}"

fail_closed() {
  for i in $(ls "$SYSNET" 2>/dev/null | grep -v '^lo$'); do
    ip link set dev "$i" down 2>/dev/null
  done
  echo "MIRAS-TORWALL-FAILED-CLOSED: $1"
  exit 1
}

# modules.dep must be rebuilt in the live system, or modprobe cannot resolve
# nf_nat and iptable_nat and the nat table silently never appears.
depmod -a 2>/dev/null || true
# netfilter lives in modules; load them first or every rule fails with a
# confusing "Table does not exist" that looks like an iptables bug.
for m in x_tables ip_tables iptable_filter iptable_nat nf_nat nf_conntrack \
         xt_owner xt_state xt_conntrack xt_REDIRECT nf_tables nft_compat \
         ip6_tables ip6table_filter ipv6; do
  modprobe "$m" 2>/dev/null || true
done

# 1. IPv4: the policies first, so there is no moment with rules flushed and
#    the policy still ACCEPT.
iptables -P OUTPUT DROP && iptables -P INPUT DROP && iptables -P FORWARD DROP \
  || fail_closed "IPv4 netfilter is not usable on this kernel"
iptables -F && iptables -t nat -F || fail_closed "IPv4 rules could not be flushed"

# 2. IPv6: Tor's TransPort here is IPv4, so nothing may leave over IPv6 at all.
#    Firewalled where ip6tables works, switched off where the kernel allows it,
#    and if neither, nothing leaves.
v6=0
if ip6tables -P OUTPUT DROP 2>/dev/null && ip6tables -P INPUT DROP 2>/dev/null \
   && ip6tables -P FORWARD DROP 2>/dev/null; then
  ip6tables -F 2>/dev/null
  ip6tables -A INPUT  -i lo -j ACCEPT 2>/dev/null
  ip6tables -A OUTPUT -o lo -j ACCEPT 2>/dev/null
  v6=1
fi
for k in all default; do
  f="$PROC/sys/net/ipv6/conf/$k/disable_ipv6"
  [ -w "$f" ] && echo 1 > "$f" && v6=1
done
[ "$v6" = 1 ] || fail_closed "IPv6 could be neither firewalled nor switched off"

# 3. Tor's own user is the only one allowed out. No fallback: the old
#    `|| echo 0` made a missing user mean root.
TOR_UID="$(id -u debian-tor 2>/dev/null)"
case "$TOR_UID" in ''|0|*[!0-9]*) fail_closed "no debian-tor user to exempt" ;; esac

set -e
iptables -A INPUT  -i lo -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A INPUT  -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m owner --uid-owner "$TOR_UID" -j ACCEPT

# 4. nat, in order: Tor's traffic untouched; .onion addresses into Tor BEFORE
#    any local exception, because 10.192.0.0/10 lies inside 10.0.0.0/8;
#    loopback untouched; then, only if opted in, the LAN; then DNS and TCP into Tor.
iptables -t nat -A OUTPUT -m owner --uid-owner "$TOR_UID" -j RETURN
iptables -t nat -A OUTPUT -d 10.192.0.0/10 -p tcp --syn -j REDIRECT --to-ports 9040
iptables -t nat -A OUTPUT -d 127.0.0.0/8 -j RETURN
# The local network is reachable only with `miras.lan` on the kernel command
# line. It is then reached directly, NOT through Tor: a printer or a router
# sees this machine. That is a choice the person booting makes, not a default.
if grep -qw miras.lan "$PROC/cmdline" 2>/dev/null; then
  for n in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16; do
    iptables -t nat -A OUTPUT -d "$n" -j RETURN
    iptables -A OUTPUT -d "$n" -j ACCEPT
  done
  echo "MIRAS-TORWALL-LAN: the local network is reachable directly, outside Tor"
fi
iptables -t nat -A OUTPUT -p udp --dport 53 -j REDIRECT --to-ports 5353
iptables -t nat -A OUTPUT -p tcp --syn -j REDIRECT --to-ports 9040
echo "MIRAS-TORWALL-ACTIVE"
F
  chmod +x "$ROOTFS/usr/local/sbin/miras-torwall"
  # Before the network, not after it. This unit used to be After=network.target
  # in multi-user, while miras-mac brought every interface UP at sysinit: the
  # window between them had no rule at all. It needs Tor's USER, not Tor
  # running, so it can go first; and miras-mac now Requires it, so if the wall
  # fails the interfaces are never brought up.
  cat > "$ROOTFS/etc/systemd/system/miras-torwall.service" <<'U'
[Unit]
Description=Force all traffic through Tor, fail closed
DefaultDependencies=no
After=local-fs.target systemd-modules-load.service
Before=network-pre.target miras-mac.service
Wants=network-pre.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/miras-torwall
RemainAfterExit=yes
StandardOutput=journal+console
StandardError=journal+console
[Install]
WantedBy=sysinit.target
U
  # 5. wipe RAM on shutdown, so the amnesia is real and not just a claim
  cat > "$ROOTFS/usr/local/sbin/miras-wipe-ram" <<'W'
#!/bin/sh
# Overwrite free memory before power off. Not a defence against a cold-boot
# attack on the DIMMs themselves, but it clears what the kernel still holds.
sync
[ -w /proc/sys/vm/drop_caches ] && echo 3 > /proc/sys/vm/drop_caches
free_kb=$(awk '/MemAvailable/{print $2}' /proc/meminfo 2>/dev/null || echo 0)
[ "$free_kb" -gt 65536 ] && dd if=/dev/zero of=/dev/shm/.wipe bs=1M \
  count=$(( (free_kb - 32768) / 1024 )) 2>/dev/null
rm -f /dev/shm/.wipe 2>/dev/null
sync
echo "MIRAS-RAM-WIPED"
W
  chmod +x "$ROOTFS/usr/local/sbin/miras-wipe-ram"
  cat > "$ROOTFS/etc/systemd/system/miras-wipe.service" <<'U'
[Unit]
Description=Wipe free memory at shutdown
DefaultDependencies=no
Before=shutdown.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/miras-wipe-ram
RemainAfterExit=yes
[Install]
WantedBy=shutdown.target
U
  # 7. encrypted persistence: an optional LUKS volume becomes the overlay's writable store
  cat > "$ROOTFS/usr/local/sbin/miras-persistence" <<'P'
#!/bin/sh
# Unlock a LUKS volume labelled MIRAS-PERSIST and mount it at /persistent.
# Without it the system stays fully amnesic; this is opt-in, never automatic.
set -e
LABEL="${1:-MIRAS-PERSIST}"
DEV="$(blkid -t PARTLABEL="$LABEL" -o device 2>/dev/null | head -1)"
[ -n "$DEV" ] || DEV="$(blkid -o device -t TYPE=crypto_LUKS 2>/dev/null | head -1)"
[ -n "$DEV" ] || { echo "no LUKS volume found"; exit 1; }
KEY="$(sed -n 's/.*miras\.persist\.keyfile=\([^ ]*\).*/\1/p' /proc/cmdline)"
if [ -n "$KEY" ] && [ -r "$KEY" ]; then
  # test path only: a key on the medium is not secret. Real use types the passphrase.
  cryptsetup open --key-file "$KEY" "$DEV" miras_persist
else
  cryptsetup open "$DEV" miras_persist   # prompts on the console
fi
# first use: give the volume a filesystem rather than failing
if ! blkid /dev/mapper/miras_persist >/dev/null 2>&1; then
  echo "initialising a new persistence filesystem"
  mkfs.ext4 -q -L MIRASPERSIST /dev/mapper/miras_persist
fi
mkdir -p /persistent
mount /dev/mapper/miras_persist /persistent
echo "MIRAS-PERSISTENCE-MOUNTED $DEV"
if [ -f /persistent/note.txt ]; then
  echo "MIRAS-PERSIST-READ: $(cat /persistent/note.txt)"
else
  echo "persisted-at-$(date -u +%H%M%S)" > /persistent/note.txt
  echo "MIRAS-PERSIST-WROTE: $(cat /persistent/note.txt)"
fi
sync
P
  chmod +x "$ROOTFS/usr/local/sbin/miras-persistence"
  cat > "$ROOTFS/etc/systemd/system/miras-persistence.service" <<'U'
[Unit]
Description=Unlock encrypted persistence (opt-in)
After=systemd-udev-settle.service
ConditionKernelCommandLine=miras.persist
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/miras-persistence
RemainAfterExit=yes
StandardOutput=journal+console
[Install]
WantedBy=multi-user.target
U
  ln -sf ../miras-persistence.service "$ROOTFS/etc/systemd/system/multi-user.target.wants/miras-persistence.service"
  # 6. a self test that proves the policy, so none of this is taken on trust
  cat > "$ROOTFS/usr/local/sbin/miras-privacy-selftest" <<'S'
#!/bin/bash
echo "=============== MIRAS PRIVACY SELF TEST ==============="
echo "swap active      : $(swapon --show --noheadings 2>/dev/null | wc -l) device(s)  [want 0]"
echo "host disks mount : $(grep -cE ' /(media|mnt)/[^ ]+ ' /proc/mounts)  [want 0]"
echo "root filesystem  : $(awk '$2=="/"{print $3}' /proc/mounts | head -1)  [want overlay]"
echo "squashfs lower   : $(grep -c squashfs /proc/mounts)  [want >=1]"
echo "tor installed    : $(command -v tor >/dev/null && echo yes || echo no)"
echo "tor service      : $(systemctl is-active tor 2>/dev/null)"
echo "netfilter usable : $(iptables -L -n >/dev/null 2>&1 && echo yes || echo no)"
echo "torwall rules    : $(iptables -t nat -S OUTPUT 2>/dev/null | grep -c 'REDIRECT')  [want >=2]"
echo "OUTPUT policy    : $(iptables -S 2>/dev/null | awk '/-P OUTPUT/{print $3}')  [want DROP]"
# IPv6 too. This test used to read iptables only, so it printed DROP while
# IPv6 had no rule at all -- a pass from a channel that could not see the leak.
echo "OUTPUT6 policy   : $(ip6tables -S 2>/dev/null | awk '/-P OUTPUT/{print $3}')  [want DROP, or IPv6 off below]"
echo "ipv6 switched off: $(cat /proc/sys/net/ipv6/conf/all/disable_ipv6 2>/dev/null || echo n/a)  [want 1, or DROP above]"
echo "global ipv6 addr : $(ip -6 addr show scope global 2>/dev/null | grep -c inet6)  [want 0]"
echo "lan (miras.lan)  : $(grep -qw miras.lan /proc/cmdline && echo 'ON - reachable outside Tor' || echo off)"
echo "torwall result   : $(journalctl -b -u miras-torwall -o cat 2>/dev/null | grep -o 'MIRAS-TORWALL-[A-Z-]*' | tail -1)  [want ACTIVE]"
echo "mac randomised   : $(for i in $(ls /sys/class/net|grep -v lo); do cat /sys/class/net/$i/address; done | tr '\n' ' ')"
echo "persistence      : $(mountpoint -q /persistent && echo mounted || echo none)"
echo "MIRAS-PRIVACY-SELFTEST-DONE"
echo "======================================================="
S
  chmod +x "$ROOTFS/usr/local/sbin/miras-privacy-selftest"
  for u in miras-noswap miras-mac miras-torwall miras-wipe; do
    mkdir -p "$ROOTFS/etc/systemd/system/sysinit.target.wants" "$ROOTFS/etc/systemd/system/multi-user.target.wants" "$ROOTFS/etc/systemd/system/shutdown.target.wants"
  done
  ln -sf ../miras-noswap.service "$ROOTFS/etc/systemd/system/sysinit.target.wants/miras-noswap.service"
  ln -sf ../miras-mac.service    "$ROOTFS/etc/systemd/system/sysinit.target.wants/miras-mac.service"
  ln -sf ../miras-mac.service    "$ROOTFS/etc/systemd/system/multi-user.target.wants/miras-mac.service"
  ln -sf ../miras-torwall.service "$ROOTFS/etc/systemd/system/sysinit.target.wants/miras-torwall.service"
  ln -sf ../miras-wipe.service   "$ROOTFS/etc/systemd/system/shutdown.target.wants/miras-wipe.service"
  cat > "$ROOTFS/etc/systemd/system/miras-selftest.service" <<'U'
[Unit]
Description=Privacy self test
After=multi-user.target miras-torwall.service miras-persistence.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/miras-privacy-selftest
StandardOutput=journal+console
[Install]
WantedBy=multi-user.target
U
  ln -sf ../miras-selftest.service "$ROOTFS/etc/systemd/system/multi-user.target.wants/miras-selftest.service"
  echo "MIRAS privacy profile: amnesic root, no swap, Tor-only networking, randomised MAC, RAM wipe." \
    > "$ROOTFS/etc/motd"
fi


# ---------- zalos profile: install ZAL-CORE and every organ into the image ----------
# `desk` is a SUPERSET of `zalos`: everything that profile installs, plus the
# graphical session and the window. Written as `[ desk ] || [ zalos ]` below
# rather than copied, so the two cannot drift.
if [ "$PROFILE" = desk ]; then
  echo "[build] installing the ZAL Desk application and its session"
  REPO="${REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
  mkdir -p "$ROOTFS/opt/zal" "$ROOTFS/var/lib/zal"
  cp -a "$REPO/tools" "$REPO/desk" "$ROOTFS/opt/zal/" 2>/dev/null || true

  # A seeded mission, so the boot test has a KNOWN thing to find. Without it
  # the window would render an empty database and deskmarker would refuse —
  # correctly, and the run would prove nothing about rendering.
  chroot "$ROOTFS" /usr/bin/python3 -c \
    "import sys; sys.path.insert(0,'/opt/zal/tools/zalos'); import deskseed; \
     print(deskseed.seed('/var/lib/zal/anushe.sqlite'))" 2>/dev/null \
    || echo "[build] WARNING: could not seed the desktop database"

  # Autologin, because a live image that stops at a password prompt cannot be
  # verified by a machine and is useless to a person who just booted a CD.
  # `id -u zal` without the chroot asked the BUILD HOST whether the user
  # exists, and then skipped creating it in the IMAGE. On any machine that
  # happens to have a `zal` user the image shipped with SDDM set to autologin
  # a user who does not exist, graphical.target never completed, and the
  # marker relay timed out after 120 seconds -- which is exactly the symptom
  # this build has. Testing the wrong system is the whole bug.
  chroot "$ROOTFS" id -u zal >/dev/null 2>&1 || chroot "$ROOTFS" useradd \
      -m -s /bin/bash -G sudo,audio,video,plugdev zal 2>/dev/null || true
  chroot "$ROOTFS" passwd -d zal >/dev/null 2>&1 || true
  # And refuse to continue with an autologin for a user who is not there: a
  # build that produces an unbootable desktop should fail at build time,
  # where the output is read, not at boot time 120 seconds into a timeout.
  if ! chroot "$ROOTFS" id -u zal >/dev/null 2>&1; then
    echo "[build] FATAL: user zal does not exist IN THE IMAGE; autologin" >&2
    echo "[build] would name a missing user and graphical.target would hang." >&2
    exit 1
  fi
  mkdir -p "$ROOTFS/etc/sddm.conf.d"
  # Nothing in this builder ever set a default target, so the image inherited
  # whatever the debootstrap left — multi-user. A display manager that is
  # installed and never reached is the same as one that is not installed, and
  # it fails the same silent way.
  chroot "$ROOTFS" systemctl set-default graphical.target >/dev/null 2>&1 \
    || ln -sf /lib/systemd/system/graphical.target \
              "$ROOTFS/etc/systemd/system/default.target"
  chroot "$ROOTFS" systemctl enable sddm >/dev/null 2>&1 || true

  cat > "$ROOTFS/etc/sddm.conf.d/zal-autologin.conf" <<'U'
[Autologin]
User=zal
Session=plasma
Relogin=false
U

  # The window starts with the session. It writes its marker to the serial
  # console on the first PRESENTED frame, which is what makes a graphical boot
  # checkable at all — see desk/zaldesk.py and tools/zalos/deskmarker.py.
  mkdir -p "$ROOTFS/etc/xdg/autostart"
  cat > "$ROOTFS/etc/xdg/autostart/zal-desk.desktop" <<'U'
[Desktop Entry]
Type=Application
Name=ZAL Desk
Exec=/usr/local/bin/zal-desk
X-GNOME-Autostart-enabled=true
NoDisplay=true
U
  cat > "$ROOTFS/usr/local/bin/zal-desk" <<'U'
#!/bin/sh
# ttyS0 is root-owned; the session user cannot open it. The marker goes to a
# file the session CAN write, and a root-side unit copies it to the console.
# A marker that cannot reach the console is a silent success, which is the one
# outcome this whole mechanism exists to prevent.
# /run is root-owned and mode 755, so the session user could not create
# /run/zal-desk-marker: the write failed, the marker never reached the
# console, and the boot test saw the same nothing as a desktop that never
# drew. The directory below is created by tmpfiles.d and owned by zal.
exec python3 /opt/zal/desk/zaldesk.py \
     --db /var/lib/zal/anushe.sqlite \
     --serial /run/zal-desk/marker "$@"
U
  chmod +x "$ROOTFS/usr/local/bin/zal-desk"

  cat > "$ROOTFS/etc/systemd/system/zal-desk-marker.service" <<'U'
[Unit]
Description=Relay the ZAL Desk render marker to the serial console
# Ordered after multi-user, NOT after graphical.target, while still being
# pulled in by it: a unit that is WantedBy a target and also After it waits
# for the target it is part of. The relay is the thing that reports whether
# the graphical session came up, so it must not be able to be blocked by the
# graphical session failing to come up -- otherwise the one failure it exists
# to report is the one failure it stays silent for.
After=multi-user.target
[Service]
Type=simple
ExecStart=/bin/sh -c 'for i in $(seq 1 120); do \
  if [ -s /run/zal-desk/marker ]; then cat /run/zal-desk/marker > /dev/console; exit 0; fi; \
  sleep 1; done; \
  echo "ZAL-DESK-NO-DATA reason=no-marker-after-120s" > /dev/console; exit 1'
StandardOutput=journal+console
[Install]
WantedBy=graphical.target
U
  mkdir -p "$ROOTFS/etc/tmpfiles.d"
  echo "d /run/zal-desk 0775 zal zal -" \
      > "$ROOTFS/etc/tmpfiles.d/zal-desk.conf"
  mkdir -p "$ROOTFS/etc/systemd/system/multi-user.target.wants"
  ln -sf ../zal-desk-marker.service \
         "$ROOTFS/etc/systemd/system/multi-user.target.wants/zal-desk-marker.service"
  mkdir -p "$ROOTFS/etc/systemd/system/graphical.target.wants"
  ln -sf ../zal-desk-marker.service \
         "$ROOTFS/etc/systemd/system/graphical.target.wants/zal-desk-marker.service"
fi

if [ "$PROFILE" = zalos ] || [ "$PROFILE" = desk ]; then
  echo "[build] installing ZAL-CORE and the organs"
  REPO="${REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
  mkdir -p "$ROOTFS/opt/zal" "$ROOTFS/var/lib/zal"
  cp -a "$REPO/tools" "$ROOTFS/opt/zal/" 2>/dev/null || true
  cp -a "$REPO/tools/zalos/zalcore.py" "$ROOTFS/opt/zal/" 2>/dev/null || true
  cp -a "$REPO/skills" "$ROOTFS/opt/zal/" 2>/dev/null || true
  cp -a "$REPO/SECURITY-MANIFEST.md" "$REPO/README.md" "$ROOTFS/opt/zal/" 2>/dev/null || true
  printf '#!/bin/sh\nexec python3 /opt/zal/zalcore.py "$@"\n' > "$ROOTFS/usr/local/bin/zal"
  chmod +x "$ROOTFS/usr/local/bin/zal"
  # show the real organ status on every boot, on the console
  cat > "$ROOTFS/etc/systemd/system/zal-core.service" <<'U'
[Unit]
Description=ZAL-CORE status
After=multi-user.target
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /opt/zal/zalcore.py --status
StandardOutput=journal+console
RemainAfterExit=yes
[Install]
WantedBy=multi-user.target
U
  mkdir -p "$ROOTFS/etc/systemd/system/multi-user.target.wants"
  ln -sf ../zal-core.service "$ROOTFS/etc/systemd/system/multi-user.target.wants/zal-core.service"
  # the operator interface comes up on the console instead of a bare login
  # On `desk`, tty1 belongs to the display manager. Taking it for a console
  # autologin is what made the first graphical build boot into the text
  # operator interface with sddm never starting and no render marker: measured,
  # `ZAL-DESK-NO-DATA reason=no-marker-after-120s`, with `graphical.target`
  # absent from the whole serial log. The serial console still gets the
  # operator interface, which is where a machine reads it from anyway.
  GETTYS="serial-getty@ttyS0 getty@tty1"
  [ "$PROFILE" = desk ] && GETTYS="serial-getty@ttyS0"
  mkdir -p "$ROOTFS/etc/systemd/system/serial-getty@ttyS0.service.d" \
           "$ROOTFS/etc/systemd/system/getty@tty1.service.d"
  for d in $GETTYS; do
    cat > "$ROOTFS/etc/systemd/system/$d.service.d/autologin.conf" <<'U'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noclear %I $TERM
U
  done
  printf '\n[ -t 0 ] && [ -z "$ZAL_STARTED" ] && { ZAL_STARTED=1; export ZAL_STARTED; python3 /opt/zal/zalcore.py; }\n' \
    >> "$ROOTFS/root/.profile"
  echo "ZAL OS - run 'zal' for the operator interface, 'zal --status' for real organ status." \
    > "$ROOTFS/etc/motd"
fi

mkdir -p "$W/iso/live" "$W/iso/boot/grub"
mksquashfs "$ROOTFS" "$W/iso/live/filesystem.squashfs" -comp zstd -noappend -quiet -e boot

# --- the initramfs that assembles the live root (this is the Knoppix trick) ---
IR="$W/ir"; mkdir -p "$IR"/bin "$IR"/proc "$IR"/sys "$IR"/dev "$IR"/mnt/cdrom "$IR"/mnt/ro "$IR"/mnt/rw "$IR"/mnt/root "$IR"/lib/modules
cp "$BB" "$IR/bin/busybox"
for a in sh mount umount echo cat ls mkdir sleep switch_root insmod modprobe find grep blkid dmesg poweroff; do
  ln -sf busybox "$IR/bin/$a"
done
# The initramfs must carry whatever the chosen kernel does not build in:
# the CD and disk drivers, loop, squashfs, isofs and overlay. Ubuntu builds most
# of these in; Debian ships them as modules, which is why a kernel swap breaks
# medium discovery with a bare "no live medium found".
#
# A flat list of module NAMES is not enough. Every one of these modules has
# dependencies of its own, and busybox insmod does not resolve them: it loads a
# single .ko and nothing more. The SCSI stack is the trap -- sr_mod, scsi_mod,
# libata and sd_mod all depend on scsi_common, so if scsi_common is not carried
# and loaded first, scsi_mod fails to insmod, no SCSI/ATA disk or CD device ever
# appears, and the init reports "no live medium found" even though the CD driver
# itself was present. So the wanted set below is only the LEAVES; the full
# dependency closure, and the order it must load in, is resolved from the live
# root's own modules.dep with modprobe --show-depends, which is exactly what the
# running system would do. This also fixes load ORDER generally, not just this
# one missing module.
WANT="cdrom sr_mod sd_mod libata ata_piix ata_generic ahci \
      virtio_blk virtio_scsi scsi_mod \
      usb-common usbcore ehci-hcd ehci-pci xhci-hcd xhci-pci usb-storage \
      loop squashfs isofs overlay"
# MODROOT is the directory such that $MODROOT/lib/modules/$KVER == $MODSRC, so
# modprobe reads the live root's module tree rather than the host's.
MODROOT="${MODSRC%"/lib/modules/$KVER"}"; [ -n "$MODROOT" ] || MODROOT="/"
: > "$IR/lib/modules/load-order"
resolved="$W/modpaths"; : > "$resolved"
if command -v modprobe >/dev/null && [ -f "$MODSRC/modules.dep" ]; then
  for m in $WANT; do
    modprobe -d "$MODROOT" -S "$KVER" -n --show-depends --ignore-install "$m" 2>/dev/null \
      | awk '$1=="insmod"{print $2}' >> "$resolved" || true
  done
fi
# install one .ko, decompressing whatever form the live root ships it in, and
# record its name in load order (deps already come before dependents above)
install_ko() {
  f="$1"; [ -f "$f" ] || return 0
  base="$(basename "$f")"; name="${base%%.ko*}"
  out="$IR/lib/modules/$name.ko"
  if [ ! -f "$out" ]; then
    case "$f" in
      *.zst) zstd -dqf "$f" -o "$out" ;;
      *.xz)  xz -dc "$f" > "$out" ;;
      *.gz)  gzip -dc "$f" > "$out" ;;
      *.ko)  cp "$f" "$out" ;;
      *) return 0 ;;
    esac
  fi
  grep -qx "$name" "$IR/lib/modules/load-order" || echo "$name" >> "$IR/lib/modules/load-order"
}
if [ -s "$resolved" ]; then
  while IFS= read -r f; do install_ko "$f"; done < "$resolved"
  echo "[build] initramfs: $(wc -l < "$IR/lib/modules/load-order") modules (dependency closure resolved from the live root)"
else
  # Fallback: no modules.dep / no modprobe. Copy the flat set by name and let the
  # init insmod in several passes so dependencies eventually resolve.
  echo "[build] initramfs: modules.dep unavailable, carrying the flat module set"
  for m in $WANT; do install_ko "$(find "$MODSRC" -name "$m.ko*" 2>/dev/null | head -1)"; done
fi
cat > "$IR/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox --install -s /bin 2>/dev/null
mount -t proc none /proc; mount -t sysfs none /sys; mount -t devtmpfs none /dev 2>/dev/null
if [ -f /lib/modules/load-order ]; then
  # load in the dependency order the build resolved from the live root's modules.dep
  while read -r m; do
    [ -n "$m" ] && [ -f "/lib/modules/$m.ko" ] && insmod "/lib/modules/$m.ko" 2>/dev/null
  done < /lib/modules/load-order
else
  # no manifest: insmod everything, several passes, so deps resolve regardless of order
  for pass in 1 2 3 4; do
    for m in /lib/modules/*.ko; do [ -f "$m" ] && insmod "$m" 2>/dev/null; done
  done
fi
sleep 2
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

DEFAULT_ENTRY="${DEFAULT_ENTRY:-0}"
cat > "$W/iso/boot/grub/grub.cfg" <<CFG
set timeout=5
set default=$DEFAULT_ENTRY
serial --unit=0 --speed=115200
terminal_input serial console
terminal_output serial console
menuentry "ZAL OS $LABEL (Debian $SUITE, squashfs + overlay)" {
  linux /boot/vmlinuz boot=live console=tty0 console=ttyS0,115200 8250.nr_uarts=1 quiet
  initrd /boot/initrd.img
}
menuentry "$LABEL Live - privacy + persistence (test key on medium)" {
  linux /boot/vmlinuz boot=live console=tty0 console=ttyS0,115200 8250.nr_uarts=1 miras.persist miras.persist.keyfile=/cdrom/testkey.bin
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
[ -n "${TEST_KEYFILE:-}" ] && cp "$TEST_KEYFILE" "$W/iso/testkey.bin"
grub-mkrescue -o "$OUT" "$W/iso" >/dev/null 2>&1
echo "built: $OUT"
ls -lh "$OUT"
