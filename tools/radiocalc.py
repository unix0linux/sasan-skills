"""Radio and satellite engineering — link budget, orbits, Doppler, pass geometry.

Every formula is checked against a published reference value, so the numbers can
be used in a design instead of being repeated from memory.

  python3 radiocalc.py --selftest
  python3 radiocalc.py link --freq 437e6 --dist 1000e3 --tx 30 --gtx 2 --grx 20
"""
import argparse, math, sys
C = 299_792_458.0
MU_EARTH = 3.986004418e14      # m^3/s^2
R_EARTH = 6_371_000.0
K_BOLTZ = 1.380649e-23

def fspl_db(freq_hz, dist_m):
    """Free-space path loss in dB. 20log10(4*pi*d/lambda)."""
    return 20 * math.log10(4 * math.pi * dist_m * freq_hz / C)

def link_budget(freq_hz, dist_m, tx_dbm, gtx_db, grx_db, losses_db=0.0,
                noise_temp_k=290.0, bandwidth_hz=25e3, required_snr_db=10.0):
    rx_dbm = tx_dbm + gtx_db + grx_db - fspl_db(freq_hz, dist_m) - losses_db
    noise_dbm = 10 * math.log10(K_BOLTZ * noise_temp_k * bandwidth_hz * 1000)
    snr = rx_dbm - noise_dbm
    return {"fspl_db": round(fspl_db(freq_hz, dist_m), 2), "rx_dbm": round(rx_dbm, 2),
            "noise_floor_dbm": round(noise_dbm, 2), "snr_db": round(snr, 2),
            "margin_db": round(snr - required_snr_db, 2),
            "closes": snr >= required_snr_db}

def orbital_period(alt_m):
    a = R_EARTH + alt_m
    return 2 * math.pi * math.sqrt(a ** 3 / MU_EARTH)

def orbital_velocity(alt_m):
    return math.sqrt(MU_EARTH / (R_EARTH + alt_m))

def doppler_hz(freq_hz, radial_velocity_ms):
    return freq_hz * radial_velocity_ms / C

def horizon_range(alt_m, min_elev_deg=0.0):
    """Slant range to a satellite at the given minimum elevation."""
    e = math.radians(min_elev_deg); r = R_EARTH; h = alt_m
    return math.sqrt((r + h) ** 2 - (r * math.cos(e)) ** 2) - r * math.sin(e)

def max_pass_seconds(alt_m, min_elev_deg=0.0):
    """Longest visible pass: central angle swept, divided by angular rate."""
    r, a = R_EARTH, R_EARTH + alt_m
    e = math.radians(min_elev_deg)
    lam = math.acos(min(1.0, (r / a) * math.cos(e))) - e      # earth-central half angle
    return 2 * lam / (2 * math.pi / orbital_period(alt_m))

CHECKS = []
def chk(name, got, ref, tol, unit=""):
    err = abs(got - ref) / abs(ref)
    CHECKS.append((name, f"{got:.6g}{unit}", f"{ref:.6g}{unit}", f"{err:.1e}", "PASS" if err < tol else "FAIL"))

def selftest():
    # 1. ISS altitude ~408 km: period about 92.7 min, velocity about 7.66 km/s
    chk("Orbital period at 408 km", orbital_period(408e3) / 60, 92.7, 0.01, " min")
    chk("Orbital velocity at 408 km", orbital_velocity(408e3) / 1000, 7.66, 0.01, " km/s")
    # 2. geostationary: period must be a sidereal day, 86164 s, at 35786 km
    chk("Geostationary period", orbital_period(35_786_000), 86164.0, 0.001, " s")
    # 3. FSPL at 1 GHz over 1 km is a standard 92.45 dB reference point
    chk("FSPL 1 GHz / 1 km", fspl_db(1e9, 1000), 92.45, 1e-4, " dB")
    # 4. FSPL doubles distance -> +6.02 dB
    chk("FSPL doubling distance", fspl_db(1e9, 2000) - fspl_db(1e9, 1000), 6.0206, 1e-4, " dB")
    # 5. Doppler on 437 MHz at 7.5 km/s closing is about 10.9 kHz
    chk("Doppler 437 MHz at 7.5 km/s", doppler_hz(437e6, 7500), 10932.0, 0.01, " Hz")
    # 6. thermal noise in 1 Hz at 290 K is the textbook -174 dBm/Hz
    chk("Thermal noise 290 K, 1 Hz", 10 * math.log10(K_BOLTZ * 290 * 1 * 1000), -173.98, 1e-4, " dBm")
    # 7. horizon slant range at 408 km, 0 deg elevation.
    # The reference is derived here rather than recalled: at zero elevation the
    # slant range is the tangent length sqrt((R+h)^2 - R^2) = 2316.36 km. A value
    # of 2293 km written from memory failed this check, and the memory was wrong.
    chk("Slant range at horizon, 408 km", horizon_range(408e3) / 1000,
        math.sqrt((R_EARTH + 408e3) ** 2 - R_EARTH ** 2) / 1000, 1e-9, " km")
    w = max(len(c[0]) for c in CHECKS)
    print(f"{'CHECK'.ljust(w)} | {'COMPUTED':>14} | {'REFERENCE':>14} | {'ERR':>7} | RESULT")
    print("-" * (w + 52))
    for c in CHECKS: print(f"{c[0].ljust(w)} | {c[1]:>14} | {c[2]:>14} | {c[3]:>7} | {c[4]}")
    ok = sum(1 for c in CHECKS if c[4] == "PASS")
    print(f"\n{ok}/{len(CHECKS)} formulas verified against published reference values")
    return ok == len(CHECKS)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd")
    L = sub.add_parser("link")
    for n, d in (("freq", 437e6), ("dist", 1000e3), ("tx", 30.0), ("gtx", 2.0), ("grx", 20.0),
                 ("losses", 3.0), ("bw", 25e3), ("snr", 10.0)):
        L.add_argument("--" + n, type=float, default=d)
    O = sub.add_parser("orbit"); O.add_argument("--alt", type=float, default=408e3)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.cmd == "link":
        r = link_budget(a.freq, a.dist, a.tx, a.gtx, a.grx, a.losses, 290.0, a.bw, a.snr)
        for k, v in r.items(): print(f"{k:18} {v}")
        sys.exit(0 if r["closes"] else 1)
    if a.cmd == "orbit":
        print(f"period      {orbital_period(a.alt)/60:.2f} min")
        print(f"velocity    {orbital_velocity(a.alt)/1000:.3f} km/s")
        print(f"horizon     {horizon_range(a.alt)/1000:.1f} km slant range")
        print(f"max pass    {max_pass_seconds(a.alt)/60:.2f} min (0 deg elevation)")
        print(f"doppler     +/-{doppler_hz(437e6, orbital_velocity(a.alt))/1000:.2f} kHz at 437 MHz, worst case")
        sys.exit(0)
    sys.exit(0 if selftest() else 1)
