"""ZAL::AWAKEN capability proof — reproduce KNOWN results before claiming new ones."""
import sys
# Without these packages nothing below can be computed, so nothing is judged:
# exit 77, the code docs/EXIT-CODES.md gives to "a precondition was missing".
# It used to die with a traceback, which the suite counted as a FAILED proof
# of the environment -- and CI's no-packages job went red on it every run.
try:
    import astropy.units as u, astropy.constants as c, numpy as np, sympy as sp
    # scipy too: it was imported at the bottom, outside this guard, so a machine
    # with the other three and no scipy got a FAIL where nothing was judged.
    from scipy.integrate import quad
except ImportError as _e:
    print(f"SKIP: {_e.name or _e} is not installed, so no physical result can be "
          "reproduced here. Install astropy, numpy and sympy to run this proof.")
    sys.exit(77)
R=[]
def chk(name, got, expect, tol, unit=""):
    err=abs(got-expect)/abs(expect)
    R.append((name, f"{got:.6g}{unit}", f"{expect:.6g}{unit}", f"{err:.2e}", "PASS" if err<tol else "FAIL"))

# 1. Kepler III: Earth's orbital period from G, M_sun, 1 AU
T=(2*np.pi*np.sqrt((1*u.au)**3/(c.G*c.M_sun))).to(u.day).value
chk("Kepler III -> Earth year", T, 365.256, 1e-3, " d")
# 2. Schwarzschild radius of the Sun (known ~2.953 km)
rs=(2*c.G*c.M_sun/c.c**2).to(u.km).value
chk("Schwarzschild radius, Sun", rs, 2.953, 1e-3, " km")
# 3. Hydrogen ground-state energy from first principles (known -13.6057 eV)
E=-(c.m_e*c.e.si**4/(8*c.eps0**2*c.h**2)).to(u.eV).value
chk("Hydrogen ground state", E, -13.6057, 1e-4, " eV")
# 4. Wien peak for a 5772 K blackbody -> ~501.6 nm
lam=(c.b_wien/(5772*u.K)).to(u.nm).value
chk("Wien peak, T=5772K", lam, 501.6, 1e-3, " nm")
# 5. Symbolic: closed form of sum k^2 -> n(n+1)(2n+1)/6, checked at n=100
n,k=sp.symbols('n k', positive=True, integer=True)
s=sp.simplify(sp.summation(k**2,(k,1,n)))
chk("Sum k^2 closed form @n=100", float(s.subs(n,100)), 338350.0, 1e-12)
# 6. Numerical vs analytic integral of exp(-x^2) over R -> sqrt(pi)
val,_=quad(lambda x: np.exp(-x*x), -np.inf, np.inf)
chk("Gaussian integral", val, float(np.sqrt(np.pi)), 1e-8)

w=max(len(r[0]) for r in R)
print(f"{'CHECK'.ljust(w)} | {'COMPUTED':>14} | {'ACCEPTED':>14} | {'REL.ERR':>8} | RESULT")
print("-"*(w+58))
for r in R: print(f"{r[0].ljust(w)} | {r[1]:>14} | {r[2]:>14} | {r[3]:>8} | {r[4]}")
failed = [r[0] for r in R if r[4] != "PASS"]
print(f"\n{len(R)-len(failed)}/{len(R)} passed")
# The runner judges a suite by its exit status. Without this, a FAILING
# environment proof exited 0 and was recorded as PASS: the one suite whose
# job is to detect a broken astropy or scipy could not report one.
if failed:
    import sys; print("FAILED: " + ", ".join(failed), file=sys.stderr); sys.exit(1)
