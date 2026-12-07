import unittest, sys, os, tempfile, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Without the cryptography package no test below can run, so none is judged:
# 77, per docs/EXIT-CODES.md -- but only when this file is RUN. It is also
# IMPORTED, by zalcore.py, to count its tests, and a sys.exit at import time
# took that whole process down (SystemExit is not an Exception). So the
# import is allowed to fail quietly here and the skip happens in __main__.
try:
    import javidan2 as J
    from cryptography.exceptions import InvalidSignature, InvalidTag
    _MISSING = None
except ImportError as _e:
    J = None
    InvalidSignature = InvalidTag = Exception
    _MISSING = _e.name or str(_e)
PW = b"correct-horse-battery"; PW2 = b"another-long-password"

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.v = os.path.join(self.d, "vault"); J.identity(self.v, PW)
        self.src = os.path.join(self.d, "m.json")
        open(self.src, "w").write('{"mission":"M1"}')
        self.bak = os.path.join(self.d, "m.zjv"); J.backup(self.src, self.bak, PW, self.v)
    def p(self, n): return os.path.join(self.d, n)
    def corrupt(self, i, name):
        b = bytearray(open(self.bak, "rb").read()); b[i] ^= 1
        open(self.p(name), "wb").write(bytes(b)); return self.p(name)

    def test_round_trip(self):
        J.restore(self.bak, self.p("out.json"), PW, self.v)
        self.assertEqual(open(self.src).read(), open(self.p("out.json")).read())
    def test_recovery_test_all_pass(self):
        checks, info = J.verify(self.bak, PW, self.v, self.src)
        self.assertTrue(all(ok for _, ok in checks)); self.assertEqual(info["format"], "ZJV2")
    def test_wrong_password(self):
        with self.assertRaises(Exception): J.restore(self.bak, self.p("x"), PW2, self.v)
    def test_tampered_ciphertext(self):
        with self.assertRaises(Exception): J.restore(self.corrupt(80, "t1"), self.p("x"), PW, self.v)
    def test_tampered_signature_detected(self):
        with self.assertRaises(InvalidSignature):
            J.restore(self.corrupt(len(open(self.bak,'rb').read()) - 1, "t2"), self.p("x"), PW, self.v)
    def test_verify_reports_bad_signature(self):
        bad = self.corrupt(len(open(self.bak,'rb').read()) - 1, "t3")
        checks, _ = J.verify(bad, PW, self.v)
        self.assertFalse(all(ok for _, ok in checks))
    def test_foreign_vault_rejected(self):
        v2 = os.path.join(self.d, "vault2"); J.identity(v2, PW)
        with self.assertRaises(ValueError): J.restore(self.bak, self.p("x"), PW, v2)
    def test_no_overwrite_backup(self):
        with self.assertRaises(FileExistsError): J.backup(self.src, self.bak, PW, self.v)
    def test_no_overwrite_restore(self):
        J.restore(self.bak, self.p("o1"), PW, self.v)
        with self.assertRaises(FileExistsError): J.restore(self.bak, self.p("o1"), PW, self.v)
    def test_identity_folder_not_reused(self):
        with self.assertRaises(FileExistsError): J.identity(self.v, PW)
    def test_truncated(self):
        raw = open(self.bak, "rb").read(); open(self.p("tr"), "wb").write(raw[:40])
        with self.assertRaises(ValueError): J.restore(self.p("tr"), self.p("x"), PW, self.v)
    def test_bad_magic(self):
        raw = open(self.bak, "rb").read(); open(self.p("bm"), "wb").write(b"XXXX" + raw[4:])
        with self.assertRaises(ValueError): J.restore(self.p("bm"), self.p("x"), PW, self.v)
    def test_backup_file_is_private(self):
        self.assertEqual(oct(os.stat(self.bak).st_mode & 0o777), "0o600")
    def test_zjv1_still_restores_but_is_flagged(self):
        import os as _os
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        salt, nonce = _os.urandom(16), _os.urandom(12)
        h = b"ZJV1" + salt + nonce
        ct = AESGCM(J.derive(PW, salt)).encrypt(nonce, open(self.src, "rb").read(), h)
        old = self.p("old.zjv"); open(old, "wb").write(h + ct)
        checks, info = J.verify(old, PW, self.v, self.src)
        self.assertEqual(info["format"], "ZJV1")
        self.assertTrue(any("unsigned" in n and not ok for n, ok in checks))
    # The salt and the nonce sit in the header, which the signature also covers,
    # so flipping a bit there is caught by the signature and tells us nothing
    # about whether AES-GCM binds them. To test the binding itself, the header
    # is tampered with and then RE-SIGNED with the real vault key, so the
    # signature passes and only the AEAD can object. These two cases were
    # claimed as verified by skills/zal-javidan and had no test at all.
    def _resigned(self, index, name):
        """Flip one bit at `index`, then re-sign with the real vault key so the
        signature check passes and only AES-GCM's AAD binding can object."""
        priv = J._load_private(self.v, PW)
        siglen = len(priv.sign(b"probe"))
        b = bytearray(open(self.bak, "rb").read())
        b[index] ^= 1
        hdr_ct = bytes(b[:len(b) - siglen])
        open(self.p(name), "wb").write(hdr_ct + priv.sign(hdr_ct))
        return self.p(name)

    # assertRaises(Exception) is not enough here: with a stale signature these
    # would pass on InvalidSignature and say nothing about AES-GCM. InvalidTag
    # is the only outcome that shows the AEAD itself rejected the header.
    def test_tampered_salt_rejected_even_when_resigned(self):
        bad = self._resigned(len(J.MAGIC2), "salt_tampered.zjv")
        with self.assertRaises(InvalidTag):
            J.restore(bad, self.p("x_salt"), PW, self.v)

    def test_tampered_nonce_rejected_even_when_resigned(self):
        bad = self._resigned(len(J.MAGIC2) + J.SALT, "nonce_tampered.zjv")
        with self.assertRaises(InvalidTag):
            J.restore(bad, self.p("x_nonce"), PW, self.v)

    def test_verify_does_not_write_next_to_source(self):
        before = set(os.listdir(self.d)); J.verify(self.bak, PW, self.v, self.src)
        self.assertEqual(before, set(os.listdir(self.d)))
if __name__ == "__main__":
    if _MISSING:
        print(f"SKIP: {_MISSING} is not installed, so no backup can be signed or "
              "encrypted here. Install the cryptography package to run these tests.")
        sys.exit(77)
    unittest.main()
