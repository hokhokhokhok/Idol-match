# GLP-1 × 뷰티 데일리 리서치 레이더

매일 아침 GLP-1 × 피부·두피 관련 논문, 프리프린트, 임상시험을 자동으로 모아 우리 실험과의 관련도 순으로 정리하고,
HTML 대시보드와 Top 5 메일 브리핑을 만든다. (1단계 MVP: PubMed + bioRxiv/medRxiv + ClinicalTrials.gov)

```
[매일 06:30 KST, GitHub Actions]
 수집 (collectors/)  →  정제: 축 필터·제외 규칙·중복 제거 (pipeline/filter.py, dedupe.py)
 → AI 요약·조건 추출 (pipeline/summarize.py, Claude API, 초록·메타데이터만 입력)
 → 점수 (pipeline/score.py, config/weights.json) → data/YYYY-MM-DD.json
 → Pages 대시보드 갱신 → 07:00 KST Top 5 메일
```

## 빠른 시작 (로컬)

```bash
cd glp1-radar
pip install -r requirements.txt

# 1) 네트워크·API 키 없이 샘플로 전체 흐름 확인
python run.py --date today --fixtures tests/fixtures --data-dir /tmp/radar-sample --mail-preview /tmp/radar-mail.html

# 2) 실제 수집 (API 키가 없으면 AI 요약 없이 규칙 기반 점수만 계산)
export ANTHROPIC_API_KEY=...      # Claude API
export NCBI_API_KEY=...           # 선택: PubMed 속도 제한 완화 (3→10 req/s)
python run.py --date today

# 3) 대시보드 보기
python -m http.server 8000        # glp1-radar 폴더에서 실행
# 브라우저에서 http://localhost:8000/web/
```

주요 옵션

| 옵션 | 설명 |
|---|---|
| `--date today\|yesterday\|YYYY-MM-DD` | 대상일 (KST). 수집 구간은 대상일 − `lookback_days` ~ 대상일 |
| `--no-ai` | Claude API 호출 없이 규칙 기반 점수만 |
| `--sources pubmed,biorxiv,ctgov` | 소스 선택 |
| `--mail` / `--mail-only` | 실행 후 메일 발송 / 저장된 결과로 메일만 |
| `--mail-preview FILE` | 메일을 보내지 않고 HTML만 저장 |
| `--fixtures DIR` | 네트워크 대신 `DIR/<source>.json` 사용 (시험용, 결과에 "샘플" 표시) |
| `--data-dir DIR` | 결과 저장 폴더 (기본 `data/`) |

테스트: `python -m pytest -q tests`

## 설정 파일 (코드 수정 없이 편집)

- **`config/keywords.json`** — 모니터링 범위
  - `groups`: 키워드 묶음. 끝에 `*`가 붙으면 접두어 매칭(`fibroblast*` → fibroblasts)
  - `axes`: 축 A~F. `all_of`는 묶음끼리 AND(묶음 안은 OR), `any_alone`은 단독 매칭. PubMed 검색식도 여기서 자동 생성된다
  - `exclude`: 당뇨·심혈관 엔드포인트만 있고 피부·모발·지방조직 언급이 없으면 제외
  - `model_tags`, `marker_groups`, `drugs`: 실험 모델·마커·약물 자동 태그
  - `ctgov.query_term`: ClinicalTrials.gov 검색식
- **`config/weights.json`** — 관련도 점수 배점 (축 30 / 모델 20 / 마커 20 / 근거 15 / 신규성 15), 브리핑 기준(60점), Top N
- **`config/settings.json`** — 시간대, 수집 구간(`lookback_days`), 과거 중복 확인 기간, AI 모델·effort·하루 최대 요약 건수, `research_context`(AI가 시사점을 쓸 때 참고하는 연구 설명)

### 점수 계산

| 항목 | 배점 | 계산 |
|---|---|---|
| 연구 축 | 30 | AI가 고른 축(없으면 규칙 매칭 축 중 최고점)의 배점 |
| 실험 모델 | 20 | 섬유아세포·오가노이드·피부조직 20, 사람 15, 동물 10 (규칙 태그 ∪ AI 판단 중 최고) |
| 마커 | 20 | COL 7, MMP 5, SIRT1 4, 노화·SASP 4, 탄력 4, 지방생성 4, HA 3, 에너지대사 3 합산 (상한 20) |
| 근거 수준 | 15 | 피어리뷰 15 > 리뷰 11 > 프리프린트 10 > 임상 등록 9 > 학회 초록 6 > 뉴스 4 |
| 신규성·사업성 | 15 | AI 판단 0~15 (AI 없으면 5) |
| AI 관련도 반영 | — | AI 요약이 있으면 최종 = 규칙 점수×0.6 + AI 종합 관련도×0.4, 관련도 40 미만은 Top 5 제외 |
| 핵심 질문 가산 | +10 | GLP-1 vs 다른 감량 직접 비교 +6, 체중 독립 효과 +4 (총점 상한 100) |

AI 호출은 규칙 점수 상위 `max_items_per_day`(기본 40)건만 한다. AI의 종합 판단은 `ai_relevance`로 따로 저장한다.

## 데이터 형식

`data/YYYY-MM-DD.json` 항목 예:

```json
{
  "id": "pmid:12345678", "source": "pubmed", "type": "paper", "evidence": "peer_reviewed",
  "title": "...", "url": "https://pubmed.ncbi.nlm.nih.gov/12345678/", "doi": "...", "journal": "...",
  "axis": "A", "axes_matched": ["A", "D"], "models": ["cell"], "marker_groups": ["COL", "MMP"], "drugs": ["liraglutide"],
  "score": 82, "score_breakdown": {"axis": 30, "model": 20, "marker": 12, "evidence": 15, "novelty": 5},
  "summary_ko": "한 줄 요약", "key_findings": ["...", "..."], "implication": "시사점 1줄",
  "conditions": {"model": "", "cell_line": "", "drug_dose": "", "duration": "", "media": "glucose mM / FBS %", "markers": []},
  "basis": "abstract_only"
}
```

저작권: 초록 원문과 본문은 저장하지 않는다. 제목·링크·메타데이터와 초록 기반 요약만 저장한다.
초록에 조건이 없으면 `"명시 없음"`으로 채운다. AI 요약이 없는 항목은 `basis: "rule_only"`.

## GitHub Actions + Pages 설정

워크플로: `.github/workflows/glp1-radar-daily.yml` (매일 21:30 UTC = 06:30 KST)

1. 이 브랜치를 `main`에 병합한다 (예약 실행은 기본 브랜치에서만 동작).
2. **Settings → Secrets and variables → Actions**
   - Secrets: `ANTHROPIC_API_KEY`(필수), `NCBI_API_KEY`·`NCBI_EMAIL`(선택),
     `SMTP_HOST`, `SMTP_PORT`(기본 587, 465면 SSL), `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `MAIL_TO`(쉼표로 여러 명)
   - Variables: `GLP1_RADAR_DASHBOARD_URL` = `https://hokhokhokhok.github.io/Idol-match/glp1-radar/web/`
3. **Actions → GLP-1 radar daily → Run workflow**로 한 번 수동 실행해 확인한다 (`mail` 체크 시 메일도 발송).

흐름: 수집 → `glp1-radar/data/` 커밋 → `pages.yml` 재배포 요청 → 07:00 KST까지 대기 → Top 5 메일.
대시보드 경로: `/Idol-match/glp1-radar/web/`

## 대시보드 (web/)

단일 `index.html` + 바닐라 JS (외부 라이브러리 없음). `data/index.json`과 날짜별 JSON을 읽어 렌더한다. 모바일 1단, 라이트/다크 테마, 인쇄·PDF 레이아웃.

**GLP-1 중심 구성**: 항목마다 `glp1`(약물 태그가 있거나 제목·초록에 GLP-1·인크레틴·약물명이 나오면 true)을 저장한다. 메인 화면(브리핑·근거 지도·실험 조건·연구 그룹·소재 워치·트렌드)과 메일 Top 5는 `glp1=true`만 쓰고, 나머지(감량 수술 비교군·피부 노화·ECM·경쟁 소재)는 '배경 문헌' 탭에 간단 목록으로 모은다. 기본 기간은 30일.

| 화면 | 내용 |
|---|---|
| GLP-1 브리핑 | 약물별 칩(세마글루타이드·티르제파타이드…)으로 거르는 상단 요약, KPI, GLP-1 Top 5, 축별 탭, 필터(소스·설계·모델·약물·마커·직접 비교·체중 독립·안 읽음), 정렬, CSV 내보내기, 리포트 인쇄 |
| 배경 문헌 | GLP-1 비관련 항목을 분류(감량·수술 비교군 / 피부 노화·ECM / 기타)별 접이식 목록으로 — 한 줄 요약, 펼치면 한글 초록 요약·시사점 |
| 근거 지도 | 핵심 질문(GLP-1 감량 vs 다른 감량)에 대한 직접 비교 연구를 방향(GLP-1 불리·비슷·유리·불명)별로 집계 + 체중 독립 효과 근거 표 |
| 실험 조건 | 모델·세포주 / 약물·농도 / 처리 시간 / 배지 / 감량 크기 / 마커 / 측정법 / 공여자, CSV 내보내기 |
| 연구 그룹 | 책임저자(마지막 저자)·기관·국가·기업/임상 스폰서별 집계, 관심 그룹 고정(☆), 90·180일로 반복 연구 그룹 확인 |
| 소재 워치 | 기간 내 시험된 성분·소재 빈도 순위와 관련 논문, 약물별 언급 |
| 트렌드 | 최근 30일 축별 누적 막대(마우스 오버 툴팁, 표 보기), 요약 KPI |
| 방법론 | 소스·축·배점·판정 기준·한계 (점수 근거 공개) |

카드: 한 줄 요약, **초록 한글 요약(3~5문장)**, 핵심 결과, 시사점, 비교 결과와 방향, **다음 실험 제안**, 시험 성분 칩, 점수 구성 막대, 실험 조건, 메모.
별표·숨김·메모·읽음은 localStorage(try/catch)에 저장하고 "피드백 JSON 내보내기"로 월 1회 가중치 보정에 쓴다.

### API 키 없이 돌린 날을 나중에 보강하기

```bash
python scripts/annotate.py export --since 2026-09-01 --out todo.jsonl     # 핵심 항목 + 초록(다시 받아옴)
# todo.jsonl을 보고 {id: {summarize.OUTPUT_SCHEMA 형식}} JSON 작성 (사람 또는 다른 Claude 세션)
python scripts/annotate.py apply --annotations done.json --label "Claude (수동 보강)"
```

점수·축·근거 판정을 다시 계산하고 index.json을 갱신한다. 초록 원문은 내보내기 파일에만 담기고 data/에는 저장되지 않는다.

### 파일 하나짜리 HTML 리포트 (메일 첨부·공유용)

```bash
python scripts/build_standalone.py --out radar-report.html            # data/ 전체
python scripts/build_standalone.py --days 30 --out radar-30d.html     # 최근 30회만
```

CSS·JS·데이터를 모두 넣은 HTML 한 파일(30일치 약 300KB)이 나온다. 서버 없이 더블클릭으로 열리고 외부 요청이 없다.
별표·메모는 받는 사람 브라우저에 따로 저장된다.

### 데모 데이터 (영업 시연용)

```bash
python scripts/make_demo.py --out /tmp/radar-demo/data --days 30
cp -r web /tmp/radar-demo/web && cd /tmp/radar-demo && python -m http.server 8000
# http://localhost:8000/web/  — 모든 항목이 [SAMPLE]로 표시되고 "샘플 데이터" 배너가 뜬다
```

### 화이트라벨

`config/settings.json`의 `branding`(제품명·고객사명·태그라인·연락처)을 바꾸면 다음 실행부터 대시보드 상단·푸터·문서 제목에 반영된다.
고객사별로 `keywords.json`·`research_context`·`weights.json`을 따로 두고 저장소(또는 폴더)를 나눠 배포한다.

### AI가 추가로 뽑는 필드 (전문가 검토 반영)

`study_design`(RCT·관찰·약물감시·in vitro…), `weight_independent`(체중과 분리된 약물 효과인가), `head_to_head` + `comparison`(GLP-1 vs 다른 감량 방식, 결과 방향),
`conditions.weight_loss`(감량 크기·속도), `conditions.readouts`(측정법), `conditions.donor`, `actives`(시험 성분), `next_experiment`(후속 실험 제안).
직접 비교 +6점, 체중 독립 +4점 가산(`weights.json`의 `bonus`). 검토 내용은 [`docs/expert-review.md`](docs/expert-review.md).

## 보안 메모

- **이 저장소(hokhokhokhok/Idol-match)는 공개 저장소다.** `config/`, `data/`, Pages 대시보드가 모두 공개되므로
  `research_context`와 키워드에는 공개 수준 정보만 넣는다. 내부 소재명·코드·미공개 결과는 넣지 않는다.
  사내 공유 승인(2단계 게이트) 전에 비공개 저장소나 사내 서버로 옮기는 것을 권장한다.
- 대시보드에는 `noindex`를 걸어 두었지만 URL을 아는 사람은 누구나 볼 수 있다.
- API 키·SMTP 정보는 GitHub Secrets에만 둔다.

## 다음 단계 (로드맵)

- 2단계: 특허(Google Patents·KIPRIS·PATENTSCOPE), 제품·뉴스 RSS, 검색 트렌드, Europe PMC·OpenAlex(인용 수) 수집기
- 3단계: 피드백 JSON → `weights.json` 월간 자동 보정 스크립트, 사내 서버 이전
