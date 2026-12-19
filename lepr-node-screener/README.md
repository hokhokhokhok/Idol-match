# LEPR–JAK/STAT 진피 ECM 타겟 노드 스크리너

LEPR–JAK2–STAT3 축으로 진피 ECM 을 강화할 소재를 도킹 스크리닝으로 찾으려 할 때,
**어느 노드를 타겟으로 세울지**를 판정하는 정적 도구. 후보 물질을 고르는 도구가 아니라 그 앞 단계다.

핵심 논리 한 줄 — 도킹은 결합체를 찾는 도구이므로, 엔진(LEPR·JAK2·STAT3)에 붙이면 축이 꺼지고
브레이크(포스파타제)에 붙여야 축이 켜진다.

기본 가중치 기준 판정: **PTP1B 1순위, MMP-1 대조 타겟, LEPR·SOCS3 도킹 불가.**

## 실행

ES 모듈이라 `file://` 로는 열리지 않는다. 아무 정적 서버나 띄울 것.

```bash
cd lepr-node-screener
python3 -m http.server 8080   # → http://localhost:8080
```

## 테스트

```bash
node --test lepr-node-screener/tests/*.test.js   # 저장소 루트에서
```

- `tests/data.test.js` — 노드 8종의 스키마 검증(6축 0–100 정수, 열거형 키 유효성, 필수 필드,
  UniProt 형식, `why` 의 허용 태그, 토큰에 hex 없음, 경로 다이어그램 참조 무결성)
- `tests/score.test.js` — `composite` 정규화·경계, `rank` 경계값, 필터 OR/AND·`pocket2`,
  검색, 정렬 불변성, KPI, `protocol.yaml`·RCSB 링크·레이더 좌표

## 구조

```
index.html          마크업 뼈대만. 반복 요소는 전부 JS 가 생성
css/app.css         디자인 토큰 1벌 (JS 에는 hex 가 없다)
js/taxonomy.js      열거형 1벌 (AXES, CLASSES, DIRS, POCKETS, VERDICTS, PROS, CONTROLS, RANKS)
js/nodes.js         노드 데이터 8종 + 경로 다이어그램 + 판정 바
js/score.js         스코어링·필터·정렬·파생값 (순수 함수만, DOM 접근 없음)
js/render.js        DOM 생성 (el / chipGroup / scoreBars / radar + 그 조합)
js/app.js           상태 + 이벤트 바인딩
```

번들러·프레임워크 없음. `<script type="module">` 하나로 끝난다.

## 중복 제거 원칙

스펙 §2 의 항목을 이렇게 처리했다.

| 중복 | 처리 |
| --- | --- |
| 색 hex 가 CSS·JS 양쪽에 | CSS 변수가 유일한 원천. JS 는 `token` 이름만 들고 `.tok-<name>` 클래스로 넘긴다 |
| 필터 칩 생성 코드 3중복 | `chipGroup(enumObj, stateSet, onToggle)` 하나가 분류·방향·포켓을 모두 만든다 |
| 카드·드로어가 각각 막대를 그림 | `scoreBars(node, keys)` 하나. 카드는 4축, 드로어는 6축을 넘길 뿐 |
| 문자열 템플릿으로 마크업 조립 | `el(tag, props, children)` 로 DOM 직접 생성 — `innerHTML` 을 쓰지 않는다 |
| 노드마다 레이더 격자를 다시 생성 | `defineRadarFrame()` 이 `<defs>` 에 1회 정의하고 각 레이더는 `<use>` + 폴리곤만 |
| 판정 색을 라벨로 매핑 | 노드는 `verdict` 키만 들고, 표시는 전부 `VERDICTS[key]` 에서 조회 |

## 스키마 주

스펙 §3.3 의 `gene: 'PTPN1 · P18031'` 은 `gene` + `uniprot` 두 키로 나눠 뒀다.
`protocol.yaml` 템플릿(§6.3)이 둘을 따로 요구하므로, 합친 문자열을 다시 쪼개는 중복을 피하려는 것이다.
표시용 `PTPN1 · P18031` 은 렌더 단계에서 조립한다.

## 접근성

- 카드는 `<button>`. Enter/Space 로 드로어를 열고 Esc 로 닫으며, 닫으면 포커스가 원래 카드로 돌아온다.
- 슬라이더에 `aria-label` 과 `aria-valuetext`, 레이더 SVG 에 `role="img"` + 상위 3축 요약 `aria-label`.
- 모든 텍스트는 `textContent`. 서술의 `<b>` 만 `richText()` 가 파싱한다.
- 색만으로 판정을 전달하지 않는다 — 칩·셀에 라벨과 기호를 항상 함께 둔다.

## 범위 밖

실제 도킹 실행, 구조 다운로드, PDB 파싱, 후보 물질 스코어링, 외부 API 호출(RCSB 검색 링크를 여는 것 제외).
전부 정적 데이터다.

## 데이터 주의

점수는 공개 구조 정보와 기전 논리에 기반한 **우선순위화 추정치**이며 실측값이 아니다.
PDB ID 는 전부 RCSB 에서 해상도·공결정 리간드·돌연변이 여부를 확인한 뒤 써야 한다.

## 다음 단계

이 도구의 출력(선정 노드 + 박스 설정 + 대조 세트)이 그대로 도킹 파이프라인의 `protocol.yaml` 입력이 된다.
파일럿은 **PTP1B + MMP-1 두 타겟 × 화합물 20종**으로 2주, 판단 지점은 redocking RMSD ≤ 2.0 Å 통과 여부.
