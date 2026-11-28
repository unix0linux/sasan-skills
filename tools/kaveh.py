"""KAVEH — structural analysis of a binary or file, from first principles.

Reverse engineering begins with anatomy: what the thing is made of, how the
parts relate, and where the unknowns are. This parses real structure rather
than guessing from a file name, and labels every inference as an inference.

Pure stdlib. Read-only: it never executes what it analyses, which is the whole
point of static analysis. Analyse only what you are permitted to analyse.

  python3 kaveh.py FILE [--json] [--strings N]
"""
import argparse, json, math, os, re, struct, sys
from collections import Counter

MAGIC = [
    (b"\x7fELF", "ELF", "Unix executable, shared object or core"),
    (b"MZ", "PE/DOS", "Windows executable or DOS stub"),
    (b"\xca\xfe\xba\xbe", "Mach-O fat / Java class", "ambiguous magic, see below"),
    (b"\xcf\xfa\xed\xfe", "Mach-O 64", "macOS executable"),
    (b"PK\x03\x04", "ZIP", "archive, or jar/apk/docx/odt container"),
    (b"\x1f\x8b", "gzip", "compressed stream"),
    (b"%PDF", "PDF", "document"),
    (b"\xfd7zXZ", "xz", "compressed stream"),
    (b"\x28\xb5\x2f\xfd", "zstd", "compressed stream"),
    (b"hsqs", "squashfs", "read-only filesystem image"),
    (b"\x89PNG", "PNG", "image"),
    (b"#!", "script", "interpreted, see the shebang"),
]
E_TYPE = {0: "NONE", 1: "REL (object)", 2: "EXEC (fixed address)", 3: "DYN (PIE or shared library)", 4: "CORE"}
E_MACHINE = {0x03: "x86", 0x28: "ARM", 0x3E: "x86-64", 0xB7: "AArch64", 0xF3: "RISC-V", 0x08: "MIPS", 0x16: "s390"}
SHT = {1: "PROGBITS", 2: "SYMTAB", 3: "STRTAB", 4: "RELA", 6: "DYNAMIC", 8: "NOBITS", 11: "DYNSYM", 14: "INIT_ARRAY"}

def entropy(b):
    if not b: return 0.0
    c = Counter(b); n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())

def identify(data):
    for sig, name, note in MAGIC:
        if data.startswith(sig): return name, note
    return "unknown", "no known magic in the first bytes"

def parse_elf(data):
    """Parse the ELF header, sections and dynamic dependencies. Returns a model."""
    if len(data) < 64 or data[:4] != b"\x7fELF": return None
    cls, endi = data[4], data[5]
    bits = {1: 32, 2: 64}.get(cls)
    end = "<" if endi == 1 else ">"
    if bits is None: return {"error": "invalid EI_CLASS"}
    m = {"bits": bits, "endian": "little" if endi == 1 else "big"}
    if bits == 64:
        (e_type, e_machine, _, e_entry, e_phoff, e_shoff, _, _, e_phentsize, e_phnum,
         e_shentsize, e_shnum, e_shstrndx) = struct.unpack_from(end + "HHIQQQIHHHHHH", data, 16)
    else:
        (e_type, e_machine, _, e_entry, e_phoff, e_shoff, _, _, e_phentsize, e_phnum,
         e_shentsize, e_shnum, e_shstrndx) = struct.unpack_from(end + "HHIIIIIHHHHHH", data, 16)
    m.update(type=E_TYPE.get(e_type, f"0x{e_type:x}"), machine=E_MACHINE.get(e_machine, f"0x{e_machine:x}"),
             entry=hex(e_entry), sections=e_shnum, segments=e_phnum)
    # section headers
    secs = []
    if e_shoff and e_shnum and e_shstrndx < e_shnum:
        fmt = end + ("IIQQQQIIQQ" if bits == 64 else "IIIIIIIIII")
        size = struct.calcsize(fmt)
        try:
            raw = [struct.unpack_from(fmt, data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
            stroff = raw[e_shstrndx][4]
            def nm(off):
                e = data.index(b"\0", stroff + off)
                return data[stroff + off:e].decode("utf-8", "replace")
            for r in raw:
                name, typ, off, sz = nm(r[0]), r[1], r[4], r[5]
                body = data[off:off + sz] if typ != 8 and off + sz <= len(data) else b""
                secs.append({"name": name, "type": SHT.get(typ, str(typ)), "size": sz,
                             "entropy": round(entropy(body[:65536]), 3) if body else None})
        except Exception as e:
            m["section_parse_error"] = type(e).__name__
    m["section_list"] = secs
    # dynamic dependencies, read out of .dynstr via DT_NEEDED
    needed, runpath = [], None
    dyn = next((s for s in secs if s["name"] == ".dynamic"), None)
    dstr = next((s for s in secs if s["name"] == ".dynstr"), None)
    if dyn and dstr:
        try:
            doff = [s for s in secs].index(dyn)
            fmt = end + ("IIQQQQIIQQ" if bits == 64 else "IIIIIIIIII")
            d_off = struct.unpack_from(fmt, data, e_shoff + doff * e_shentsize)[4]
            s_off = struct.unpack_from(fmt, data, e_shoff + [s["name"] for s in secs].index(".dynstr") * e_shentsize)[4]
            step = 16 if bits == 64 else 8
            pk = end + ("qQ" if bits == 64 else "iI")
            for i in range(0, dyn["size"], step):
                tag, val = struct.unpack_from(pk, data, d_off + i)
                if tag == 0: break
                if tag == 1:   # DT_NEEDED
                    e = data.index(b"\0", s_off + val); needed.append(data[s_off + val:e].decode("utf-8", "replace"))
                elif tag in (15, 29):  # RPATH / RUNPATH
                    e = data.index(b"\0", s_off + val); runpath = data[s_off + val:e].decode("utf-8", "replace")
        except Exception as e:
            m["dynamic_parse_error"] = type(e).__name__
    m["needed_libraries"] = needed
    m["runpath"] = runpath
    return m

STR_RE = re.compile(rb"[\x20-\x7e]{6,}")
CLASSIFY = [("url", re.compile(r"^(https?|ftp)://")), ("path", re.compile(r"^(/[\w./-]{4,})$")),
            ("format", re.compile(r"%[sdxfup]")), ("error_text", re.compile(r"(?i)error|fail|cannot|invalid")),
            ("env_var", re.compile(r"^[A-Z][A-Z0-9_]{3,}$"))]

def strings(data, limit=25):
    out = Counter()
    for m in STR_RE.finditer(data[:4_000_000]):
        s = m.group().decode("ascii", "replace")
        for kind, rx in CLASSIFY:
            if rx.search(s): out[(kind, s)] += 1; break
    return [{"kind": k, "value": v[:120], "count": c} for (k, v), c in out.most_common(limit)]

def analyse(path, nstrings=25):
    data = open(path, "rb").read()
    fmt, note = identify(data)
    model = {"file": os.path.basename(path), "bytes": len(data), "format": fmt, "note": note,
             "overall_entropy": round(entropy(data[:1_000_000]), 3)}
    model["entropy_reading"] = (
        "near 8.0 across the whole file means compressed, encrypted or packed — expect little to read statically"
        if model["overall_entropy"] > 7.5 else
        "typical of code and data that is not packed" if model["overall_entropy"] > 4 else
        "low: mostly text, padding or sparse content")
    if fmt == "ELF":
        # a truncated or malformed ELF is the normal case in this work, not an
        # exception: report it as damaged rather than crashing on it
        model["elf"] = parse_elf(data) or {"error": "truncated or malformed ELF header"}
        hi = [s["name"] for s in model["elf"].get("section_list", [])
              if s.get("entropy") and s["entropy"] > 7.2 and s["size"] > 1024]
        if hi: model["high_entropy_sections"] = hi
    if fmt == "script":
        model["shebang"] = data.split(b"\n", 1)[0].decode("utf-8", "replace")
    model["strings"] = strings(data, nstrings)
    model["unknowns"] = []
    if fmt == "unknown": model["unknowns"].append("format not identified by magic; structure is a hypothesis")
    if model.get("high_entropy_sections"): model["unknowns"].append("packed or encrypted sections: static view is incomplete")
    if model.get("elf", {}).get("error"):
        model["unknowns"].append("ELF header unreadable: " + model["elf"]["error"])
    elif not model.get("elf", {}).get("needed_libraries") and fmt == "ELF":
        model["unknowns"].append("no dynamic dependencies found: statically linked, or the parse missed them")
    return model

def report(m):
    print(f"FILE        : {m['file']}  ({m['bytes']:,} bytes)")
    print(f"FORMAT      : {m['format']} — {m['note']}")
    print(f"ENTROPY     : {m['overall_entropy']} — {m['entropy_reading']}")
    if "shebang" in m: print(f"SHEBANG     : {m['shebang']}")
    e = m.get("elf")
    if e and "error" not in e:
        print(f"ELF         : {e['bits']}-bit {e['endian']}-endian, {e['type']}, {e['machine']}, entry {e['entry']}")
        print(f"              {e['sections']} sections, {e['segments']} segments")
        if e.get("needed_libraries"):
            print(f"DEPENDS ON  : {', '.join(e['needed_libraries'])}")
        if e.get("runpath"): print(f"RUNPATH     : {e['runpath']}")
        big = sorted((s for s in e.get("section_list", []) if s["size"]), key=lambda s: -s["size"])[:6]
        if big:
            print("LARGEST     : " + ", ".join(f"{s['name']}({s['size']}B"
                  + (f", H={s['entropy']}" if s['entropy'] is not None else "") + ")" for s in big))
    if m.get("high_entropy_sections"):
        print(f"PACKED?     : {', '.join(m['high_entropy_sections'])}")
    if m["strings"]:
        print("STRINGS     :")
        for s in m["strings"][:8]:
            print(f"              [{s['kind']}] {s['value']}")
    if m["unknowns"]:
        print("UNKNOWNS    :")
        for u in m["unknowns"]: print(f"              - {u}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("file"); ap.add_argument("--json", action="store_true")
    ap.add_argument("--strings", type=int, default=25)
    a = ap.parse_args()
    m = analyse(a.file, a.strings)
    print(json.dumps(m, ensure_ascii=False, indent=1) if a.json else "", end="")
    if not a.json: report(m)
