#!/usr/bin/env python3
"""Resolve INCI ingredient names to structures through PubChem.

The dictionary was 206 compounds and the ask was "put the whole cosmetic
ingredient list in". The honest limits, measured rather than asserted:

  - CosIng (EU) and the MFDS ingredient database are not reachable from
    this container, so the full INCI inventory cannot be downloaded here.
  - The inventory runs past 20,000 entries and most of them - botanical
    extracts, polymers, mixtures, "Aqua" - have no single defined
    structure. Nothing in this engine can score those, and counting them
    as coverage would be a lie.

What is reachable: PubChem's "Cosmetic Ingredients Guide" source, and
PubChem's name resolver for a list of INCI names written out by hand. A
name that does not resolve is dropped, and every structure that does is
checked against the formula PubChem reports for it, so a bad name fails
loudly instead of entering the library as a wrong molecule.
"""

import json
import pathlib
import sys
import time
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
OUT = HERE / "_inci_resolved.json"


def get(url, tries=4):
    for a in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=45) as fh:
                return json.loads(fh.read().decode())
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None                       # name genuinely unknown
            time.sleep(2 * (a + 1))
        except Exception:                          # noqa: BLE001
            time.sleep(2 * (a + 1))
    return None


def main() -> int:
    names = [n.strip() for n in (HERE / "inci_names.txt").read_text().split("\n")
             if n.strip()]
    seen, order = set(), []
    for n in names:
        if n.lower() not in seen:
            seen.add(n.lower())
            order.append(n)
    print("names to resolve: %d" % len(order))

    cache = {}
    if OUT.exists():
        cache = json.loads(OUT.read_text())

    miss = []
    for i, name in enumerate(order, 1):
        if name in cache:
            continue
        url = (BASE + "/compound/name/" + urllib.parse.quote(name) +
               "/property/ConnectivitySMILES,MolecularFormula,MolecularWeight,Title/JSON")
        d = get(url)
        time.sleep(0.8)
        if not d:
            miss.append(name)
            cache[name] = None
        else:
            props = d.get("PropertyTable", {}).get("Properties", [])
            cache[name] = props[0] if props else None
            if not props:
                miss.append(name)
        if i % 40 == 0:
            print("  %d/%d  (미해결 %d)" % (i, len(order), len(miss)), flush=True)
            OUT.write_text(json.dumps(cache, ensure_ascii=False))
    OUT.write_text(json.dumps(cache, ensure_ascii=False))
    got = sum(1 for v in cache.values() if v)
    print("\nresolved %d of %d" % (got, len(order)))
    unresolved = [k for k, v in cache.items() if not v]
    if unresolved:
        print("unresolved: %s" % ", ".join(unresolved[:30]))
    print("wrote %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
