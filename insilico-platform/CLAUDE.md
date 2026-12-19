# CLAUDE.md — 인실리코 스크리닝 플랫폼 작업 규약

이 파일은 이 디렉터리에서 작업하는 모든 세션이 따르는 규약이다. 새 기능보다 이 규약이 우선한다.

## 금지사항 (코드로도 막혀 있다)

1. **원본은 절대 덮어쓰지 않는다.** `data/compounds/raw/`, `data/targets/*/raw.pdb` 에 쓰는 코드는
   `common.paths.write_guard` 가 `ImmutableWriteError` 로 막는다. 전처리 결과는 항상 새 경로에 쓴다.
2. **모든 결과는 `runs/<run_id>/` 아래에만 쓴다.** 예외는 `data/targets/<PDB>/` 의 파생 산출물
   (`receptor.pdbqt`, `box.json`, `redock_report.json`)뿐이며, 이것도 원본 `raw.pdb` 는 건드리지 않는다.
3. **모든 DB 행은 `run_id` 를 가진다.** 두 번째 실행이 첫 번째를 덮는 사고는 이 컬럼 하나로 막는다.
4. **난수 seed 를 코드에 숨기지 않는다.** seed 는 전부 `protocol.yaml` 에서 온다. `embed_seed: 0` 은
   스키마가 거부한다(RDKit 에서 비결정적).
5. **조용한 대체 경로 금지.** 필요한 도구가 없으면 다른 도구로 몰래 바꿔 돌리지 말고
   `MissingDependency` / `EngineUnavailable` 로 멈추거나, 최소한 경고를 결과 파일에 남긴다.
   예: Dimorphite-DL 이 없으면 "pH 보정을 건너뛰었다"고 로그와 보고서에 남는다.
6. **규칙 필터는 탈락이 아니라 플래그다.** PAINS·Lipinski 등에 걸린 화합물을 조용히 드롭하지 않는다.
   전신 약물 기준으로 제외된 항목이 국소 제형에서는 유망한 경우가 많다.
7. **사내 미출원 물질의 구조를 외부 API 로 보내지 않는다.** `admet.allow_external_upload` 가
   `false` 면(기본값) 외부 예측 서비스 호출 코드를 추가하지 않는다.

## 디렉터리 규약

```
protocol/            설정 파일 (Git 추적, 변경 이력이 보고서 각주가 된다)
data/compounds/raw/  원본 CSV — 불변
data/compounds/prepared/<run_id>/  전처리된 리간드 구조
data/targets/<PDB>/  raw.pdb(불변) + receptor.pdbqt + box.json + redock_report.json
data/decoys/<PDB>/   디코이 및 affinities.json (정규화 기준선)
runs/<run_id>/       docking/ results/ figures/ report/ logs/
src/m1_protocol … m6_registry   모듈별 CLI (argparse 서브커맨드)
src/common/          스키마·경로·DB·추적성 — 모든 모듈이 공유
workflow/Snakefile   오케스트레이션
app/streamlit_app.py UI (제출·조회 전용, 연산 금지)
platform.db          SQLite 실행 레지스트리
```

경로는 **반드시 `common.paths.Layout` 을 통해서** 만든다. 문자열로 경로를 조립하지 않는다.

## 명명 규약

- `run_id` = `<프로젝트ID>_<YYYYMMDD>_<설정해시8>` — `common.provenance.make_run_id` 로만 만든다.
- `cmpd_id` = 파일명 안전 문자로 정규화한 ID. **원본 ID 는 `source_id` 에 그대로 보존**한다.
- 제외 사유 코드(`ligprep.PARSE_FAILED` 등)는 보고서 집계 키다. **문자열을 바꾸지 말 것.**
- 모듈 로거 이름은 `m1` … `m6`, 하위는 `m3.ligprep` 처럼 점으로 잇는다.

## 모듈 경계

각 모듈은 **앞 모듈이 남긴 산출물만** 입력으로 받는다. 모듈 간 파이썬 객체를 직접 주고받지 않는다
(예외: `m3_structure.redock` 이 `m4_screen.engine` 을 쓰는 것 — 같은 엔진을 써야 검증이 성립하므로).
어느 단계에서 멈춰도 그 지점부터 재실행할 수 있어야 한다.

## 리뷰 게이트는 두 곳뿐

`m2_targets`(핵심 타겟 확정)와 `m5_interpretation`(최종 해석). 나머지는 끊김 없이 돈다.
게이트 승인은 `m6_registry approve` 로 기록되고 보고서에 승인자·시각이 그대로 인쇄된다.
**코드가 게이트를 자동 통과시키면 안 된다.**

## 과학적 기본값은 사용자가 지정한다

pH, RMSD 판정 기준, exhaustiveness, 가중치는 전부 `protocol.yaml` 에 있다. 모델이 임의로 고르지 않는다.
새 파라미터가 필요하면 **먼저 `common/schema.py` 에 추가하고 테스트를 쓴 뒤** 코드에서 쓴다.

## 작업 방식

- 모듈 하나씩, 입력·출력 형식을 먼저 확정하고 구현한다.
- **테스트를 항상 같이 쓴다.** 외부 도구(smina, PDBFixer, obabel)가 없는 환경에서도
  `make test` 전체가 통과해야 한다. 외부 도구가 필요한 테스트는 `pytest.importorskip` 또는
  `shutil.which` 로 건너뛰게 한다.
- 실제 데이터 3~5건으로 돌려본 뒤 다음으로 넘어간다. 실행 없이 코드만 늘리지 않는다.
- 새 규약이 생기면 이 파일에 누적한다.

## 현재 구현 상태 (솔직하게)

| 모듈 | 상태 |
| --- | --- |
| 1 프로토콜 | 완료 — 스키마 검증, run_id, 레지스트리 등록 |
| 2 Pathway | **부분** — 타겟 스코어링·PMID 검증만. 문헌 자동수집·경로 병합 미구현(스프린트 3) |
| 3 구조 | **부분** — 화합물 준비·박스 계산 완료. 단백질 준비·redock 은 PDBFixer/smina 설치 필요 |
| 4 스크리닝 | **부분** — 물성·약물성·경피흡수 완료. 도킹은 smina 설치 필요 |
| 5 리포트 | 완료 — 정규화·LE·우선순위·Markdown 보고서 |
| 6 레지스트리 | 완료 — runs/show/sync/approve/doctor |

미구현을 "곧 됨"으로 적지 않는다. CLI 는 미구현 기능을 호출하면 그 사실과 대안을 출력한다.
