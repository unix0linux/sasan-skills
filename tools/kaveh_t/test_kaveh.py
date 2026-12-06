import unittest, sys, os, shutil, subprocess, struct, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kaveh import analyse, parse_elf, identify, entropy

def have(t):
    # shutil.which, not a `which` subprocess: no binary to be missing, nothing to hang.
    return shutil.which(t) is not None

class T(unittest.TestCase):
    def test_identifies_elf(self):
        # A minimal ELF64 header built here, not /bin/ls: on macOS /bin/ls is
        # a Mach-O universal binary, and this test failed on every Mac for a
        # reason that had nothing to do with the code -- it measured the HOST.
        hdr = struct.pack("<4sBBBB8sHHIQQQIHHHHHH", b"\x7fELF", 2, 1, 1, 0,
                          b"\0" * 8, 2, 0x3E, 1, 0x401000, 64, 0, 0, 64, 56,
                          0, 64, 0, 0)
        with tempfile.NamedTemporaryFile(suffix=".elf", delete=False) as fh:
            fh.write(hdr)
        try:
            m = analyse(fh.name)
            self.assertEqual(m["format"], "ELF")
            self.assertEqual(m["elf"]["bits"], 64)
            self.assertEqual(m["elf"]["machine"], "x86-64")
        finally:
            os.unlink(fh.name)
    def test_elf_fields_match_readelf(self):
        if not have("readelf"): self.skipTest("readelf absent")
        out = subprocess.run(["readelf", "-h", "/bin/ls"], capture_output=True, text=True, timeout=60).stdout
        m = analyse("/bin/ls")["elf"]
        self.assertIn("ELF64", out); self.assertEqual(m["bits"], 64)
        self.assertIn("X86-64", out.upper()); self.assertEqual(m["machine"], "x86-64")
        want = int([l for l in out.splitlines() if "Entry point" in l][0].split()[-1], 16)
        self.assertEqual(int(m["entry"], 16), want)
        nsec = int([l for l in out.splitlines() if "Number of section headers" in l][0].split()[-1])
        self.assertEqual(m["sections"], nsec)
    def test_dependencies_match_ldd(self):
        if not have("ldd"): self.skipTest("ldd absent")
        out = subprocess.run(["ldd", "/bin/ls"], capture_output=True, text=True, timeout=60).stdout
        for lib in analyse("/bin/ls")["elf"]["needed_libraries"]:
            self.assertIn(lib, out, f"{lib} reported but ldd does not list it")
    def test_section_names_match_readelf(self):
        if not have("readelf"): self.skipTest("readelf absent")
        out = subprocess.run(["readelf", "-S", "/bin/ls"], capture_output=True, text=True, timeout=60).stdout
        names = {s["name"] for s in analyse("/bin/ls")["elf"]["section_list"] if s["name"]}
        for n in (".text", ".rodata", ".dynstr"):
            self.assertIn(n, names); self.assertIn(n, out)
    def test_entropy_bounds(self):
        self.assertAlmostEqual(entropy(b"\0" * 1000), 0.0, places=6)
        self.assertGreater(entropy(bytes(range(256)) * 4), 7.9)
    def test_high_entropy_flagged(self):
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            f.write(os.urandom(200000)); p = f.name
        m = analyse(p); self.assertGreater(m["overall_entropy"], 7.9)
        self.assertIn("compressed, encrypted or packed", m["entropy_reading"])
    def test_script_shebang(self):
        with tempfile.NamedTemporaryFile(suffix=".sh", mode="w", delete=False) as f:
            f.write("#!/bin/sh\necho hello world from a script\n"); p = f.name
        m = analyse(p); self.assertEqual(m["format"], "script")
        self.assertEqual(m["shebang"], "#!/bin/sh")
    def test_unknown_format_is_declared_unknown(self):
        with tempfile.NamedTemporaryFile(suffix=".dat", delete=False) as f:
            f.write(b"QQQQ" + b"plain text payload " * 50); p = f.name
        m = analyse(p); self.assertEqual(m["format"], "unknown")
        self.assertTrue(any("hypothesis" in u for u in m["unknowns"]))
    def test_truncated_elf_does_not_crash(self):
        with tempfile.NamedTemporaryFile(suffix=".elf", delete=False) as f:
            f.write(b"\x7fELF" + b"\x02\x01" + b"\0" * 20); p = f.name
        self.assertIsInstance(analyse(p), dict)
    def test_invalid_class(self):
        self.assertEqual(parse_elf(b"\x7fELF\x09\x01" + b"\0" * 100)["error"], "invalid EI_CLASS")
    def test_zip_magic(self):
        self.assertEqual(identify(b"PK\x03\x04rest")[0], "ZIP")
    def test_reports_unknowns_not_certainties(self):
        self.assertIn("unknowns", analyse("/bin/ls"))
if __name__ == "__main__": unittest.main()
