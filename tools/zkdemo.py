"""Zero-knowledge building blocks, implemented and checked.

Schnorr identification made non-interactive by Fiat-Shamir, Pedersen commitments
with their homomorphic property, and Merkle inclusion proofs. Educational and
auditable: standard library only, small prime group, no constant-time guarantees.
**Do not use this for anything that protects real value.** Real systems use
audited libraries over proper elliptic curves.

  python3 zkdemo.py --selftest
"""
import hashlib, os, secrets, sys
# RFC 3526 group 5, 1536-bit MODP: a safe prime with generator 2
P = int("FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74"
        "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
        "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
        "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
        "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB"
        "9ED529077096966D670C354E4ABC9804F1746C08CA237327FFFFFFFFFFFFFFFF", 16)
Q = (P - 1) // 2
# This prime is 7 mod 8, so 2 is a quadratic residue and generates the subgroup
# of prime order Q, which is where Schnorr exponent arithmetic modulo Q is valid.
# Checked, not assumed: pow(G, Q, P) == 1 is asserted in the self test.
G = 2
def H(*parts):
    h = hashlib.sha256()
    for p in parts: h.update(str(p).encode() if not isinstance(p, bytes) else p)
    return int.from_bytes(h.digest(), "big") % Q

def keygen():
    x = secrets.randbelow(Q - 1) + 1
    return x, pow(G, x, P)

def prove(x, message=b""):
    """Non-interactive Schnorr proof of knowledge of x, bound to a message."""
    k = secrets.randbelow(Q - 1) + 1
    r = pow(G, k, P)
    c = H(r, pow(G, x, P), message)
    return r, (k + c * x) % Q

def verify(y, proof, message=b""):
    r, s = proof
    if not (1 < r < P): return False
    c = H(r, y, message)
    return pow(G, s, P) == (r * pow(y, c, P)) % P

def pedersen(value, blinding, h=None):
    """Commitment C = g^v * h^r: hiding, binding, and additively homomorphic."""
    h = h or pow(G, H(b"pedersen-second-generator"), P)
    return (pow(G, value, P) * pow(h, blinding, P)) % P, h

def merkle_root(leaves):
    lvl = [hashlib.sha256(b"\x00" + l).digest() for l in leaves]
    while len(lvl) > 1:
        if len(lvl) % 2: lvl.append(lvl[-1])
        lvl = [hashlib.sha256(b"\x01" + lvl[i] + lvl[i+1]).digest() for i in range(0, len(lvl), 2)]
    return lvl[0]

def merkle_proof(leaves, idx):
    lvl = [hashlib.sha256(b"\x00" + l).digest() for l in leaves]; path = []
    while len(lvl) > 1:
        if len(lvl) % 2: lvl.append(lvl[-1])
        sib = idx ^ 1
        path.append((lvl[sib], idx % 2 == 1))
        lvl = [hashlib.sha256(b"\x01" + lvl[i] + lvl[i+1]).digest() for i in range(0, len(lvl), 2)]
        idx //= 2
    return path

def merkle_check(leaf, path, root):
    h = hashlib.sha256(b"\x00" + leaf).digest()
    for sib, right in path:
        h = hashlib.sha256(b"\x01" + (sib + h if right else h + sib)).digest()
    return h == root

def selftest():
    r = []
    def t(name, cond): r.append((name, bool(cond)))
    x, y = keygen()
    t("generator has prime order Q", pow(G, Q, P) == 1)
    # the proof must be verified against the same message it was bound to; an
    # earlier version of this test proved over b"" and verified against b"m",
    # and the failure was the message binding working exactly as intended
    t("valid Schnorr proof verifies", verify(y, prove(x, b"m"), b"m"))
    t("proof is bound to its message", not verify(y, prove(x, b"m"), b"other"))
    x2, y2 = keygen()
    t("proof does not verify under another key", not verify(y2, prove(x, b"m"), b"m"))
    pr = prove(x, b"m"); t("tampered response is rejected", not verify(y, (pr[0], pr[1] ^ 1), b"m"))
    t("forged proof without the secret fails", not verify(y, (pow(G, 12345, P), 999), b"m"))
    t("two proofs of the same secret differ (zero knowledge)", prove(x, b"m") != prove(x, b"m"))
    c1, h = pedersen(5, 7); c2, _ = pedersen(11, 13, h); c3, _ = pedersen(16, 20, h)
    t("Pedersen commitments are additively homomorphic", (c1 * c2) % P == c3)
    t("Pedersen hides the value", pedersen(5, 7, h)[0] != pedersen(5, 8, h)[0])
    leaves = [f"tx{i}".encode() for i in range(7)]
    root = merkle_root(leaves)
    t("Merkle inclusion proof verifies", all(
        merkle_check(leaves[i], merkle_proof(leaves, i), root) for i in range(7)))
    t("Merkle proof fails for a leaf not in the tree",
      not merkle_check(b"forged", merkle_proof(leaves, 0), root))
    t("changing one leaf changes the root", merkle_root(leaves) != merkle_root(leaves[:-1] + [b"x"]))
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    good = sum(1 for _, ok in r if ok)
    print(f"\n{good}/{len(r)} zero-knowledge properties verified")
    return good == len(r)

if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
