"""사내망 Streamlit 대시보드 (기획안 2.1, 8.3).

UI 는 잡을 제출하고 상태를 읽을 뿐이다. 750개 도킹 잡은 Snakemake 가 맡는다 —
브라우저 창이 닫히면 끝나는 구조여서는 안 된다.

  PYTHONPATH=src streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common import db                      # noqa: E402
from common.paths import layout            # noqa: E402
from common.provenance import make_run_id  # noqa: E402
from common.schema import Protocol         # noqa: E402

st.set_page_config(page_title="인실리코 스크리닝 플랫폼", layout="wide")
LAY = layout(ROOT)


def run_cli(module: str, *args: str) -> subprocess.CompletedProcess:
    env = os.environ | {"PYTHONPATH": str(ROOT / "src")}
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False,
    )


# ------------------------------------------------------------------ 사이드바
st.sidebar.header("프로토콜")
protocols = sorted(LAY.protocol_dir.glob("*.yaml"))
if not protocols:
    st.sidebar.error("protocol/*.yaml 이 없다")
    st.stop()
choice = st.sidebar.selectbox("protocol.yaml", protocols, format_func=lambda p: p.name)

try:
    protocol = Protocol.load(choice)
except Exception as exc:  # noqa: BLE001 - 검증 실패를 화면에 그대로 보여준다
    st.sidebar.error("프로토콜 검증 실패")
    st.code(str(exc))
    st.stop()

run_id = st.sidebar.text_input("run_id", value=make_run_id(protocol))
st.sidebar.caption(f"protocol_sha `{protocol.protocol_sha[:16]}…`")

st.title(protocol.project.objective)
st.caption(f"{protocol.project.id} · {protocol.project.owner} · run `{run_id}`")

tab_run, tab_qc, tab_results, tab_gate, tab_history = st.tabs(
    ["실행", "QC", "결과", "리뷰 게이트", "이력"]
)

# ------------------------------------------------------------------ 실행
with tab_run:
    st.subheader("모듈 실행")
    st.write(
        "긴 작업(도킹)은 터미널에서 Snakemake 로 돌린다. 이 화면은 짧은 단계 실행과 상태 확인용이다."
    )
    st.code(
        f"PYTHONPATH=src snakemake -s workflow/Snakefile --cores 16 "
        f"--config protocol={choice.relative_to(ROOT)} run_id={run_id}",
        language="bash",
    )
    cols = st.columns(4)
    steps = [
        ("설정 검증", "m1_protocol", ["validate"]),
        ("실행 등록", "m1_protocol", ["init-run"]),
        ("화합물 준비", "m3_structure", ["prepare-ligands"]),
        ("물성·ADMET", "m4_screen", ["profile"]),
    ]
    for col, (label, module, argv) in zip(cols, steps):
        if col.button(label, use_container_width=True):
            res = run_cli(module, *argv, "--protocol", str(choice), "--run-id", run_id)
            (st.success if res.returncode == 0 else st.error)(f"{label} rc={res.returncode}")
            st.code((res.stdout + res.stderr)[-4000:])

    st.divider()
    st.subheader("타겟 상태")
    rows = []
    for t in protocol.targets:
        rep = LAY.redock_report(t.pdb)
        redock = json.loads(rep.read_text(encoding="utf-8")) if rep.exists() else {}
        rows.append({
            "PDB": t.pdb, "UniProt": t.uniprot, "라벨": t.label or "",
            "raw.pdb": LAY.raw_pdb(t.pdb).exists(),
            "box.json": LAY.box_json(t.pdb).exists(),
            "receptor.pdbqt": LAY.receptor(t.pdb).exists(),
            "redock RMSD": redock.get("rmsd"), "판정": redock.get("verdict", "not_run"),
        })
    st.dataframe(pd.DataFrame(rows) if rows else pd.DataFrame(), use_container_width=True)
    if not rows:
        st.info("protocol.targets 가 비어 있다. 모듈 2 리뷰 게이트를 먼저 통과시켜라.")

# ------------------------------------------------------------------ QC
with tab_qc:
    for name, title in [("ligand_prep_summary.json", "화합물 전처리"),
                        ("qc_docking.json", "도킹 잡"),
                        ("qc_summary.json", "도킹 QC")]:
        p = LAY.results_dir(run_id) / name
        st.subheader(title)
        if p.exists():
            st.json(json.loads(p.read_text(encoding="utf-8")))
        else:
            st.caption(f"{name} 없음")

# ------------------------------------------------------------------ 결과
with tab_results:
    ranking = LAY.results_dir(run_id) / "ranking.csv"
    if ranking.exists():
        df = pd.read_csv(ranking)
        st.subheader("종합 우선순위")
        st.caption(
            f"가중치 — affinity {protocol.scoring.weights.affinity} · "
            f"ADMET {protocol.scoring.weights.admet} · druglike {protocol.scoring.weights.druglike} · "
            f"novelty {protocol.scoring.weights.novelty} (보고서 첫 장에 그대로 인쇄된다)"
        )
        st.dataframe(df, use_container_width=True)
        primary = df[df["tier"] == "primary"]
        if not primary.empty:
            st.bar_chart(primary.head(20).set_index("cmpd_id")["priority"])
        demoted = df[df["tier"] == "demoted"]
        if not demoted.empty:
            st.warning(f"차단 플래그로 강등된 후보 {len(demoted)}건")
            st.dataframe(demoted, use_container_width=True)
    else:
        st.caption("ranking.csv 없음 — m5_report score 를 먼저 돌려라")

    admet = LAY.results_dir(run_id) / "admet.csv"
    if admet.exists():
        st.subheader("물성·약물성 프로파일")
        st.dataframe(pd.read_csv(admet), use_container_width=True)

# ------------------------------------------------------------------ 리뷰 게이트
with tab_gate:
    st.subheader("승인 기록")
    st.caption("모듈 2(핵심 타겟 확정)와 모듈 5(최종 우선순위 해석) 두 곳만 사람이 승인한다.")
    gate = st.selectbox("게이트", ["m2_targets", "m5_interpretation"])
    approver = st.text_input("승인자")
    comment = st.text_area("비고")
    if st.button("승인 기록", disabled=not approver):
        res = run_cli("m6_registry", "approve", "--protocol", str(choice), "--run-id", run_id,
                      "--gate", gate, "--approver", approver, "--comment", comment or "")
        (st.success if res.returncode == 0 else st.error)((res.stdout + res.stderr)[-2000:])

    if LAY.db.exists():
        with db.connect(LAY.db, init=False) as conn:
            rows = db.fetch(conn, "SELECT * FROM gate_approvals WHERE run_id = ?", (run_id,))
        st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True)

# ------------------------------------------------------------------ 이력
with tab_history:
    st.subheader("실행 레지스트리")
    if LAY.db.exists():
        with db.connect(LAY.db, init=False) as conn:
            runs = db.fetch(
                conn,
                "SELECT run_id, project_id, status, created_at, protocol_sha, code_commit, "
                "env_lock, inputs_sha FROM runs ORDER BY created_at DESC LIMIT 100",
            )
        st.dataframe(pd.DataFrame([dict(r) for r in runs]), use_container_width=True)
        st.caption("반년 뒤 '그때 그 숫자 어떻게 나왔나'에 답하는 화면이다.")
    else:
        st.caption("platform.db 없음")
