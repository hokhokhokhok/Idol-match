"""모듈 2 — Pathway 구성·핵심 타겟 선정 (기획안 4장).

스프린트 3 범위. 지금 구현된 것은 **타겟 후보 스코어링**과 **PMID 실재 검증**이다.
문헌 자동 수집·경로 병합(Reactome/WikiPathways/STRING)은 미구현이며,
그 사실을 숨기지 않고 collect 커맨드가 명시적으로 알린다.

  python -m m2_pathway score-targets --candidates candidates.csv
  python -m m2_pathway verify-pmids  --evidence pathway_evidence.csv
  python -m m2_pathway collect       --protocol P.yaml   (미구현 — 안내만)
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from common.cli import add_common_args, arg_config, build_dispatcher

from .targeting import Candidate, rank_candidates, split_by_structure

log = logging.getLogger("m2")

ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"


def _score_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p, protocol=False)
    p.add_argument("--candidates", required=True, type=Path,
                   help="gene,uniprot,centrality,literature_count,disease_assoc,pdb_id,resolution,"
                        "has_cocrystal_ligand,applicability,notes 컬럼 CSV")
    p.add_argument("--out", type=Path, default=None, help="기본: <candidates>_ranked.csv")
    p.add_argument("--top", type=int, default=15, help="리뷰 게이트에 올릴 상위 건수")


@arg_config(_score_args)
def score_targets(args: argparse.Namespace) -> int:
    """후보를 5개 지표로 점수화해 상위 N개를 리뷰 게이트용 목록으로 뽑는다."""
    with args.candidates.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        log.error("%s 가 비어 있다", args.candidates)
        return 1

    def _f(row, key, default=0.0):
        v = (row.get(key) or "").strip()
        return float(v) if v else default

    cands = [
        Candidate(
            gene=r["gene"].strip(),
            uniprot=(r.get("uniprot") or "").strip(),
            centrality=_f(r, "centrality"),
            literature_count=int(_f(r, "literature_count")),
            disease_assoc=_f(r, "disease_assoc"),
            pdb_id=(r.get("pdb_id") or "").strip() or None,
            resolution=_f(r, "resolution", None) if (r.get("resolution") or "").strip() else None,
            has_cocrystal_ligand=(r.get("has_cocrystal_ligand") or "").strip().lower()
            in {"1", "true", "y", "yes"},
            applicability=_f(r, "applicability", 0.5),
            notes=(r.get("notes") or "").strip(),
        )
        for r in rows
    ]

    ranked = rank_candidates(cands)
    dockable, no_structure = split_by_structure(ranked)

    out = args.out or args.candidates.with_name(args.candidates.stem + "_ranked.csv")
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["rank", "gene", "uniprot", "total", "centrality", "literature",
                    "disease_assoc", "structure", "applicability", "pdb_id", "dockable", "notes"])
        for i, c in enumerate(ranked, start=1):
            s = c.scores
            w.writerow([i, c.gene, c.uniprot, c.total, s["centrality"], s["literature"],
                        s["disease_assoc"], s["structure"], s["applicability"],
                        c.pdb_id or "", int(c.dockable), c.notes])

    print(f"후보 {len(ranked)}건 → {out}")
    print(f"\n리뷰 게이트 후보 상위 {min(args.top, len(dockable))}건 (도킹 가능):")
    for i, c in enumerate(dockable[: args.top], start=1):
        print(f"  {i:2d}. {c.gene:10s} {c.total:.3f}  PDB {c.pdb_id or '-':5s} "
              f"(구조 {c.scores['structure']:.2f} / 문헌 {c.scores['literature']:.2f})")
    if no_structure:
        print(f"\n구조 없음 — AlphaFold 사용 여부를 따로 판단할 것 ({len(no_structure)}건):")
        for c in no_structure[:10]:
            print(f"  - {c.gene:10s} {c.total:.3f} {c.notes}")
    print("\n이 목록은 제안이다. protocol.yaml 의 targets 는 사람이 확정해 직접 채운다 (리뷰 게이트).")
    return 0


def _verify_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p, protocol=False)
    p.add_argument("--evidence", required=True, type=Path, help="pmid 컬럼을 가진 CSV")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--email", default=None, help="NCBI 연락처. 지정하면 요청에 함께 보낸다")


@arg_config(_verify_args)
def verify_pmids(args: argparse.Namespace) -> int:
    """모든 PMID 를 PubMed API 로 재조회해 실재·제목 일치를 확인한다 (기획안 4.3).

    LLM 이 제안한 인용은 여기를 통과한 것만 보고서에 실린다. 확인 실패 건은 싣지 않는다.
    """
    with args.evidence.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    pmids = sorted({(r.get("pmid") or "").strip() for r in rows if (r.get("pmid") or "").strip()})
    if not pmids:
        log.error("%s 에 pmid 가 없다", args.evidence)
        return 1

    verified: dict[str, dict] = {}
    for i in range(0, len(pmids), 100):
        chunk = pmids[i : i + 100]
        params = {"db": "pubmed", "id": ",".join(chunk), "retmode": "json", "tool": "insilico-platform"}
        if args.email:
            params["email"] = args.email
        url = f"{ESUMMARY}?{urllib.parse.urlencode(params)}"
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 - 고정 도메인
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - 네트워크 실패를 통째로 보고
            log.error("PubMed 조회 실패: %s (사내 방화벽에서 막히는 경우가 있다)", exc)
            return 1
        result = payload.get("result", {})
        for pmid in chunk:
            entry = result.get(pmid)
            verified[pmid] = {
                "exists": bool(entry) and "error" not in entry,
                "title": (entry or {}).get("title"),
                "journal": (entry or {}).get("source"),
                "year": (entry or {}).get("pubdate", "")[:4] or None,
            }
        time.sleep(0.4)  # NCBI 권고 속도 제한

    out = args.out or args.evidence.with_name(args.evidence.stem + "_verified.csv")
    fields = list(rows[0].keys()) + ["pmid_exists", "pmid_title", "pmid_journal", "pmid_year"]
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            v = verified.get((r.get("pmid") or "").strip(), {})
            w.writerow(r | {
                "pmid_exists": int(bool(v.get("exists"))),
                "pmid_title": v.get("title"), "pmid_journal": v.get("journal"),
                "pmid_year": v.get("year"),
            })
    bad = [p for p, v in verified.items() if not v["exists"]]
    print(f"PMID {len(verified)}건 확인 → {out}")
    print(f"  실재 확인 {len(verified) - len(bad)}건 / 확인 실패 {len(bad)}건")
    if bad:
        print(f"  실패 PMID (보고서에서 제외할 것): {', '.join(bad[:20])}", file=sys.stderr)
    return 0


@arg_config(lambda p: add_common_args(p))
def collect(args: argparse.Namespace) -> int:
    """[미구현 — 스프린트 3] 문헌 수집·경로 병합·조절 관계 라벨링."""
    print(
        "모듈 2 의 자동 수집은 아직 구현되지 않았다 (기획안 11장 스프린트 3).\n"
        "현재 운용 방법:\n"
        "  1) 타겟 후보를 candidates.csv 로 직접 정리한다\n"
        "  2) python -m m2_pathway score-targets --candidates candidates.csv\n"
        "  3) 상위 후보를 사람이 검토해 protocol.yaml 의 targets 에 적는다 (리뷰 게이트)\n"
        "  4) python -m m6_registry approve --gate m2_targets --approver <이름>\n"
        "이 경로만으로도 모듈 3~6 은 전부 돌아간다.",
        file=sys.stderr,
    )
    return 0


main = build_dispatcher(
    "m2_pathway", "Pathway 구성·핵심 타겟 선정",
    {"score-targets": score_targets, "verify-pmids": verify_pmids, "collect": collect},
)

if __name__ == "__main__":
    raise SystemExit(main(None))
