#!/usr/bin/env python3
"""Find the Tox21 assays for the other nuclear receptors.

Why this matters more than another AR number. AR, GR, PR and MR share the
3-ketosteroid pocket, and the compounds at the top of this tool's
antagonist list are progestins - cyproterone, megestrol, chlormadinone,
drospirenone, dienogest - which are potent at PR and active at GR and MR.
The tool reports none of that. An "AR antagonist" with no selectivity
column is not a finding, and for a cosmetic ingredient a GR or PR hit is a
different safety question entirely.

PubChem rate-limits hard, so this backs off and caches.
"""

import json
import pathlib
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
CACHE = HERE / "nr_assay_index.json"

CANDIDATES = {
    "ER-alpha agonist (BG1-luc)": 743079,
    "ER-alpha antagonist (BG1-luc)": 743080,
    "ER-alpha agonist (BLA)": 743077,
    "ER-alpha antagonist (BLA)": 743078,
    "GR agonist (BLA)": 720719,
    "GR antagonist (BLA)": 720725,
    "PPAR-gamma agonist (BLA)": 743140,
    "PPAR-gamma antagonist (BLA)": 743199,
    "AhR (luc)": 743122,
    "TR-beta antagonist": 743067,
    "VDR agonist (BLA)": 743241,
    "VDR antagonist (BLA)": 743242,
    "Aromatase CYP19A1 inhibition": 743083,
    "PR (MDA-kb2 related)": 1347033,
    "RXR agonist": 1159531,
    "ER-alpha LBD agonist": 743075,
}


def get(url, tries=6):
    for a in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=45) as fh:
                return json.loads(fh.read().decode())
        except Exception as err:                        # noqa: BLE001
            if "503" in str(err) or "ServerBusy" in str(err) or a < tries - 1:
                time.sleep(4 * (a + 1))
                continue
            return None
    return None


def main() -> int:
    found = {}
    if CACHE.exists():
        found = json.loads(CACHE.read_text())
    for label, aid in CANDIDATES.items():
        if str(aid) in found:
            continue
        url = ("https://pubchem.ncbi.nlm.nih.gov/rest/pug/assay/aid/%d"
               "/description/JSON" % aid)
        d = get(url)
        time.sleep(2.5)
        if not d:
            print("  %-34s %7d  조회 실패" % (label, aid), flush=True)
            continue
        try:
            descr = d["PC_AssayContainer"][0]["assay"]["descr"]
            name = descr["name"]
            cols = [c["name"] for c in descr.get("results", [])]
            found[str(aid)] = {"label": label, "name": name, "columns": cols}
            print("  %-34s %7d  %s" % (label, aid, name[:70]), flush=True)
        except Exception:                               # noqa: BLE001
            print("  %-34s %7d  구조 해석 실패" % (label, aid), flush=True)
        CACHE.write_text(json.dumps(found, ensure_ascii=False, indent=1))
    print("\n확인된 어세이 %d개 → %s" % (len(found), CACHE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
