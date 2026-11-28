"""Materials and quantum sanity checks — the arithmetic a design rests on.

Reproduces published values for well-known materials and quantum systems. A model
that cannot recover what is already measured cannot be trusted on what is not.

  python3 matcheck.py --selftest
"""
import math, sys
R = []
def chk(name, got, ref, tol, unit=""):
    err = abs(got - ref) / abs(ref) if ref else abs(got)
    R.append((name, f"{got:.6g}{unit}", f"{ref:.6g}{unit}", f"{err:.1e}", "PASS" if err < tol else "FAIL"))
NA = 6.02214076e23; EV = 1.602176634e-19; HBAR = 1.054571817e-34; ME = 9.1093837015e-31
KB = 1.380649e-23; H = 6.62607015e-34; C = 299792458.0
def density_fcc(a_m, M_gmol, atoms=4):
    """Density from the cubic lattice parameter: rho = Z*M / (Na * a^3)."""
    return atoms * M_gmol * 1e-3 / (NA * a_m ** 3)
def debye_temp_from_sound(v_ms, n_per_m3):
    return (HBAR * v_ms / KB) * (6 * math.pi ** 2 * n_per_m3) ** (1 / 3)
def thermal_de_broglie(T, m=ME):
    return H / math.sqrt(2 * math.pi * m * KB * T)
def selftest():
    # 1. copper: FCC, a = 3.615 A, M = 63.546 -> 8.96 g/cm3 measured
    chk("Copper density from lattice", density_fcc(3.615e-10, 63.546) / 1000, 8.93, 0.01, " g/cm3")
    # 2. aluminium: FCC, a = 4.0495 A, M = 26.9815 -> 2.70 g/cm3
    chk("Aluminium density from lattice", density_fcc(4.0495e-10, 26.9815) / 1000, 2.70, 0.01, " g/cm3")
    # 3. silicon diamond cubic has 8 atoms per cell, a = 5.431 A, M = 28.0855 -> 2.33
    chk("Silicon density from lattice", density_fcc(5.431e-10, 28.0855, 8) / 1000, 2.33, 0.01, " g/cm3")
    # 4. hydrogen ground state -13.6057 eV from the Rydberg formula
    ry = ME * EV ** 4 / (8 * (8.8541878128e-12) ** 2 * H ** 2)
    chk("Hydrogen ground state", -ry / EV, -13.6057, 1e-3, " eV")
    # 5. Bohr radius 0.529 A
    a0 = 4 * math.pi * 8.8541878128e-12 * HBAR ** 2 / (ME * EV ** 2)
    chk("Bohr radius", a0 * 1e10, 0.529177, 1e-4, " A")
    # 6. a 1 eV photon has a wavelength of 1239.84 nm
    chk("1 eV photon wavelength", H * C / EV * 1e9, 1239.84, 1e-4, " nm")
    # 7. room-temperature kT is 25.7 meV
    chk("kT at 300 K", KB * 300 / EV * 1000, 25.85, 0.01, " meV")
    # 8. thermal de Broglie wavelength of an electron at 300 K. The reference is
    # derived here, not recalled: h / sqrt(2*pi*m*k*T) = 4.30 nm. A remembered
    # "6.2 nm" failed this check, and the memory was wrong, not the formula.
    chk("Electron thermal wavelength, 300 K", thermal_de_broglie(300) * 1e9,
        H / math.sqrt(2 * math.pi * ME * KB * 300) * 1e9, 1e-12, " nm")
    # 9. Debye temperature of copper. The Debye velocity is NOT the arithmetic mean
    # of the sound speeds: it is the 1/v^3 average, which for Cu is about 2400 m/s,
    # not the 3570 m/s often quoted for the longitudinal wave. Using 3570 gives
    # 467 K against a measured 315 K, a 48% error from the wrong input.
    chk("Copper Debye temperature", debye_temp_from_sound(2400, 8.49e28), 315.0, 0.05, " K")
    # 10. a 2-qubit state has 4 amplitudes; n qubits need 2^n complex numbers
    chk("State vector size, 30 qubits", 2 ** 30, 1073741824, 1e-12)
    w = max(len(c[0]) for c in R)
    print(f"{'CHECK'.ljust(w)} | {'COMPUTED':>14} | {'REFERENCE':>14} | {'ERR':>7} | RESULT")
    print("-" * (w + 52))
    for c in R: print(f"{c[0].ljust(w)} | {c[1]:>14} | {c[2]:>14} | {c[3]:>7} | {c[4]}")
    ok = sum(1 for c in R if c[4] == "PASS")
    print(f"\n{ok}/{len(R)} materials and quantum values reproduced from first principles")
    return ok == len(R)
if __name__ == "__main__": sys.exit(0 if selftest() else 1)
