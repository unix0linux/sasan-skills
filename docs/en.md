# MIRAS — the collection that measures itself

*ZĀL is the creator. MIRAS (میراث) is the inheritance: what remains and is built upon.*

## The idea

Nothing in this collection is believed because it is written down. Every claim must survive a check someone else can run. A skill that prescribes something its own tools cannot do is a defect, and three changes were recorded as inconclusive and deliberately not adopted.

## The live system, in three tiers

1. Tier 1 — structure: a hybrid BIOS+UEFI ISO. Verified: GRUB starts under QEMU.
2. Tier 2 — real Linux: kernel plus a busybox initramfs reaching userspace. Verified: kernel 6.8, busybox init, clean power down.
3. Tier 3 — Knoppix style: a full Debian root in squashfs, mounted read-only with a RAM overlay. Verified: Debian bookworm reached multi-user.target.

## Build and verify

The verifier builds the image, checks the El Torito catalogue carries both BIOS and UEFI boot images, boots it in QEMU over serial, and requires the markers to appear. An ISO nobody booted is a file, not a live CD.

```sh
python3 tools/liveiso/verify.py                 # tier 1
python3 tools/liveiso/verify.py --mode live     # tier 2
sudo tools/liveiso/build_debian_live.sh out.iso # tier 3
```

## Boundaries

No pathogen or immunogen engineering. No malware. No automated sign-ups or CAPTCHA solving. No darknet markets or stolen data. No claims of consciousness. Human approval for money, contracts, hiring and anything sent to real people. These are part of the architecture, not a wrapper around it.
