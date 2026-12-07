"""Prove a live ISO is bootable instead of asserting it.

Builds a minimal hybrid ISO, checks its El Torito catalogue really carries both a
BIOS and a UEFI boot image, then boots it in QEMU over serial and requires the
marker to appear. An ISO that was never booted is a file, not a live CD.

  python3 verify.py [--iso path]      verify an existing ISO instead of building one
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
# The repository root. --mode desk used REPO without ever defining it, so it
# would have raised NameError after a full boot -- found by an agent audit on
# 2026-12-07 reading the code, since no machine here can reach that branch.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MARKER = "MIRAS-LIVE-ISO-BOOT-OK"
USERSPACE = "MIRAS-LIVE-USERSPACE-OK"
SQUASHROOT = "MIRAS-LIVE-SQUASHFS-ROOT-OK"
ZALOS = "organs active on this machine"
NEEDED = ("grub-mkrescue", "xorriso", "qemu-system-x86_64")

def missing():
    return [t for t in NEEDED if shutil.which(t) is None]

def eltorito(iso):
    out = subprocess.run(["xorriso", "-indev", iso, "-report_el_torito", "plain"],
                         timeout=300,
                         capture_output=True, text=True).stdout
    plat = set(re.findall(r"El Torito boot img :\s+\d+\s+(\w+)", out))
    return plat, out

def boot(iso, seconds=240, mem="256"):
    cmd = ["qemu-system-x86_64", "-m", mem, "-cdrom", iso, "-boot", "d",
           "-nographic", "-serial", "mon:stdio", "-display", "none"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=seconds, errors="replace")
        return r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        return (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--iso")
    ap.add_argument("--mode", choices=["min", "live", "debian", "zalos", "livebuild", "desk"], default="min",
                    help="min: GRUB only. live: kernel + busybox userspace. debian: squashfs root, overlay and a login prompt")
    a = ap.parse_args()
    miss = missing()
    if miss:
        print("SKIP: missing tools:", ", ".join(miss)); return 77   # not a failure, an unmet precondition
    tmp = None
    iso = a.iso
    if not iso:
        tmp = tempfile.mkdtemp(); iso = os.path.join(tmp, "miras-live.iso")
        here = os.path.dirname(os.path.abspath(__file__))
        script = {"live": "build_live.sh", "debian": "build_debian_live.sh",
                  "zalos": "build_debian_live.sh",
                  "desk": "build_zal_desk.sh"}.get(a.mode, "build_min.sh")
        if a.mode in ("debian", "zalos", "desk") and os.geteuid() != 0:
            print("SKIP: tier 3 needs root (debootstrap, mknod)"); return 77
        subprocess.run([os.path.join(here, script), iso], check=True, timeout=3600)
    checks = []
    checks.append(("ISO exists and is non-trivial", os.path.getsize(iso) > 1_000_000))
    plat, raw = eltorito(iso)
    checks.append(("El Torito has a BIOS boot image", "BIOS" in plat))
    checks.append(("El Torito has a UEFI boot image", "UEFI" in plat))
    # a full Debian live system needs RAM and time a busybox image does not
    big = a.mode == "livebuild"
    log = boot(iso, seconds=420 if big else 240, mem="2560" if big else "256")
    checks.append(("GRUB started under QEMU", "GNU GRUB" in log))
    if a.mode == "livebuild":
        checks.append(("initramfs ran the live-boot scripts", "/scripts/live" in log))
        checks.append(("the squashfs on the medium became the root", "filesystem.squashfs" in log))
        checks.append(("systemd reached its default target", "Reached target" in log))
        checks.append(("Debian 13 userspace identified itself", "Debian GNU/Linux 13" in log))
        checks.append(("a login prompt was offered on the serial console", "login:" in log))
    elif a.mode == "zalos":
        checks.append(("live medium found by the initramfs", "[live] medium:" in log))
        checks.append((f"live root assembled ({SQUASHROOT})", SQUASHROOT in log))
        checks.append(("ZAL-CORE reported organ status", ZALOS in log))
        checks.append(("every organ active", "11/11 organs active" in log))
        checks.append(("operator interface reached", "What do you want created?" in log))
    elif a.mode == "debian":
        checks.append(("live medium found by the initramfs", "[live] medium:" in log))
        checks.append(("squashfs root mounted with a RAM overlay", "overlay root ready" in log))
        checks.append((f"live root assembled ({SQUASHROOT})", SQUASHROOT in log))
        checks.append(("Debian userspace booted to a login prompt", "login:" in log))
    elif a.mode == "desk":
        # A graphical boot has no oracle of its own. `systemctl is-active` says
        # a service started; it does not say a person can see anything, and a
        # check that asserts a window exists is the presence-instead-of-
        # behaviour trap with a compositor attached — a trap this project fell
        # into four times in two days.
        #
        # So the desktop earns the same oracle the text image has: it prints to
        # the serial console, and it prints only when BOTH a frame was rendered
        # (Qt's frameSwapped, not Component.onCompleted, which fires on a
        # component that was built and never drawn) AND the model it drew held
        # the seeded mission, named in the marker. tools/zalos/deskmarker.py
        # owns that contract and is unit-tested apart from any ISO.
        sys.path.insert(0, os.path.join(REPO, "tools", "zalos"))
        import deskseed

        ok_marker = deskseed.EXPECTED["marker_window"]  
        bad_prefix = "ZAL-DESK-NO-DATA"

        checks.append(("the image still boots and reaches the kernel",
                       "Linux version" in log))
        checks.append((f"the desktop printed its marker: {ok_marker}",
                       ok_marker in log))
        checks.append(("the marker names the SEEDED mission, not just any run",
                       deskseed.MISSION in log))
        # The negative half, and it is the half that matters. A marker that can
        # only be present is not evidence; the refusal strings must be absent,
        # or the boot rendered something other than the seeded data and said so.
        checks.append(("no refusal was printed alongside it",
                       bad_prefix not in log))
        checks.append(("the console-only path is untouched: the text marker "
                       "is still there too", MARKER in log))

    elif a.mode == "live":
        checks.append(("Linux kernel booted", "Linux version" in log or "reboot: Power down" in log))
        checks.append((f"userspace reached and printed {USERSPACE}", USERSPACE in log))
        checks.append(("live system powered down cleanly", "Power down" in log or "reboot:" in log))
    else:
        checks.append((f"default entry ran and printed {MARKER}", MARKER in log))
    w = max(len(c[0]) for c in checks)
    for name, ok in checks:
        print(f"{name.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    good = sum(1 for _, ok in checks if ok)
    print(f"\n{good}/{len(checks)} checks passed  (iso: {os.path.getsize(iso)//1024} KiB)")
    if tmp: shutil.rmtree(tmp, ignore_errors=True)
    return 0 if good == len(checks) else 1

if __name__ == "__main__": sys.exit(main())
