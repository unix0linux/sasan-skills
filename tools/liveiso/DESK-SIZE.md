# What a graphical ZAL costs, measured

Every number below came from `apt-get install -s --no-install-recommends` in a
real Debian **trixie** `minbase` chroot built with `debootstrap`, with the
installed closure summed from `Installed-Size:` across every package apt said
it would install. Nothing here is an estimate, and the one estimate this
project published before was wrong.

## The correction first

An earlier council message put `kde-plasma-desktop` at **364 packages, 680
MiB**. That was read from an **Ubuntu** package index. On Debian trixie, which
is what this image is built from, the same request resolves to:

```
kde-plasma-desktop sddm      807 pkgs    1376 MiB
```

Twice the size, more than twice the packages. The old figure is withdrawn.

## The pieces

Measured one at a time, each against the same minbase chroot. The counts
overlap heavily — most of `okular`'s 481 packages are the KDE libraries
`dolphin` also needs — so these do **not** add up, and the combined figure at
the bottom is the only one to plan with.

| what | packages | installed |
|---|---:|---:|
| `kde-plasma-desktop sddm` | 807 | 1376 MiB |
| `firefox-esr` | 109 | 435 MiB |
| `libreoffice-writer` | 165 | 423 MiB |
| `libreoffice` (full suite) | 209 | 545 MiB |
| `okular` (PDF) | 481 | 759 MiB |
| `gwenview` (images) | 479 | 707 MiB |
| `dolphin` (files) | 451 | 690 MiB |
| `kate` (editor) | 405 | 692 MiB |
| `konsole` (terminal) | 359 | 616 MiB |
| `recoll` (desktop search) | 174 | 638 MiB |
| `vlc` (media) | 253 | 478 MiB |
| `ark` (archives) | 246 | 459 MiB |
| `network-manager pipewire pipewire-pulse wireplumber` | 110 | 101 MiB |
| `fonts-dejavu fonts-liberation2 fonts-noto-core` | 8 | 57 MiB |
| `plocate` (file search) | 3 | 1 MiB |

## What the image actually installs

```
950 packages, 2189 MiB installed, on top of a 220 MiB minbase
```

`plocate` is in and `recoll` is out: 1 MiB against 638 MiB for the same
question most of the time, and `recoll` can be added by anyone who wants
content search. `libreoffice-writer` is in and the full suite is out, for the
same reason — 423 against 545 MiB, and Calc and Impress are one `apt install`
away.

## What that becomes as an ISO — now measured, and the guess was wrong again

An ISO has been built. **1536 MiB.**

```
$ sudo ./tools/liveiso/build_zal_desk.sh /tmp/zal-desk.iso /tmp/dchroot ZALDESK
built: /tmp/zal-desk.iso        1.5G
$ xorriso -indev /tmp/zal-desk.iso -report_el_torito plain
El Torito boot img :   1  BIOS  y  none  0x0000  0x00      4        2977
```

This file previously said "somewhere around 700 MiB to 1 GiB", arithmetic on a
typical zstd ratio. The real figure is **1536 MiB**, roughly double the middle
of that range: the squashfs ratio on a desktop tree is about 2.2x, not the
2.5-3.5x the guess assumed. That is the second size estimate in this project to
be wrong by about a factor of two, both in the optimistic direction. The lesson
is not that the arithmetic was bad; it is that a ratio taken from general
experience is not a measurement of this tree, and should not have been written
down as if it narrowed anything.

For scale: the text image is **11.6 MiB**. The graphical one is **132 times
larger**.

## What has and has not been verified about booting it

Measured, in QEMU with the serial console captured:

* SeaBIOS loads the ISO and **GRUB 2.12 starts** from it.
* The menu renders with the ZALDESK entries present, the ZAL OS entry default.

**Not verified, and not claimed:**

* That it boots through to a running Plasma session. A 300-second QEMU run
  reached the GRUB menu and no kernel output followed within that window.
* Two reasons are candidates and neither has been eliminated. The build hands
  the live root the HOST's kernel (`6.8.0-151-generic`, Ubuntu) while the root
  itself is Debian trixie; `build_debian_live.sh` warns in its own comments
  that a foreign kernel is the classic cause of a userspace that boots into
  nothing. And a 1.5 GiB squashfs decompressing under QEMU with no KVM is slow
  enough that the window may simply have been too short.
* `verify.py --mode desk` has therefore never run to completion. There is no
  QML application yet, so the render marker it waits for does not exist to be
  printed.

The label in the GRUB menu also reads "Debian bookworm" while the root is
trixie: `build_debian_live.sh` defaults `SUITE=bookworm` and the menu text is
built from it, not from the root that was passed in. Cosmetic, and wrong.

## Why there are two images and not one

`zal-min.iso` stays. The text image boots in QEMU in seconds and its
verification runs anywhere, which is what makes it usable in CI; a 700 MiB
build on every push is a check nobody runs. The graphical image is for people,
the text image is for the machine that has to keep proving the project works.
