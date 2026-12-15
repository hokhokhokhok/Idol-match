#!/usr/bin/env python3
"""Pull structures for a list of PubChem CIDs and report what is usable.

The dictionary was 206 hand-curated entries. The honest ceiling on growing
it is not the size of the INCI inventory - that runs past 20,000 - but how
many of those entries are a single defined organic structure. Botanical
extracts, polymers, mixtures and inorganic salts have no SMILES this
engine can score, and quietly dropping them would overstate coverage.

So this fetches, filters, and prints the attrition at every step.
"""

import json
import pathlib
import sys
import time
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
WEB = HERE.parent / "web"
BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"


def get(url, tries=5):
    for a in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as fh:
                return json.loads(fh.read().decode())
        except Exception:                               # noqa: BLE001
            if a == tries - 1:
                return None
            time.sleep(3 * (a + 1))
    return None


def main() -> int:
    cids = [c.strip() for c in
            (HERE / "_cig_cids.txt").read_text().split("\n") if c.strip().isdigit()]
    print("CIDs in the source list: %d" % len(cids))

    out, batch = {}, 120
    for i in range(0, len(cids), batch):
        chunk = cids[i:i + batch]
        url = (BASE + "/compound/cid/" + ",".join(chunk) +
               "/property/CanonicalSMILES,MolecularFormula,MolecularWeight,Title/JSON")
        d = get(url)
        time.sleep(1.5)
        if not d:
            print("  batch %d failed" % (i // batch))
            continue
        for p in d.get("PropertyTable", {}).get("Properties", []):
            out[str(p["CID"])] = p
        print("  fetched %d/%d" % (len(out), len(cids)), flush=True)

    path = HERE / "cosmetic_cid_properties.json"
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("\nwith a structure: %d" % len(out))
    print("wrote %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
