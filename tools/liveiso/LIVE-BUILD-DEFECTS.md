# Building a Debian 13 (trixie) live ISO with live-build: fifteen defects and their fixes

Every line below was produced by running the build, not by reading documentation.
Host: Ubuntu container, `live-build 3.0~a57` (Ubuntu's fork), target `--mode debian --distribution trixie`.
End state reached: a 1.1 GB ISO that boots to a login prompt in QEMU and runs the ZAL payload.

## How to read this

Defects 1–5 are in the **build configuration**: they bite on any host and belong in your `build.sh`.
Defects 6–14 are in **live-build itself** at this version; the fixes are workarounds you carry.
Defect 15 is in the **payload**.

---

## 1. Security archive path is wrong

    $ curl -sI http://security.debian.org/dists/trixie/updates/InRelease | head -1
    HTTP/1.1 404 Not Found
    $ curl -sI http://security.debian.org/debian-security/dists/trixie-security/InRelease | head -1
    HTTP/1.1 200 OK

The `trixie/updates` layout ended with bullseye. Fix: `lb config --security false` plus an explicit list:

    config/archives/security.list.chroot:
      deb http://security.debian.org/debian-security trixie-security main

## 2. `Contents-${ARCH}.gz` 404 — and it was never needed

`/usr/lib/live/build/lb_chroot_linux-image:63` fetches
`dists/${DIST}/Contents-${ARCH}.gz` (404 since the per-component split);
the live path is `dists/trixie/main/Contents-amd64.gz` (200).

The fetch is gated on `LB_FIRMWARE_CHROOT=true` and is used **only** to
auto-discover firmware packages. So the fix is not to disable the kernel:

    lb config --firmware-chroot false      # then list firmware packages explicitly

Disabling `--linux-packages none` to dodge this is a trap — see defect 8.

## 3. live-build injects the sysvinit flavour of live-config

`/usr/lib/live/build/lb_chroot_live-packages:48`:

    _PACKAGES="${_PACKAGES} live-config live-config-${LB_INITSYSTEM}"

`LB_INITSYSTEM` defaults to `sysvinit` (`lb_config:327`), so `live-config-sysvinit`
pulls `sysvinit-core`, which conflicts with `systemd-sysv`. Editing the package
list does not help; the injection happens after it. Fix:

    lb config --initsystem systemd

## 4. `--debian-installer none` is not a valid value

`lb_binary_debian-installer:44-53` accepts `true|cdrom|netinst|netboot|businesscard|live`
and `false`. Anything else aborts with *"debian-installer flavour none not supported."*
Fix: `--debian-installer false`.

## 5. `win32-loader` no longer exists in trixie

    E: Unable to locate package win32-loader

Fix: `LB_WIN32_LOADER="false"` in `config/binary`.

---

## 6. live-build overwrites the **host's** `/bin/true`

`/usr/lib/live/build/lb_chroot_dpkg:51-53` does, in this order:

    ln -fs /bin/true chroot/usr/sbin/start-stop-daemon
    cat > chroot/sbin/start-stop-daemon << EOF

On a merged-usr chroot `chroot/sbin` is a symlink to `usr/sbin`, so the second
path *is* the symlink just created, whose target `/bin/true` is absolute and
therefore resolves **on the host**. Running as root, the redirect succeeds:

    $ ls -l /bin/true
    -rwxr-xr-x 1 root root 18 Nov 28 22:21 /bin/true
    $ head -c 20 /bin/true
    #!/bin/sh\n\nexit 0

The host's coreutils `true` (26936 bytes, ELF) was replaced by an 18-byte shell
script. The chroot is then left with no `start-stop-daemon` at all, and trixie's
`dpkg` aborts every upgrade:

    dpkg: error: 1 expected program not found in PATH or not executable

This is not a missing package: `dpkg_1.22.22_amd64.deb` ships
`./usr/sbin/start-stop-daemon`, and no package named `start-stop-daemon` exists
in trixie (`zcat Packages.gz | grep -c start-stop-daemon` → 0).

Repair the host with `apt-get install --reinstall coreutils`, then patch:

    printf '#!/bin/sh\nexit 0\n' > chroot/usr/sbin/start-stop-daemon
    chmod 755 chroot/usr/sbin/start-stop-daemon

## 7. The isolinux template still points at 2012 paths

    $ ls -l /usr/share/live/build/bootloaders/isolinux/isolinux.bin
    isolinux.bin -> /usr/lib/syslinux/isolinux.bin      (Aug 9 2012)

| template symlink | points to | actual location in Debian 13 |
|---|---|---|
| `isolinux.bin` | `/usr/lib/syslinux/isolinux.bin` | `/usr/lib/ISOLINUX/isolinux.bin` |
| `vesamenu.c32` | `/usr/lib/syslinux/vesamenu.c32` | `/usr/lib/syslinux/modules/bios/vesamenu.c32` |

`lb_binary_syslinux` prefers `config/bootloaders/` when present, so ship a
corrected copy there. Also add `isolinux syslinux-common syslinux-utils` to the
chroot package list — live-build does not install `isolinux` itself.

## 8. Dodging defect 2 with `--linux-packages none` breaks the kernel copy

`lb_binary_linux-image:27` skips entirely when `LB_LINUX_PACKAGES = none`, so the
binary stage dies with `mv: cannot stat 'binary/live/vmlinuz-*'`. Use fix 2 instead.

## 9. live-build calls `rsvg`, removed from librsvg years ago

    env: 'rsvg': No such file or directory

The chroot has `rsvg-convert`. Ship a shim hook —
`config/hooks/normal/0010-rsvg-shim.hook.chroot` — translating the legacy
`--format/--height/--width in out` call to `rsvg-convert … -o out in`.

## 10. The gfxboot "hack" block is unguarded

`lb_binary_syslinux:363-375` runs `cpio -i < ${_TARGET}/bootlogo` unconditionally,
but `bootlogo` exists only in Ubuntu's gfxboot theme:

    lb_binary_syslinux: 365: cannot open binary/isolinux/bootlogo: No such file

With Ubuntu's live-build there is no syslinux path for `--mode debian`. Use GRUB.

## 11. `isohybrid` is not installed, and then does not apply

With `--binary-images iso-hybrid`, live-build runs `isohybrid` unconditionally.
Installing `syslinux-utils` gets past *"isohybrid: not found"* only to reach:

    isohybrid: boot loader does not have an isolinux.bin hybrid signature

`isohybrid` only understands isolinux. With GRUB, use `--binary-images iso`.

## 12. live-build's GRUB El Torito image does not boot

`LB_BOOTLOADER="grub2"` produces `/boot/grub/grub_eltorito`, a BIOS-only entry.
QEMU stops at `Booting from DVD/CD...` and never reaches GRUB (verified by two
`screendump` captures 90 s apart).

## 13. No UEFI entry at all

    $ xorriso -indev binary.iso -report_el_torito plain
    El Torito boot img : 1 BIOS y none … /boot/grub/grub_eltorito

One entry, BIOS. This live-build has `lb_binary_grub` and `lb_binary_grub2`, and
no grub-efi stage for `--mode debian`.

## 14. The fix for 12 and 13: assemble the ISO with `grub-mkrescue`

Let live-build build the chroot and the squashfs; build the ISO yourself:

    grub-mkrescue -o zal-live.iso isotree -- -volid ZAL_LIVE

    $ xorriso -indev zal-live.iso -report_el_torito plain
    El Torito boot img : 1 BIOS y … /boot/grub/i386-pc/eltorito.img
    El Torito boot img : 2 UEFI y … /efi.img

Two entries. With `serial --unit=0 --speed=115200` in `grub.cfg` and
`console=tty0 console=ttyS0,115200` on the kernel line, the boot becomes an
assertion a script can check:

    Reached target graphical.target - Graphical Interface.
    Debian GNU/Linux 13 localhost.localdomain ttyS0
    localhost login:

Logging in as the configured user (`username=zal`, default password `live`):

    uid=1000(zal) gid=1000(zal) groups=…,27(sudo),…
    Python 3.13.5

and the payload runs inside the booted system:

    $ python3 /opt/zal/mission.py --db ~/m/j.db submit "live boot proof"
    2040336999e54407bac1de04029d1ea0
    $ python3 /opt/zal/mission.py --db ~/m/j.db run 2040336999e54407bac1de04029d1ea0
    completed_demo
    $ sqlite3 ~/m/j.db "select count(*) from notes;"
    6

## 15. The payload's own test suite cannot run on the image it ships in

    (live)zal@localhost:/opt/zal$ python3 -m pytest tests -q
    /usr/bin/python3: No module named pytest

Fix: add `python3-pytest` to the chroot package list, so the image can verify
itself after boot.

---

## What is still not proven

* Boot was verified under QEMU with SeaBIOS only. The UEFI entry exists in the
  catalogue; booting it under OVMF was not run here.
* `hostname=iranvij` on the kernel line did not take effect — the system comes up
  as `localhost.localdomain`. `username=zal` did take effect. Not yet diagnosed.
* No test on physical hardware, and no persistence testing.
