PY ?= python
PROTOCOL ?= protocol/SCALP-AR-2027-01.yaml
export PYTHONPATH := src

.PHONY: help test lint doctor validate example clean-runs

help:
	@grep -E '^[a-z-]+:.*?##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

test:  ## 전체 테스트 (외부 도구 없이 통과해야 한다)
	$(PY) -m pytest

doctor:  ## 외부 도구·패키지 설치 상태 점검
	$(PY) -m m6_registry doctor

validate:  ## protocol.yaml 검증
	$(PY) -m m1_protocol validate --protocol $(PROTOCOL)

example:  ## 예제 프로젝트 1개를 끝까지 돌려본다 (도킹 엔진 없이도 완주)
	$(PY) -m m1_protocol init-run      --protocol $(PROTOCOL)
	$(PY) -m m3_structure prepare-ligands --protocol $(PROTOCOL)
	$(PY) -m m4_screen profile         --protocol $(PROTOCOL)
	$(PY) -m m6_registry sync          --protocol $(PROTOCOL)
	$(PY) -m m5_report score           --protocol $(PROTOCOL)
	$(PY) -m m5_report report          --protocol $(PROTOCOL)

clean-runs:  ## 실행 산출물만 삭제 (원본 입력은 건드리지 않는다)
	rm -rf runs data/compounds/prepared/*
