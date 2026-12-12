# 화장품 전성분 효능 가중치 DB + 선별 화면

화장품 성분마다 8개 효능(미백·주름·장벽·항노화·항염·항산화·두피탈모·보습)의 PubMed 근거를 자동으로 모아 점수를 매깁니다. 브라우저 화면에서 원하는 효능을 골라 후보 성분을 순위로 뽑습니다.

> **주의:** 점수는 “효능 키워드와 같은 논문에 함께 나온 정도”입니다. 효능을 입증하지 않습니다. 실험 후보를 고르는 용도로만 쓰세요.

## 실행 (명령 하나)

```bash
cd cosmetic-efficacy
python run_all.py --pilot     # 파일럿: 성분 200개 × 효능 5개 (약 15~20분)
python run_all.py             # 전체 성분 × 8개 효능 + 오토파지 3축 (내장 561종 기준, 키 없이 약 1시간 30분)
python run_all.py --skip-fetch --focus   # 수집 없이 다시 계산하고 오토파지 소재 탐색 화면 열기
```

- 필요한 패키지(biopython, pandas 등)가 없으면 자동으로 설치합니다.
- 처음 실행할 때 `config.yaml`을 자동으로 만듭니다. 이때 **“NCBI API 키가 있으면 붙여넣고, 없으면 엔터”**를 한 번만 묻습니다.
  - 키가 없으면 초당 3회, 있으면 초당 10회로 요청합니다. 키는 NCBI 계정 설정(Account → API Key Management)에서 무료로 발급받을 수 있습니다.
- 진행률(%)과 남은 예상 시간을 보여 줍니다. **중간에 꺼도(Ctrl+C, 창 닫기) 다시 실행하면 멈춘 곳부터 이어서** 수집합니다.
- 끝나면 `web/index.html`이 자동으로 열립니다. 이 파일은 나중에 더블클릭으로 다시 열어도 됩니다(서버 필요 없음).

| 옵션 | 동작 |
|---|---|
| `--pilot` | 성분 200개(고시 원료 먼저) × 미백·주름·장벽·항염·항산화 |
| `--skip-fetch` | 수집 없이 점수 계산·내보내기만 (가중치나 mech/cosing 키워드를 바꿨을 때, 몇 초) |
| `--no-open` | 끝나고 브라우저를 열지 않음 |
| `--focus` | 끝나고 `web/autophagy.html`(오토파지·멜라노파지 소재 탐색)을 엶 |

## 데이터 넣기 (`data/raw/`)

파일을 폴더에 넣기만 하면 종류를 자동으로 판별합니다. 파일 이름은 상관없습니다(고시 목록만 이름에 `고시` 또는 `notified`가 들어가야 함).

| 파일 | 필요한 열(이름이 비슷하면 자동 인식) |
|---|---|
| 국내 화장품 성분사전 (xlsx/csv) | 성분명(국문) · 영문명/INCI · CAS |
| EU CosIng 내보내기 (csv/xlsx) | INCI name · CAS No · Function · Restriction (위쪽 안내문 줄은 자동으로 건너뜀) |
| `notified_ingredients.csv` (식약처 기능성 고시 원료) | 성분명 · INCI · 효능 · 고시함량 — **수작업 초안이 들어 있으니 최신 고시와 대조하세요** |

성분사전이 없으면 내장 목록 `seed_ingredients.csv`(561종 = 기본 522 + 오토파지 추가 39, `origin` 열로 구분)를 씁니다. 여기에 0단계 화장품 단일 성분 라이브러리 중 기존 성분과 이름·CAS·동의어가 겹치지 않는 약 2,600종이 `origin=library`로 더해집니다. 라이브러리 성분은 시간을 줄이려고 오토파지 3축 + 미백·항노화만 수집하며(`02_fetch_pubmed.py --full-library`면 전체 효능), 기본 선별기(`index.html`)에는 나오지 않고 오토파지 화면에서만 보입니다. 미백·주름 활성 성분, 식물 추출물·오일(학명 검색), 펩타이드, 비타민 유도체, 폴리페놀·트리테르펜, 아미노산, 세라마이드, 두피·탈모, 장수 관련(NMN·NR·우로리틴 A 등), 자외선 차단제, 보존제·향료 알레르겐, 대조군용 제형 성분이 들어 있습니다. seed의 CosIng 기능·사용제한 값은 예시라서, CosIng 파일을 넣으면 그 값으로 덮어씁니다.

**성분사전 데이터는 사내 연구용입니다.** 이 저장소는 공개 저장소이므로 `data/raw/`의 원본, DB, 결과 파일, `config.yaml`(API 키)은 `.gitignore`로 커밋에서 빠집니다.

## 처리 단계

| 단계 | 파일 | 하는 일 |
|---|---|---|
| 0 | `src/00_fetch_library.py` | 화장품 단일 성분 라이브러리를 PubChem에서 받습니다: EU 화장품 성분 인벤토리(EUCOSMETICS, CosIng의 전신, CC-BY 4.0)와 미국 CIR 안전성 평가 성분 중 구조가 정해진 화합물. 단일 유기 저분자(분자식에 C·H, 혼합물 아님, 분자량 60~1500)이면서 검색 가능한 이름인 것만 남겨 `data/raw/library_eucosmetics.csv`로 저장합니다(한 번만, `--refresh`로 갱신). |
| 1 | `src/01_build_master.py` | 성분사전 + CosIng + 고시 원료를 정규화 INCI → CAS 순으로 병합해 `ingredients` 테이블을 만듭니다. PubChem에서 CAS(없으면 INCI)로 동의어를 최대 10개 가져옵니다. 제품명·코드형 동의어는 걸러 냅니다(예: “Whitening serum”, “UNII-…”). 추출물은 학명·일반명으로 검색합니다(`Glycyrrhiza Glabra (Licorice) Root Extract` → `Glycyrrhiza glabra`, `licorice`). `data/exclude.txt`의 일반어 성분(water, alcohol, parfum, CI 색소 등)은 검색에서 뺍니다. |
| 2 | `src/02_fetch_pubmed.py` | 성분 × 효능마다 `(성분명[tiab] OR 동의어[tiab]…) AND (core 키워드…) AND (피부 필터)`로 ESearch를 돌립니다. 건수와 PMID 최대 200개(usehistory=y)를 받고, 처음 보는 PMID만 EFetch(XML)로 받아 연도·PublicationType·MeSH·제목·초록을 저장합니다. 성분명+피부필터 결과가 0건인 성분은 효능별 검색을 생략합니다. |
| 2b | `src/05_focus_discovery.py` | 오토파지 3축 검색식만으로(성분명 없이) 피부·멜라노사이트 논문을 축별 최대 4,000편 받아 MeSH 화학물질 목록을 셉니다. 단백질·효소·실험 시약·항암제를 거르고, DB에 없는 물질을 `data/focus_candidates.csv`와 화면 05 탭에 보여 줍니다. |
| 3 | `src/03_score.py` | V/E/R/M/G와 종합 점수, 발굴 점수를 계산합니다. 결과는 `data/report.txt`(효능별 상위 15 + 고시 원료 검증)와 `data/scores_table.csv`로 저장합니다. |
| 4 | `src/04_export_json.py` | `web/scores.json`과 `web/scores.js`를 만듭니다. 브라우저는 파일로 연 페이지에서 JSON을 직접 읽지 못하므로, 화면은 `scores.js`를 불러옵니다. |

DB(`data/ingredients.db`) 테이블: `ingredients`, `synonyms`, `hits`(ingredient_id, effect, count, recent_count, pmids, query), `papers`(PMID 중복 없음), `scores`, `pubchem_done`.

### 체크포인트 동작
- `hits`에는 조합별 **검색식 원문**이 저장됩니다. 다시 실행하면 검색식이 같은 조합은 건너뜁니다.
- `keywords.json`의 core나 동의어가 바뀌면 검색식이 달라집니다. 그런 조합만 다시 수집합니다.
- 실패한 요청은 지수 백오프로 최대 5번 재시도합니다. 그래도 실패하면 `data/fetch_errors.log`에 남기고 다음 실행 때 다시 시도합니다.

## 점수 정의

성분 i, 효능 c마다 각 요소를 0~1로 맞춥니다(G만 −0.5~1).

| 요소 | 정의 |
|---|---|
| **V** 문헌량 | log(1+count)를 효능 c 안에서 min-max 정규화 |
| **E** 근거수준 | 수집 논문 근거점수 평균 ÷ 5. RCT·Clinical Trial(·Meta-Analysis) 5 → Review 1 → 초록에 human skin/volunteers/ex vivo 등 4 → MeSH Animals·mice·rats 3 → 세포·분류불가 2 (앞 조건 우선) |
| **R** 최신성 | 최근 5년(올해 포함) 논문 비율. count>200이면 연도 제한 검색으로 정확한 건수를 따로 구함 |
| **M** 기전적합 | 제목·초록·MeSH에 mech 키워드가 1개 이상 나온 논문 비율 (SOD·Wnt 같은 짧은 약어는 대소문자 구분) |
| **T** 주제집중 | 제목에 성분명(INCI·동의어)이 나오는 논문 비율. 성분을 직접 다룬 논문과 지나가듯 언급한 논문을 구분합니다 |
| **G** 규제 | 고시 원료 + 효능 일치 1.0 → 사용제한 원료 −0.5 → CosIng Function 일치 0.5 → 해당 없음 0 (앞 조건 우선) |

- **소표본 보정:** E·R·M·T는 논문 수가 적을수록 그 효능의 평균값 쪽으로 당깁니다: x′ = (n·x + 5·평균) / (n + 5). 논문 3~6편짜리 성분이 비율이 우연히 높아 상위로 튀는 문제를 막습니다.
- **종합 점수** S = 100 × (0.25V + 0.30E + 0.15R + 0.15M + 0.10T + 0.15G) ÷ 가중치 합. 가중치는 `config.yaml`에 있고, 화면 슬라이더로 즉시 바꿀 수 있습니다.
- **발굴 점수** D = 100 × (0.5R + 0.5M) × (1 − V). 덜 알려졌지만 최근 연구와 기전 근거가 있는 성분일수록 높습니다.
- count < 3이면 점수 대신 **근거부족**으로 표시합니다.

스펙에서 해석을 정한 부분:
- Meta-Analysis는 5점으로 처리했습니다.
- `Clinical Study`·`Observational Study`이면서 MeSH `Humans`인 논문도 인체 근거(4점)로 봅니다.
- 대표 논문은 제목에 성분명이 있는 논문 → 근거수준 → 최신 순으로 고릅니다.
- Review 판정을 인체 판정보다 먼저 적용합니다. 초록에 “human skin”이 나오는 리뷰도 1점입니다.
- G는 우선순위 순서로 정합니다. 그래서 고시 원료가 EU에서 사용제한이어도(예: 알부틴, 레티놀) 고시 효능에서는 1.0입니다.

## 화면 (`web/index.html`)

- **랭킹**
  - 효능 칩을 여러 개 고르고 효능별 중요도(0~3)를 정합니다.
  - V/E/R/M/G 가중치 슬라이더를 움직이면 바로 다시 정렬됩니다.
  - 필터: 고시 원료만, 사용제한 제외, 최근 5년 논문 있음, RCT·인체 근거 있음, 최소 논문 수.
  - 모드: 합산 점수, 또는 선택한 효능이 **모두 N점 이상**(AND).
  - 표: 국문명, INCI, 종합, 효능별 미니 막대, 논문 수, 규제 배지, 발굴 점수. 열 머리를 눌러 정렬하고, 검색과 CSV 내보내기를 할 수 있습니다. 가상 스크롤이라 수만 행도 버팁니다.
- **성분 상세**(행 클릭): 효능 레이더, 효능별 V/E/R/M/G 표, 연도별 논문 수, 대표 논문 5개(PubMed 링크), 검출된 mech 키워드, CAS·동의어.
- **PCA 지도**: 성분마다 8개 효능 점수(또는 문헌량 V, 기전적합 M)를 표준화한 뒤 주성분 분석을 합니다. 그 결과를 2차원 산점도로 보여 줍니다.
  - 가까운 점일수록 효능 패턴이 비슷한 성분입니다. 화살표는 효능 방향이고, 점 크기는 논문 수입니다.
  - 색은 종합 점수 또는 규제 구분으로 고를 수 있습니다. 가로·세로축은 PC1~PC6 중에서 고릅니다.
  - 오른쪽 패널에 설명된 분산과 효능별 적재값 표가 나옵니다.
  - 왼쪽 효능·가중치·필터를 그대로 쓰며, 검색어와 일치하는 성분과 장바구니 성분은 테두리로 강조됩니다.
  - 휠로 확대, 끌어서 이동, 점을 누르면 상세 정보가 열립니다. PNG로 저장할 수 있습니다.
- **장바구니**: 체크한 성분을 효능별 점수로 비교하는 히트맵입니다. 효능별 최고 점수와 기준 이상인 성분 수를 보여 주고, CSV로 내보낼 수 있습니다.
- **키워드 사전**: core/mech/cosing을 편집해 `keywords.json`으로 다운로드합니다. 다음에 `run_all.py`를 실행하면 다운로드 폴더의 새 사전을 반영할지 묻습니다.
- 선택 상태, 가중치, 장바구니는 브라우저에 저장됩니다. 차트는 Chart.js(CDN)를 쓰므로 인터넷이 없으면 표로만 보입니다.

## 오토파지·멜라노파지 소재 탐색 (`web/autophagy.html`)

멜라노좀을 오토파지로 분해해 색소를 줄이는 경로(melanophagy)에 가능성이 있는 소재를 고르는 별도 화면입니다. 기본 선별기 오른쪽 위 링크로도 들어갑니다.

축 정의는 `data/focus_autophagy.json`에 있습니다(검색식·기전 키워드를 고치면 그 축만 다시 수집).

| 축 | 검색식 요지 | 필터 |
|---|---|---|
| 오토파지 | autophagy, autophagic flux, LC3-II, Beclin-1, ATG5/7, TFEB | 피부 필터 + melanocyte, B16, MNT-1, sebocyte (망막·RPE 논문 제외) |
| 선택적 오토파지 | selective autophagy, mitophagy, lipophagy, ER-phagy, ferritinophagy, p62/SQSTM1, NBR1, OPTN, PINK1/Parkin, BNIP3 | 위와 같음 |
| 멜라노파지 | melanophagy, melanosome degradation/autophagy, 또는 (오토파지 표지 AND 멜라닌·멜라노좀·티로시나제·색소) | 위와 같음 |

- **멜라노파지 적합도** = 세 축 + 미백 점수의 가중 평균(기본 1 : 1 : 2 : 1, 화면에서 조절).
- **직접 언급** = 멜라노파지 축 논문 중 초록·제목에 melanophagy 또는 melanosome degradation이 나온 논문 수.
- **공백 기회** = 오토파지 상위 25%·미백 상위 30%인데 멜라노파지 관련 논문이 2편 이하인 성분(기준 조절 가능).

탭: 00 개요(요약·KPI·축 정의) · 01 후보 랭킹(카드/표, 축 중요도·필터) · 02 기전 매트릭스(성분 × LC3·p62·PINK1·PMEL 등 표지자) · 03 포지셔닝 맵(축을 골라 산점도, 사분면) · 04 공백 기회(+ 멜라노파지 검증 4단계) · 05 문헌 발굴(DB 미등재 물질, 시드 추가용 CSV) · 06 선택 목록(메모·CSV). 상세 패널에서 축별 대표 논문과 **실제 쓴 PubMed 검색식**을 바로 열 수 있습니다.

> 억제(autophagy inhibition) 논문도 같은 키워드로 잡힙니다. 방향은 대표 논문으로 확인하세요.

## 키워드 사전 변경 이력
- 주름 core에서 `collagen`을 뺐습니다. 히알루론산·키토산 같은 생체재료·상처치유 논문이 주름 상위로 섞였기 때문입니다. 대신 `collagen synthesis`, `skin elasticity`를 넣었고, `collagen`은 mech(M 점수)로 옮겼습니다.
- 효능별 core 보강: 미백 `pigmentation, melanogenesis` · 장벽 `barrier function, stratum corneum` · 항노화 `senescence, healthspan` · 항염 `erythema, skin irritation` · 항산화 `free radical, radical scavenging` · 두피탈모 `androgenetic alopecia` · 보습 `moisturizer, humectant, stratum corneum hydration`
- mech에도 효능별로 2~3개씩 추가했습니다(예: 주름 `MMP-3, TGF-beta`, 항노화 `mTOR, AMPK, telomere`).

## 다음 단계 (스펙 4번)
- 초록을 LLM으로 읽어 효능 방향(촉진/억제/무효)과 유효농도 추출
- GLP-1 피부노화 카테고리 추가: 키워드 사전 탭에서 효능을 추가하고 core/mech를 채운 뒤 다운로드 → `run_all.py`
