"""Verify the figures the space skill publishes, instead of trusting memory.

Each check recomputes a documented number from first principles and compares it
against a published reference value. Fixes the benchmark case where Isp and solar
flux figures were written from memory in a skill whose own rule is to validate.

Reference values: NASA planetary fact sheets (nssdc.gsfc.nasa.gov), IAU 2015
Resolution B3 nominal total solar irradiance, NASA Glenn electric-propulsion papers.
"""
import math, sys
AU = 1.495978707e11
S0 = 1361.0          # W/m^2 at 1 AU, IAU 2015 nominal TSI
g0 = 9.80665
R = []
def chk(name, got, ref, tol, unit=""):
    err = abs(got - ref) / abs(ref)
    R.append((name, f"{got:.4g}{unit}", f"{ref:.4g}{unit}", f"{err:.1e}", "PASS" if err < tol else "FAIL"))

# 1-3. inverse-square solar flux vs NASA fact-sheet values at each semi-major axis
for planet, a_km, ref in (("Mars", 227.956e6, 586.2), ("Jupiter", 778.479e6, 50.26), ("Venus", 108.210e6, 2601.3)):
    chk(f"Solar flux at {planet}", S0 / (a_km * 1e3 / AU) ** 2, ref, 0.02, " W/m2")
# 4. rocket equation: mass ratio for LEO-escape class delta-v on a 450 s stage
dv, isp = 3200.0, 450.0
chk("Mass ratio, dv=3.2km/s Isp=450s", math.exp(dv / (isp * g0)), 2.064, 0.01)
# 5. exhaust velocity of a Hall thruster at the NASA Glenn HiVHAc point (2700 s)
chk("Exhaust velocity, Isp=2700s", 2700 * g0 / 1000, 26.48, 0.01, " km/s")
# 6. circular orbital velocity at 400 km altitude vs the known ~7.67 km/s
mu, r = 3.986004418e14, 6.371e6 + 400e3
chk("Orbital velocity at 400 km", math.sqrt(mu / r) / 1000, 7.669, 0.01, " km/s")
# 7. blackbody equilibrium temperature of a grey sphere at 1 AU, albedo 0.3
sigma = 5.670374419e-8
chk("Equilibrium temp, albedo 0.3", (S0 * (1 - 0.3) / (4 * sigma)) ** 0.25, 254.6, 0.01, " K")

w = max(len(r[0]) for r in R)
print(f"{'CHECK'.ljust(w)} | {'COMPUTED':>14} | {'REFERENCE':>14} | {'ERR':>7} | RESULT")
print("-" * (w + 52))
for r in R: print(f"{r[0].ljust(w)} | {r[1]:>14} | {r[2]:>14} | {r[3]:>7} | {r[4]}")
ok = sum(1 for r in R if r[4] == "PASS")
print(f"\n{ok}/{len(R)} published figures verified by recomputation")
sys.exit(0 if ok == len(R) else 1)
