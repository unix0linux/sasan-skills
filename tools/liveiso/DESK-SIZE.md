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

## What that becomes as an ISO

**Not measured yet.** squashfs with zstd typically gets 2.5–3.5× on a tree of
this kind, which would put the finished ISO somewhere around 700 MiB to 1 GiB
against the text image's 11.6 MiB. That range is arithmetic on a typical
ratio, not a measurement, and it stays labelled as such until an ISO has been
built and weighed. The build prints the real figure, and this file will carry
it once it has.

## Why there are two images and not one

`zal-min.iso` stays. The text image boots in QEMU in seconds and its
verification runs anywhere, which is what makes it usable in CI; a 700 MiB
build on every push is a check nobody runs. The graphical image is for people,
the text image is for the machine that has to keep proving the project works.
