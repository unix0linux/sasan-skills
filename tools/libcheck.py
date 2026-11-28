"""Verify every library/archive endpoint this repo documents, by calling it.

Fixes the worst benchmark case: endpoints were documented without a single
successful call. Any endpoint that fails here must be corrected or removed
from the skill -- a documented API that was never called is a claim, not a fact.

  python3 libcheck.py [--json]
"""
import json, sys, time, urllib.request, urllib.error

UA = {"User-Agent": "miras-libcheck/1.0 (+https://github.com/unix0linux/sasan-skills)"}
# name, url, a substring that must appear in a correct response
ENDPOINTS = [
 ("OpenAlex works",      "https://api.openalex.org/works?search=persian%20manuscript&per-page=1", "results"),
 ("Crossref works",      "https://api.crossref.org/works?query=hiv+vaccine&rows=1", "DOI"),
 ("arXiv API",           "http://export.arxiv.org/api/query?search_query=all:germline&max_results=1", "<entry"),
 ("Open Library search", "https://openlibrary.org/search.json?q=shahnameh&limit=1", "numFound"),
 ("Internet Archive",    "https://archive.org/advancedsearch.php?q=shahnameh&rows=1&output=json", "response"),
 ("Gutendex (Gutenberg)","https://gutendex.com/books?search=rumi", "results"),
 ("Semantic Scholar",    "https://api.semanticscholar.org/graph/v1/paper/search?query=bnab&limit=1", "data"),
 ("HathiTrust Bib",      "https://catalog.hathitrust.org/api/volumes/brief/json/oclc:424023", "records"),
 ("Wikidata SPARQL",     "https://query.wikidata.org/sparql?query=SELECT%20?s%20WHERE%20%7B?s%20?p%20?o%7D%20LIMIT%201&format=json", "bindings"),
 ("Europeana record",    "https://api.europeana.eu/record/v2/search.json?wskey=api2demo&query=persia&rows=1", "items"),
 ("Library of Congress", "https://www.loc.gov/search/?q=persian&fo=json&c=1", "results"),
 ("Gallica SRU (BnF)",   "https://gallica.bnf.fr/SRU?operation=searchRetrieve&version=1.2&query=gallica%20all%20%22persan%22&maximumRecords=1", "numberOfRecords"),
 ("DOAJ articles",       "https://doaj.org/api/search/articles/hiv?pageSize=1", "results"),
 ("PubMed esearch",      "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=hiv+vaccine&retmode=json&retmax=1", "esearchresult"),
 ("ClinicalTrials v2",   "https://clinicaltrials.gov/api/v2/studies?query.term=HIV%20vaccine&pageSize=1", "studies"),
]

def check(name, url, needle, timeout=20):
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(200_000).decode("utf-8", "replace")
            ms = int((time.time() - t0) * 1000)
            ok = r.status == 200 and needle in body
            return {"name": name, "status": r.status, "ms": ms, "ok": ok,
                    "note": "" if ok else f"200 but '{needle}' not found"}
    except urllib.error.HTTPError as e:
        return {"name": name, "status": e.code, "ms": int((time.time()-t0)*1000), "ok": False, "note": e.reason}
    except Exception as e:
        return {"name": name, "status": None, "ms": int((time.time()-t0)*1000), "ok": False,
                "note": type(e).__name__ + ": " + str(e)[:80]}

if __name__ == "__main__":
    res = [check(*e) for e in ENDPOINTS]
    if "--json" in sys.argv:
        print(json.dumps(res, ensure_ascii=False, indent=1)); sys.exit(0)
    w = max(len(r["name"]) for r in res)
    print(f"{'ENDPOINT'.ljust(w)} | STATUS | TIME   | RESULT")
    print("-" * (w + 34))
    for r in res:
        print(f"{r['name'].ljust(w)} | {str(r['status'] or '---').rjust(6)} | {str(r['ms'])+'ms':>6} | "
              f"{'PASS' if r['ok'] else 'FAIL  ' + r['note'][:40]}")
    ok = sum(r["ok"] for r in res)
    print(f"\n{ok}/{len(res)} endpoints verified by a real call")
    sys.exit(0 if ok == len(res) else 1)
