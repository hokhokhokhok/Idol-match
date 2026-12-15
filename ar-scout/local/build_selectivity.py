#!/usr/bin/env python3
"""Cross-receptor selectivity from the other Tox21 nuclear-receptor screens.

AR is one of four 3-ketosteroid receptors sharing a pocket lineage, and
this tool ranked AR antagonists without ever asking what else they hit.
Its own top hits are progestins. Its own usable hits are phytoestrogens,
which are orders of magnitude more potent at ER than at AR - so proposing
them as anti-androgen actives is proposing an oestrogenic exposure.

Only the dictionary compounds are kept, because selectivity is something
you look up for a specific candidate, and the AR tables are already large.

    python3 build_selectivity.py
"""

import argparse
import csv
import json
import pathlib
import statistics
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
WEB = HERE.parent / "web"
RAW = HERE / "nr_raw"

PANEL = [
    ("743075", "ER", "ER-alpha 작용제", "activator"),
    ("743083", "ARO", "아로마테이즈 억제", "inhibitor"),
    ("743122", "AhR", "AhR 활성화", "activator"),
    ("743067", "TR", "TR-beta 길항", "inhibitor"),
]

KEY_JS = r"""
const AR = require(%(armodel)s);
const PR = require(%(predict)s);
const fs = require('fs');
const want = {};
for (const e of PR.INGREDIENTS) {
  try { want[AR.structureIdOf(AR.parseSmiles(e[2]))] = e[1]; } catch (err) {}
}
const rows = fs.readFileSync(%(infile)s, 'utf8').split('\n');
const out = [];
for (const line of rows) {
  if (!line) continue;
  const tab = line.indexOf('\t');
  const cid = line.slice(0, tab), smi = line.slice(tab + 1);
  try {
    const id = AR.structureIdOf(AR.parseSmiles(smi));
    if (want[id]) out.push(cid + '\t' + id + '\t' + want[id]);
  } catch (err) {}
}
fs.writeFileSync(%(outfile)s, out.join('\n'));
"""


def num(v):
    try:
        f = float(str(v).strip())
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=pathlib.Path,
                    default=WEB / "assets" / "selectivity.json")
    args = ap.parse_args()

    per_assay, smiles_of = {}, {}
    for aid, short, label, direction in PANEL:
        path = RAW / ("aid_%s.csv" % aid)
        if not path.exists():
            print("  %s 없음, 건너뜀" % aid)
            continue
        kept = 0
        with open(path, newline="", encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh)
            pot_cols = [c for c in (reader.fieldnames or []) if c.startswith("Potency-Replicate")]
            phe_cols = [c for c in (reader.fieldnames or []) if c.startswith("Phenotype-Replicate")]
            for row in reader:
                tag = (row.get("PUBCHEM_RESULT_TAG") or "").strip()
                if not tag.isdigit():
                    continue                      # metadata header rows
                cid = (row.get("PUBCHEM_CID") or "").strip()
                smi = (row.get("PUBCHEM_EXT_DATASOURCE_SMILES") or "").strip()
                if not cid.isdigit() or not smi:
                    continue
                outcome = (row.get("PUBCHEM_ACTIVITY_OUTCOME") or "").strip().lower()
                phen = [(row.get(c) or "").strip().lower() for c in phe_cols]
                phen = [p for p in phen if p and p not in ("inconclusive",)]
                pots = [num(row.get(c)) for c in pot_cols]
                pots = [p for p in pots if p is not None]
                if outcome != "active" and not pots:
                    continue
                smiles_of[cid] = smi
                rec = {"o": outcome}
                if pots:
                    rec["p"] = round(statistics.median(pots), 3)
                if phen:
                    rec["d"] = max(set(phen), key=phen.count)
                per_assay.setdefault(cid, {})[short] = rec
                kept += 1
        print("  %s  %-16s  %d rows" % (aid, label, kept))

    print("\ncompounds with any reading: %d" % len(per_assay))

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sel-"))
    infile, outfile, script = tmp / "in.tsv", tmp / "out.tsv", tmp / "k.js"
    infile.write_text("\n".join("%s\t%s" % (c, s) for c, s in smiles_of.items()),
                      encoding="utf-8")
    script.write_text(KEY_JS % {"armodel": json.dumps(str(WEB / "armodel.js")),
                                "predict": json.dumps(str(WEB / "predict.js")),
                                "infile": json.dumps(str(infile)),
                                "outfile": json.dumps(str(outfile))},
                      encoding="utf-8")
    proc = subprocess.run(["node", "--max-old-space-size=4096", str(script)],
                          capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit(proc.stderr[-2000:])

    data = {}
    for ln in outfile.read_text(encoding="utf-8").split("\n"):
        if not ln:
            continue
        cid, key, name = ln.split("\t")
        rec = per_assay.get(cid)
        if rec:
            data[key] = rec

    payload = {
        "source": "PubChem Tox21: AID 743075 (ER-alpha), 743083 (aromatase), "
                  "743122 (AhR), 743067 (TR-beta)",
        "panel": [{"k": s, "label": l, "dir": d} for _, s, l, d in PANEL],
        "fields": {"o": "활성 여부", "p": "역가 AC50 (µM, 리플리케이트 중앙값)",
                   "d": "관찰된 표현형"},
        "data": data,
    }
    args.out.write_text(json.dumps(payload, ensure_ascii=False,
                                   separators=(",", ":")), encoding="utf-8")
    print("dictionary compounds covered: %d" % len(data))
    print("wrote %s (%.0f KB)" % (args.out, args.out.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
