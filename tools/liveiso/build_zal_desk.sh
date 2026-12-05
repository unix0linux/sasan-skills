#!/bin/sh
# ZAL Desk: the graphical image. A thin wrapper, on purpose.
#
#   sudo ./build_zal_desk.sh out.iso [rootfs-dir] [label]
#
# This does NOT build a second image. It calls build_debian_live.sh with
# PROFILE=desk, so the graphical image is the verified one plus a desktop,
# built by the same code from the same root. A separate builder would be a
# second implementation that drifts from the first, and the drift would be
# invisible: the text image would keep passing its 5/5 while the graphical
# one quietly became a different operating system.
#
# What this wrapper adds is the part that makes a graphical boot CHECKABLE:
# it installs the ZAL Desk launcher, which prints a marker to the serial
# console when, and only when, Qt has rendered a frame AND the model it drew
# held the seeded mission. tools/zalos/deskmarker.py owns that decision and is
# unit-tested without any ISO; this script only arranges for it to be called
# at the right moment and for its answer to reach ttyS0.
#
# `tools/liveiso/verify.py --mode desk` then boots the result and reads that
# console. The negative half of the contract is the point: a refusal string
# must not appear, and the text image's own marker must still be there in the
# same boot, so adding a desktop cannot cost the verification that already
# works.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-zal-desk.iso}"; ROOTFS="${2:-}"; LABEL="${3:-ZALDESK}"
[ "$(id -u)" = 0 ] || { echo "run as root"; exit 2; }

PROFILE=desk "$HERE/build_debian_live.sh" "$OUT" "$ROOTFS" "$LABEL"
