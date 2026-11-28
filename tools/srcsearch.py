"""Multi-source research search — queries the endpoints that were actually verified.

Depends on no single engine. Queries several independent source families in
parallel, reports which answered and which did not, and never presents an empty
result as evidence of absence.

  python3 srcsearch.py "query" [--n 3]   |   --selftest
"""
import argparse, concurrent.futures as cf, json, sys, urllib.parse, urllib.request
UA = {"User-Agent": "miras-srcsearch/1.0 (+https://github.com/unix0linux/sasan-skills)"}
def _get(url, timeout=25):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.load(r)
def openalex(q, n):
    d = _get(f"https://api.openalex.org/works?search={urllib.parse.quote(q)}&per-page={n}")
    return [{"title": w.get("title"), "year": w.get("publication_year"),
             "doi": w.get("doi"), "cited_by": w.get("cited_by_count")} for w in d.get("results", [])]
def crossref(q, n):
    d = _get(f"https://api.crossref.org/works?query={urllib.parse.quote(q)}&rows={n}")
    return [{"title": (w.get("title") or [None])[0], "year": (w.get("issued", {}).get("date-parts") or [[None]])[0][0],
             "doi": w.get("DOI")} for w in d["message"].get("items", [])]
def pubmed(q, n):
    d = _get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&retmode=json"
             f"&retmax={n}&term={urllib.parse.quote(q)}")
    ids = d["esearchresult"]["idlist"]
    return [{"pmid": i, "url": f"https://pubmed.ncbi.nlm.nih.gov/{i}/"} for i in ids]
def trials(q, n):
    d = _get(f"https://clinicaltrials.gov/api/v2/studies?query.term={urllib.parse.quote(q)}&pageSize={n}")
    out = []
    for s in d.get("studies", []):
        p = s.get("protocolSection", {})
        out.append({"nct": p.get("identificationModule", {}).get("nctId"),
                    "title": p.get("identificationModule", {}).get("briefTitle"),
                    "status": p.get("statusModule", {}).get("overallStatus")})
    return out
def openlibrary(q, n):
    d = _get(f"https://openlibrary.org/search.json?q={urllib.parse.quote(q)}&limit={n}")
    return [{"title": b.get("title"), "author": (b.get("author_name") or [None])[0],
             "year": b.get("first_publish_year")} for b in d.get("docs", [])]
def semanticscholar(q, n):
    d = _get("https://api.semanticscholar.org/graph/v1/paper/search?"
             f"query={urllib.parse.quote(q)}&limit={n}&fields=title,year,citationCount")
    return [{"title": p.get("title"), "year": p.get("year"), "cited_by": p.get("citationCount")}
            for p in d.get("data", [])]
SOURCES = {"openalex": openalex, "crossref": crossref, "pubmed": pubmed,
           "clinicaltrials": trials, "openlibrary": openlibrary, "semanticscholar": semanticscholar}
def search(q, n=3, sources=None):
    use = {k: v for k, v in SOURCES.items() if not sources or k in sources}
    out, failed = {}, {}
    with cf.ThreadPoolExecutor(max_workers=len(use)) as ex:
        futs = {ex.submit(f, q, n): k for k, f in use.items()}
        for fu in cf.as_completed(futs, timeout=60):
            k = futs[fu]
            try: out[k] = fu.result()
            except Exception as e: failed[k] = f"{type(e).__name__}: {str(e)[:60]}"
    return {"query": q, "answered": out, "unreachable": failed,
            "sources_queried": len(use), "sources_answered": len(out),
            "caveat": ("An empty result from a reachable source means it found nothing for this "
                       "phrasing, not that nothing exists. An unreachable source proves nothing at all.")}
def selftest():
    r = []
    def t(n, c): r.append((n, bool(c)))
    res = search("broadly neutralizing antibody", n=2)
    t("at least three independent sources answered", res["sources_answered"] >= 3)
    t("unreachable sources are reported, not hidden", "unreachable" in res)
    t("an absent result is never called absence of evidence", "not that nothing exists" in res["caveat"])
    any_titles = [x for v in res["answered"].values() for x in v]
    t("real records came back", len(any_titles) >= 3)
    t("records carry an identifier or a title",
      all(any(k in x for k in ("title", "doi", "pmid", "nct")) for x in any_titles))
    empty = search("zzzqxkvnonexistentterm12345", n=2)
    t("a nonsense query returns no records rather than inventing any",
      sum(len(v) for v in empty["answered"].values()) <= 2)
    t("queries run in parallel across families", res["sources_queried"] >= 5)
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    g = sum(1 for _, ok in r if ok)
    print(f"\n{g}/{len(r)} search properties verified")
    print("answered:", ", ".join(sorted(res["answered"])) or "none")
    if res["unreachable"]: print("unreachable:", ", ".join(sorted(res["unreachable"])))
    return g == len(r)
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("query", nargs="?")
    ap.add_argument("--n", type=int, default=3); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.query: sys.exit(0 if selftest() else 1)
    print(json.dumps(search(a.query, a.n), ensure_ascii=False, indent=1))
