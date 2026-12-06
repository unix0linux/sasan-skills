#!/usr/bin/env python3
"""Run the privacy profile's firewall script, for real, without root or a boot.

`miras-torwall` is the one script that decides whether a privacy image leaks.
It had never been run by anything but a boot, and a boot of the privacy
profile had never been checked for the things below. A 2026-12-07 review read
it and found, by reading:

  * no IPv6 rule anywhere -- no ip6tables, no disable_ipv6 -- while the MAC
    script brings every interface up and the kernel configures IPv6 by
    itself. IPv6 left the machine with no rule at all;
  * `TOR_UID="$(id -u debian-tor || echo 0)"`: with no debian-tor user, root
    was ACCEPTed to the open network. A failure that opened the firewall;
  * the private-range exception inserted at the TOP of the nat chain, while
    torrc maps .onion names into 10.192.0.0/10 -- inside 10.0.0.0/8. Onion
    traffic never reached Tor;
  * LAN traffic ACCEPTed in the clear under a comment saying it "never leaks".

Reading is how those were found, and reading is what let them ship. So this
extracts the script from the build file -- the text that goes into the image,
not a copy -- and runs it with stand-ins for iptables, ip6tables, id, ip,
modprobe and depmod that record every call. Then it asserts on what the script
DID: the order of the calls, the exit code, what was left open.

  python3 -I tools/liveiso/torwallcheck.py --selftest
"""
import os
import re
import stat
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUILD = os.path.join(ROOT, "tools", "liveiso", "build_debian_live.sh")


def script(build=BUILD):
    text = open(build, encoding="utf-8").read()
    m = re.search(r'cat > "\$ROOTFS/usr/local/sbin/miras-torwall" <<\'F\'\n(.*?)\nF\n', text, re.S)
    if not m:
        raise SystemExit("miras-torwall not found in " + build)
    return m.group(1) + "\n"


FAKE = r'''#!/bin/sh
echo "$(basename "$0") $*" >> "$TW_LOG"
case "$(basename "$0")" in
  id)        [ -n "$TW_NO_TOR" ] && exit 1; echo 107 ;;
  ip6tables) [ -n "$TW_V6_FAIL" ] && exit 1 ;;
  iptables)  [ -n "$TW_V4_FAIL" ] && exit 1
             case " $* " in *" -t nat "*) [ -n "$TW_NAT_FAIL" ] && exit 1 ;; esac ;;
esac
exit 0
'''


def run(body, no_tor=False, v6_fail=False, v4_fail=False, v6_proc=False, lan=False, nat_fail=False):
    """Run the script once. Returns (exit code, output, calls, state dir)."""
    d = tempfile.mkdtemp(prefix="torwall-")
    bin_ = os.path.join(d, "bin"); os.makedirs(bin_)
    for name in ("iptables", "ip6tables", "id", "ip", "modprobe", "depmod"):
        p = os.path.join(bin_, name)
        open(p, "w").write(FAKE)
        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    net = os.path.join(d, "net"); os.makedirs(os.path.join(net, "lo")); os.makedirs(os.path.join(net, "eth0"))
    proc = os.path.join(d, "proc")
    if v6_proc:
        for k in ("all", "default"):
            os.makedirs(os.path.join(proc, "sys/net/ipv6/conf", k))
            open(os.path.join(proc, "sys/net/ipv6/conf", k, "disable_ipv6"), "w").write("0\n")
    os.makedirs(proc, exist_ok=True)
    open(os.path.join(proc, "cmdline"), "w").write("boot=live quiet" + (" miras.lan" if lan else "") + "\n")
    sp = os.path.join(d, "torwall"); open(sp, "w").write(body)
    log = os.path.join(d, "calls"); open(log, "w").close()
    env = {"PATH": bin_ + ":/usr/bin:/bin", "TW_LOG": log,
           "MIRAS_PROC": proc, "MIRAS_SYSNET": net}
    if no_tor: env["TW_NO_TOR"] = "1"
    if v6_fail: env["TW_V6_FAIL"] = "1"
    if v4_fail: env["TW_V4_FAIL"] = "1"
    if nat_fail: env["TW_NAT_FAIL"] = "1"
    r = subprocess.run(["sh", sp], capture_output=True, text=True, env=env, timeout=60)
    calls = [c for c in open(log).read().splitlines() if c]
    return r.returncode, r.stdout + r.stderr, calls, d


def first(calls, pred):
    return next((i for i, c in enumerate(calls) if pred(c)), None)


def selftest(build=BUILD) -> int:
    ok = []

    def check(name, cond, detail=""):
        ok.append(bool(cond))
        print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"\n          {detail}" if detail and not cond else ""))

    body = script(build)

    # 1. The ordinary boot: Tor's user exists, both stacks can be firewalled.
    rc, out, calls, d = run(body, v6_proc=True)
    check(f"an ordinary boot applies the wall and says so (exit {rc})",
          rc == 0 and "MIRAS-TORWALL-ACTIVE" in out, out[-200:])
    v4 = [c for c in calls if c.startswith("iptables ")]
    pol = first(v4, lambda c: c == "iptables -P OUTPUT DROP")
    acc = first(v4, lambda c: "-j ACCEPT" in c)
    check("IPv4 output is set to DROP before anything is accepted",
          pol is not None and (acc is None or pol < acc), f"policy at {pol}, first ACCEPT at {acc}")
    check("IPv6 output is dropped too -- nothing goes through Tor that way",
          "ip6tables -P OUTPUT DROP" in calls, "no ip6tables -P OUTPUT DROP was run")
    v6off = all(open(os.path.join(d, "proc/sys/net/ipv6/conf", k, "disable_ipv6")).read().strip() == "1"
                for k in ("all", "default"))
    check("and IPv6 is switched off where the kernel allows it", v6off)
    check("nothing is accepted for uid 0",
          not any("--uid-owner 0 " in c + " " for c in calls))
    check("TCP and DNS are redirected into Tor",
          any("REDIRECT --to-ports 9040" in c for c in v4)
          and any("--dport 53" in c and "--to-ports 5353" in c for c in v4))
    lan = [c for c in v4 if any(n in c for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))]
    check("without an opt-in, the LAN is not reachable in the clear",
          not lan, "; ".join(lan))

    # 2. No debian-tor user. This used to fall back to uid 0 and ACCEPT root.
    rc, out, calls, d = run(body, no_tor=True, v6_proc=True)
    check(f"with no Tor user the wall fails CLOSED, not open (exit {rc})",
          rc != 0 and "FAILED-CLOSED" in out, out[-200:])
    check("and accepts nothing for any uid on the way out",
          not any("--uid-owner" in c and "ACCEPT" in c for c in calls))
    check("and still leaves both stacks on DROP",
          "iptables -P OUTPUT DROP" in calls and "ip6tables -P OUTPUT DROP" in calls)
    check("and takes the interfaces down",
          any(c.startswith("ip link set dev eth0 down") for c in calls))

    # 3. IPv6 can be neither firewalled nor disabled.
    rc, out, calls, d = run(body, v6_fail=True, v6_proc=False)
    check(f"IPv6 that cannot be blocked fails closed (exit {rc})",
          rc != 0 and "FAILED-CLOSED" in out and
          any(c.startswith("ip link set dev eth0 down") for c in calls), out[-200:])

    # 4. ip6tables missing, but the kernel can switch IPv6 off: that is enough.
    rc, out, calls, d = run(body, v6_fail=True, v6_proc=True)
    check(f"switching IPv6 off is enough when ip6tables is missing (exit {rc})",
          rc == 0 and open(os.path.join(d, "proc/sys/net/ipv6/conf/all/disable_ipv6")).read().strip() == "1")

    # 5. IPv4 netfilter unusable.
    rc, out, calls, d = run(body, v4_fail=True, v6_proc=True)
    check(f"an unusable IPv4 netfilter fails closed (exit {rc})",
          rc != 0 and any(c.startswith("ip link set dev eth0 down") for c in calls))

    # 5b. The one case that has actually been MEASURED on a boot: the kernel
    #     could not load iptable_nat ("can't initialize table 'nat'", in
    #     skills/linux-live-iso-builder). The filter table worked and the nat
    #     table did not. The old script exited there and left every interface
    #     up -- so in the only measured run, the image was on the open network.
    rc, out, calls, d = run(body, v6_proc=True, nat_fail=True)
    check(f"with no nat table -- the measured boot -- it fails closed (exit {rc})",
          rc != 0 and "FAILED-CLOSED" in out
          and any(c.startswith("ip link set dev eth0 down") for c in calls), out[-200:])

    # 6. LAN opted in on the kernel command line: onion addresses still go to Tor.
    rc, out, calls, d = run(body, v6_proc=True, lan=True)
    nat = [c for c in calls if c.startswith("iptables -t nat")]
    onion = first(nat, lambda c: "10.192.0.0/10" in c and "REDIRECT" in c)
    priv = first(nat, lambda c: "10.0.0.0/8" in c and "RETURN" in c)
    check("with miras.lan the LAN is reachable", priv is not None)
    check("but .onion addresses (10.192.0.0/10, inside 10/8) still go to Tor, "
          "redirected BEFORE the LAN exception",
          onion is not None and priv is not None and onion < priv,
          f"onion redirect at {onion}, 10/8 RETURN at {priv}")

    # 7. When it runs. Not behaviour of the script but of the boot, so it is
    #    read from the unit files the build writes. The old unit ran after
    #    network.target in multi-user, while miras-mac brought every interface
    #    up at sysinit: a window with no rule at all.
    text = open(build, encoding="utf-8").read()

    def unit(name):
        m = re.search(r'cat > "\$ROOTFS/etc/systemd/system/' + re.escape(name)
                      + r'" <<\'U\'\n(.*?)\nU\n', text, re.S)
        return m.group(1) if m else ""
    wall, mac = unit("miras-torwall.service"), unit("miras-mac.service")
    check("the wall is ordered before the network and before the MAC script",
          re.search(r"(?m)^Before=.*\bnetwork-pre\.target\b", wall) is not None
          and re.search(r"(?m)^Before=.*\bmiras-mac\.service\b", wall) is not None
          and not re.search(r"(?m)^After=.*\bnetwork(-online)?\.target\b", wall))
    check("it is pulled in at sysinit, not multi-user",
          re.search(r"(?m)^WantedBy=sysinit\.target$", wall) is not None
          and "sysinit.target.wants/miras-torwall.service" in text
          and "multi-user.target.wants/miras-torwall.service" not in text)
    check("and the MAC script, which brings interfaces up, requires it",
          re.search(r"(?m)^Requires=.*\bmiras-torwall\.service\b", mac) is not None
          and re.search(r"(?m)^After=.*\bmiras-torwall\.service\b", mac) is not None)
    check("the privacy self-test inside the image reports IPv6, not only IPv4",
          "ip6tables" in text.split("miras-privacy-selftest", 1)[-1].split("\nS\n", 1)[0])

    print(f"\n{sum(ok)}/{len(ok)} firewall properties verified by running the script")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest(sys.argv[sys.argv.index("--build") + 1] if "--build" in sys.argv else BUILD))
    print(__doc__)
    sys.exit(2)
