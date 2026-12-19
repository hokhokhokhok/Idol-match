# 인실리코 스크리닝·ADMET 통합 플랫폼

5개 타겟 단백질 × 150개 화합물 규모의 Molecular Docking + ADMET 분석을, 1회성 외주 용역이 아니라
**반복 실행 가능한 사내 파이프라인**으로 돌리기 위한 플랫폼. 기획안의 6단계를 6개 모듈로 구현한다.

```
m1 프로토콜 → m2 Pathway·타겟 ★ → m3 구조 준비·검증 → m4 ADMET·도킹 → m5 통합 해석 ★ → m6 레지스트리
                                                                    ★ = 사람 승인 게이트
```

## 30분 안에 끝까지 돌려보기

도킹 엔진이 없어도 예제 프로젝트는 완주한다(물성·약물성 경로).

```bash
cd insilico-platform
pip install -e .                       # 또는 conda env create -f environment.yml
export PYTHONPATH=src
make doctor                            # 무엇이 없어서 어느 단계가 막히는지 확인
make test                              # 68개 테스트, 외부 도구 없이 통과해야 한다
make example                           # 타겟 1 × 화합물 21종 → 보고서까지
```

`make example` 이 만드는 것:

```
runs/<run_id>/results/ligand_qc.csv              전건 판정 (통과·제외 사유)
runs/<run_id>/results/ligand_prep_summary.json   제외 사유별 집계
runs/<run_id>/results/admet.csv                  물성·약물성·경피흡수 지표
runs/<run_id>/results/ranking.csv                종합 우선순위
runs/<run_id>/report/<run_id>_report.md           보고서 (pandoc 으로 docx/PDF)
platform.db                                      실행 레지스트리
```

## 모듈별 CLI

```bash
# 1. 설정
python -m m1_protocol validate --protocol protocol/SCALP-AR-2027-01.yaml
python -m m1_protocol init-run --protocol protocol/SCALP-AR-2027-01.yaml

# 2. 타겟 선정 (리뷰 게이트)
python -m m2_pathway score-targets --candidates data/compounds/raw/example_candidates.csv
python -m m2_pathway verify-pmids  --evidence pathway_evidence.csv   # PMID 실재 확인
python -m m6_registry approve --protocol P.yaml --gate m2_targets --approver 홍길동

# 3. 구조·화합물 준비
python -m m3_structure fetch-pdb        --protocol P.yaml
python -m m3_structure box              --protocol P.yaml
python -m m3_structure prepare-receptor --protocol P.yaml --pdb 2AM9   # PDBFixer 필요
python -m m3_structure redock           --protocol P.yaml --pdb 2AM9   # smina 필요
python -m m3_structure prepare-ligands  --protocol P.yaml

# 4. 스크리닝
python -m m4_screen profile --protocol P.yaml           # 엔진 불필요
python -m m4_screen dock    --protocol P.yaml --jobs 16 # smina 필요
python -m m4_screen qc      --protocol P.yaml

# 5. 해석·보고서
python -m m5_report score  --protocol P.yaml
python -m m5_report report --protocol P.yaml

# 6. 레지스트리
python -m m6_registry runs
python -m m6_registry show --run-id SCALP-AR-2027-01_20271201_a1b2c3d4
python -m m6_registry doctor
```

전체 실행은 Snakemake 가 맡는다. 750개 도킹 잡은 밤새 돌아야 하므로 브라우저에 묶으면 안 된다.

```bash
PYTHONPATH=src snakemake -s workflow/Snakefile --cores 16 \
  --config protocol=protocol/SCALP-AR-2027-01.yaml
PYTHONPATH=src streamlit run app/streamlit_app.py     # 제출·조회용 UI
```

## 설계에서 양보하지 않는 것

- **재현성** — seed 는 전부 `protocol.yaml` 에서 온다. 같은 설정이면 같은 3D 좌표·같은 점수가 나온다.
  `run_id` 에 설정 해시가 들어가므로 설정을 바꾸면 run 이 갈린다.
- **추적성** — 모든 실행은 `runs` 테이블에 `protocol_sha` / `code_commit` / `env_lock` / `inputs_sha`
  네 해시와 함께 남고, 보고서 첫 표에 그대로 인쇄된다.
- **검증 없는 숫자 금지** — redock RMSD > 3.0 Å 인 타겟은 `verified=0` 이 되고, 그 타겟의 점수는
  순위 계산에서 빠진다(`--allow-unverified` 로만 강제 가능). 보고서에 "구조 미검증"으로 표기된다.
- **타겟 간 점수를 그냥 더하지 않는다** — 타겟별 z-score(가능하면 디코이 분포 기준)로 정규화한 뒤,
  리간드 효율(LE)을 함께 계산하고, 그 다음에야 합산한다.
- **한계를 숨기지 않는다** — 도킹 결과가 없으면 보고서가 "affinity 항은 0"이라고 말하고,
  전용 ADMET 예측기가 없으면 대리 점수를 `low_confidence` 로 보고한다.
- **원본 불변** — `raw.pdb` 와 원본 CSV 에 쓰려는 시도는 코드 레벨에서 예외로 막힌다.

## 화장품·두피 소재에 맞춘 부분

일반 인실리코 용역은 전신 약물 기준 ADMET 만 돌리고 끝나는 경우가 많다. 국소 제형에서는
경구 생체이용률보다 **각질층 투과성과 감작성**이 의사결정을 가른다.

- 경피흡수 계수 log Kp 를 Potts-Guy 식으로 직접 계산하고, 회귀식 적용범위
  (MW < 500, −1 ≤ logP ≤ 5) 밖이면 `logkp_out_of_domain` 플래그를 붙인다.
- 약물성 점수는 QED 를 주축으로 하되 각질층 투과에 유리한 구간(MW 150–500, logP 1–3.5)에 가점한다.
- 혼합물·추출물·폴리머는 `non_dockable` 로 분류해 건수를 보고서에 명시한다.
  예제 21종 중 5종이 여기서 걸린다 — 150종 중 실제 도킹 가능 건수는 처음부터 세어둬야 한다.

## 아직 안 되는 것

| 기능 | 필요한 것 |
| --- | --- |
| 단백질 준비 (`prepare-receptor`) | `conda install -c conda-forge pdbfixer openmm propka openbabel` |
| 도킹·redock | `conda install -c conda-forge smina` |
| pH 7.4 이온화 보정 | `pip install dimorphite-dl` (없으면 건너뛰고 로그·보고서에 명시) |
| 리간드 PDBQT | `pip install meeko` (없으면 SDF 로 출력) |
| 문헌 자동수집·경로 병합 (모듈 2) | 미구현 — 스프린트 3. 타겟은 CSV 로 직접 정리해 스코어링 |
| 외부 ADMET 예측기 연결 | 라이선스·구조 외부전송 정책 확정 후 (기획안 9.2) |

`make doctor` 가 위 표를 현재 환경 기준으로 출력한다.

## 착수 전에 정리할 것 (기술보다 이쪽이 프로젝트를 멈춘다)

1. **KEGG** — 학술용 무료, 기업 사용은 유료. Reactome·WikiPathways 로 대체하는 설계가 안전하다.
2. **ADMET 예측 서비스** — 대량 배치 호출·상업 이용 조항, 그리고 구조를 외부로 보내는 문제.
   로컬 설치 가능한 모델(ADMET-AI, DeepPurpose 계열)을 사내에 올리는 쪽을 권한다.
3. **화합물 구조 외부 전송** — 특허 출원 전 물질의 SMILES 를 외부 API 에 보내면 공지 위험 논쟁이
   생길 수 있다. 사내 특허 담당과 기준을 먼저 합의한다.
