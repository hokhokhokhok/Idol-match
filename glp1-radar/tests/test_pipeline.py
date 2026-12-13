import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from collectors import biorxiv, ctgov, pubmed  # noqa: E402
from pipeline import storage, summarize  # noqa: E402
from pipeline.dedupe import dedupe  # noqa: E402
from pipeline.keywords import Keywords, compile_term  # noqa: E402
from pipeline.score import score  # noqa: E402

KW = Keywords.from_dict(json.loads((ROOT / "config/keywords.json").read_text()))
W = json.loads((ROOT / "config/weights.json").read_text())


def test_term_boundaries():
    assert compile_term("GLP-1").search("effects of GLP-1 on skin")
    assert not compile_term("GLP-1").search("GLP-1R expression")
    assert compile_term("GLP-1R").search("GLP-1R expression")
    assert compile_term("fibroblast*").search("dermal fibroblasts")
    assert compile_term("rat").search("in the rat model") and not compile_term("rat").search("proliferation")
    assert compile_term("NAD+").search("NAD+ levels")
    assert compile_term("wound healing").search("wound-healing assay")


def test_axes_and_exclusion():
    assert set(KW.match_axes("semaglutide improved wound healing in skin")) >= {"A"}
    assert "E" in KW.match_axes("tirzepatide associated hair loss")
    assert "C" in KW.match_axes("serum starvation of NHDF")
    assert not KW.match_axes("semaglutide lowers HbA1c in diabetes")
    assert KW.is_excluded("semaglutide HbA1c diabetes cardiovascular")
    assert not KW.is_excluded("semaglutide diabetes skin")


def test_pubmed_queries_are_balanced():
    for q in KW.pubmed_queries().values():
        assert q.count("(") == q.count(")")
        assert "[tiab]" in q


PUBMED_XML = b"""<?xml version="1.0"?>
<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article>
<Journal><JournalIssue><PubDate><Year>2026</Year><Month>Nov</Month></PubDate></JournalIssue><Title>J Derm</Title></Journal>
<ArticleTitle>Liraglutide and <i>COL1A1</i> in fibroblasts</ArticleTitle>
<Abstract><AbstractText Label="METHODS">NHDF were treated.</AbstractText><AbstractText Label="RESULTS">COL1A1 rose.</AbstractText></Abstract>
<AuthorList><Author><LastName>Kim</LastName><Initials>H</Initials></Author></AuthorList>
<PublicationTypeList><PublicationType>Journal Article</PublicationType><PublicationType>Review</PublicationType></PublicationTypeList>
</Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.1/ABC</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""


def test_pubmed_parse():
    [it] = pubmed.parse_xml(PUBMED_XML)
    assert it["id"] == "pmid:123" and it["doi"] == "10.1/abc"
    assert it["title"] == "Liraglutide and COL1A1 in fibroblasts"
    assert "RESULTS: COL1A1 rose." in it["abstract"]
    assert it["evidence"] == "review" and it["authors"] == ["Kim H"]


def test_biorxiv_normalize():
    it = biorxiv.normalize({"doi": "10.1101/2026.11.01.1", "title": "T", "abstract": "A", "authors": "A B; C D;", "version": "2", "published": "NA", "date": "2026-11-29", "category": "cell biology"}, "biorxiv")
    assert it["url"].endswith("10.1101/2026.11.01.1v2") and it["published_doi"] == "" and it["authors"] == ["A B", "C D"]


def test_ctgov_normalize():
    study = {"protocolSection": {
        "identificationModule": {"nctId": "NCT1", "briefTitle": "Skin and semaglutide"},
        "statusModule": {"overallStatus": "RECRUITING", "studyFirstPostDateStruct": {"date": "2026-11-29"}, "lastUpdatePostDateStruct": {"date": "2026-11-29"}},
        "outcomesModule": {"primaryOutcomes": [{"measure": "Skin elasticity"}]},
    }}
    it = ctgov.normalize(study, date(2026, 11, 28))
    assert it["id"] == "nct:NCT1:2026-11-29" and it["trial_status"] == "신규" and "Skin elasticity" in it["abstract"]


def test_dedupe_prefers_pubmed_and_drops_seen():
    a = {"id": "doi:10.1/x", "source": "biorxiv", "doi": "10.1/x", "published_doi": "10.2/y", "title": "short"}
    b = {"id": "pmid:1", "source": "pubmed", "doi": "10.2/y", "pmid": "1", "title": "other"}
    c = {"id": "pmid:2", "source": "pubmed", "doi": "10.3/z", "pmid": "2", "title": "seen"}
    out, dropped = dedupe([a, b, c], seen={"pmid:2"})
    assert [i["id"] for i in out] == ["pmid:1"] and dropped == 1


def test_score_uses_ai_fields():
    W0 = {k: v for k, v in W.items() if k not in ("briefing_requires_axes", "ai_gate", "title_match")}
    item = {"axes_matched": ["D"], "models": [], "marker_groups": {"COL": ["COL1A1"]}, "evidence": "peer_reviewed"}
    base = score(item, W0)
    assert base["axis"] == "D" and base["score"] == 25 + 0 + 7 + 15 + 5
    item["ai"] = {"axis": "A", "model_category": "cell", "marker_groups": ["MMP"], "novelty": 12}
    s = score(item, W0)
    assert s["axis"] == "A" and s["score"] == 30 + 20 + 12 + 15 + 12
    item["ai"].update(head_to_head=True, weight_independent="yes")
    s = score(item, W0)
    assert s["breakdown"]["bonus"] == 10 and s["score"] == 99 and s["head_to_head"]


def test_briefing_gates():
    th = W["briefing_threshold"]
    # D(일반 피부노화)만 걸린 항목은 브리핑 기준점 아래로
    d_only = {"axes_matched": ["D"], "models": ["cell"], "marker_groups": {"COL": [1], "MMP": [1], "SIRT1": [1], "SENESCENCE": [1]}, "evidence": "peer_reviewed"}
    s = score(d_only, W)
    assert s["reference_only"] and s["score"] == th - 1
    # 핵심 축 + 제목 매칭은 가산
    core = {"axes_matched": ["E"], "title_axes": ["E"], "models": ["human"], "marker_groups": {}, "evidence": "peer_reviewed"}
    s = score(core, W)
    assert not s["reference_only"] and s["breakdown"]["bonus"] == W["title_match"]["points"] and s["score"] >= th
    # AI가 관련도 낮다고 판단하면 기준점 아래로
    core["ai"] = {"relevance": 10, "novelty": 15}
    s = score(core, W)
    assert s["gated"] and s["score"] < th
    # AI 관련도가 높으면 순위에 반영된다 (규칙 60% + AI 40%)
    core["ai"] = {"relevance": 95, "novelty": 10}
    s = score(core, W)
    assert not s["gated"] and s["score"] == round(0.6 * s["breakdown"]["rule_total"] + 0.4 * 95)


def test_live_noise_regressions():
    noise = [
        "Borderline and Malignant NRAS Q61-Driven Melanocytic Neoplasms with dermal CDKN2A loss",
        "Visceral, not subcutaneous adipose tissue after bariatric surgery and weight loss",
        "Obesity-related hypertension: incretin effects on vascular fibroblasts",
        "Hepatic matrix collagen during semaglutide treatment",
        "Radiofrequency for facial skin laxity",
        "GLP-1 receptor agonists and cardiorenal outcomes; patients face high risk in diabetes",
    ]
    for t in noise:
        axes = KW.match_axes(t)
        assert not axes or KW.is_excluded(t), (t, axes)
    keep = [
        "GLP-1 Receptor Agonists and Facial Aging: Two Overlooked Mechanisms",
        "Hair loss with semaglutide and tirzepatide: post-hoc safety data",
        "Epidermal Wnt5b drives dermal white adipose tissue hyperplasia",
        "Skin laxity after massive weight loss",
    ]
    for t in keep:
        assert KW.match_axes(t) and not KW.is_excluded(t), t


def test_fixture_run_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "has_ai_credentials", lambda: False)
    rc = run.main(["--date", "2026-11-30", "--fixtures", str(ROOT / "tests/fixtures"), "--data-dir", str(tmp_path), "--mail-preview", str(tmp_path / "m.html")])
    assert rc == 0
    day = json.loads((tmp_path / "2026-11-30.json").read_text())
    assert day["items"] and day["sample"] is True
    assert all("abstract" not in i and "match_text" not in i for i in day["items"])  # 저작권: 초록 미저장
    assert not any("cardiovascular" in i["title"].lower() for i in day["items"])
    idx = json.loads((tmp_path / "index.json").read_text())
    assert idx["days"][0]["date"] == "2026-11-30"
    assert "Top" in (tmp_path / "m.html").read_text() or "GLP-1" in (tmp_path / "m.html").read_text()
    # 다음 날 재실행 시 이미 브리핑된 항목은 빠진다
    run.main(["--date", "2026-12-01", "--fixtures", str(ROOT / "tests/fixtures"), "--data-dir", str(tmp_path)])
    nxt = json.loads((tmp_path / "2026-12-01.json").read_text())
    assert nxt["items"] == [] and nxt["stats"]["duplicate_of_past"] == len(day["items"])


def test_summarizer_with_fake_client(monkeypatch):
    payload = {
        "summary_ko": "리라글루타이드가 NHDF 콜라겐 증가", "conditions": {"model": "NHDF", "cell_line": "NHDF", "drug_dose": "liraglutide 100 nM", "duration": "48 h", "media": "", "markers": ["COL1A1"]},
        "key_findings": ["COL1A1 증가"], "implication": "당 제한 조건 설계 참고", "axis": "A", "model_category": "cell", "marker_groups": ["COL"], "novelty": 20, "relevance": 88,
    }
    calls = {}

    class FakeBetaMessages:
        def create(self, **kw):
            calls.update(kw)
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(payload))])

    s = summarize.Summarizer.__new__(summarize.Summarizer)
    import anthropic
    s.anthropic = anthropic
    s.client = SimpleNamespace(beta=SimpleNamespace(messages=FakeBetaMessages()))
    s.cfg = {"model": "claude-opus-5-5", "effort": "low", "refusal_fallback": True}
    s.system = "sys"
    out = s.summarize_one({"id": "x", "title": "t", "abstract": "a"})
    assert out["novelty"] == 15 and out["conditions"]["media"] == summarize.NONE
    assert out["head_to_head"] is False and out["comparison"]["direction"] == "not_applicable" and out["actives"] == []
    assert calls["fallbacks"] == "default"
    for k in ("study_design", "weight_independent", "comparison", "actives", "next_experiment"):
        assert k in summarize.OUTPUT_SCHEMA["required"] and calls["output_config"]["format"]["type"] == "json_schema"
    assert "abstract" in calls["messages"][0]["content"]


def test_public_item_strips_abstract():
    assert "abstract" not in storage.public_item({"abstract": "x", "title": "t"})


def test_design_flags_and_new_terms():
    f = KW.design_flags("semaglutide versus pair-fed caloric restriction in mice skin")
    assert f["weight_independent"] and f["head_to_head"]
    assert "survodutide" in KW.drugs("survodutide and skin aging")
    assert "B" in KW.match_axes("facial lipoatrophy after treatment")
    assert "ADIPO" in KW.marker_groups("PPARγ and adiponectin in dermal adipocytes")


def test_demo_generator(tmp_path):
    from scripts import make_demo
    make_demo.main(["--out", str(tmp_path / "data"), "--days", "5", "--end", "2026-11-30"])
    idx = json.loads((tmp_path / "data/index.json").read_text())
    assert len(idx["days"]) == 5 and idx["site"]["branding"]["product_name"] and idx["days"][0]["axes"]
    day = json.loads((tmp_path / "data/2026-11-30.json").read_text())
    assert day["sample"] and all(i["title"].startswith("[SAMPLE]") for i in day["items"])


def test_build_standalone(tmp_path):
    from scripts import build_standalone, make_demo
    make_demo.main(["--out", str(tmp_path / "data"), "--days", "3", "--end", "2026-11-30"])
    html = build_standalone.build(tmp_path / "data")
    assert 'href="style.css"' not in html and 'src="app.js"' not in html
    assert "window.RADAR_DATA=" in html and '"2026-11-30.json"' in html
    # 데이터 안의 </script>가 페이지를 깨지 않는다
    assert html.count("</script>") == 2


def test_affiliation_parsing():
    from collectors.affil import country, institution
    assert institution("Department of Dermatology, Seoul National University College of Medicine, Seoul, Republic of Korea. a@b.kr") == "Seoul National University College of Medicine"
    assert country("Department of Dermatology, Seoul National University College of Medicine, Seoul, Republic of Korea.") == "Korea"
    assert country("Vanderbilt University Medical Center, Nashville, TN, USA.") == "USA"
    assert institution("Plastic Surgery Unit, Villa dei Fiori, Acerra, 80011 Naples, Italy.") == "Villa dei Fiori"


def test_pubmed_full_names_and_last_author():
    xml = PUBMED_XML.replace(
        b"<Author><LastName>Kim</LastName><Initials>H</Initials></Author>",
        b"<Author><LastName>Kim</LastName><ForeName>Hana</ForeName><Initials>H</Initials></Author>"
        b"<Author><LastName>Lee</LastName><ForeName>Jun-Ho</ForeName><Initials>JH</Initials>"
        b"<AffiliationInfo><Affiliation>Department of Dermatology, Yonsei University, Seoul, Korea.</Affiliation></AffiliationInfo></Author>",
    )
    [it] = pubmed.parse_xml(xml)
    assert it["authors"] == ["Kim Hana", "Lee Jun-Ho"] and it["last_author"] == "Lee Jun-Ho"
    assert it["institutions"] == ["Yonsei University"] and it["country"] == "Korea"


def test_review_gets_no_model_points():
    item = {"axes_matched": ["A"], "models": ["cell", "human"], "marker_groups": {}, "evidence": "review", "study_design": "review"}
    assert score(item, W)["breakdown"]["model"] == 0


def test_mail_fills_from_recent_week():
    from pipeline import mailer
    day = {"date": "2026-12-12", "counts": {"paper": 1}, "items": [{"id": "x", "score": 40, "type": "paper", "url": "u", "title": "low"}]}
    recent = [{"id": "r1", "score": 80, "type": "paper", "url": "u1", "title": "good", "summary_ko": "좋은 연구", "abstract_ko": "초록 요약 문장"}]
    subject, txt, html = mailer.render(day, W, "", recent)
    assert "이번 주 다시 보기" in html and "초록 요약 문장" in html and "이번 주 1건" in subject


def test_annotate_apply(tmp_path):
    from scripts import annotate, make_demo
    make_demo.main(["--out", str(tmp_path / "data"), "--days", "1", "--end", "2026-11-30"])
    day = json.loads((tmp_path / "data/2026-11-30.json").read_text())
    target = day["items"][0]["id"]
    ann = {target: {
        "summary_ko": "요약", "abstract_ko": "한글 초록 요약입니다.", "conditions": {"model": "NHDF", "cell_line": "NHDF", "drug_dose": "x", "duration": "48 h", "media": "", "markers": [], "weight_loss": "", "donor": "", "readouts": []},
        "key_findings": ["a"], "implication": "b", "axis": "C", "model_category": "cell", "marker_groups": ["COL"], "study_design": "in_vitro",
        "weight_independent": "not_applicable", "comparison": {"intervention": "", "comparator": "", "skin_outcome": "", "direction": "not_applicable"},
        "actives": ["NMN"], "next_experiment": "c", "novelty": 9, "relevance": 80}}
    (tmp_path / "ann.json").write_text(json.dumps(ann, ensure_ascii=False))
    annotate.main(["apply", "--data-dir", str(tmp_path / "data"), "--annotations", str(tmp_path / "ann.json"), "--label", "test"])
    it = next(i for i in json.loads((tmp_path / "data/2026-11-30.json").read_text())["items"] if i["id"] == target)
    assert it["abstract_ko"] == "한글 초록 요약입니다." and it["axis"] == "C" and it["actives"] == ["NMN"] and it["basis"] == "abstract_only"


def test_glp1_flag_and_mail_scope(tmp_path):
    from pipeline.finalize import is_glp1
    from pipeline import mailer, storage
    assert is_glp1({"title": "Semaglutide and facial fat", "drugs": []})
    assert is_glp1({"title": "x", "drugs": ["tirzepatide"]})
    assert is_glp1({"title": "Incretin therapy and skin", "drugs": []})
    assert not is_glp1({"title": "PDRN reduces photoaging in fibroblasts", "drugs": [], "abstract_ko": "광노화"})
    W = {"briefing_threshold": 60, "top_n": 5}
    day = {"date": "2026-12-12", "counts": {"paper": 2}, "items": [
        {"id": "a", "score": 80, "glp1": True, "type": "paper", "title": "GLP-1", "url": "u"},
        {"id": "b", "score": 90, "glp1": False, "type": "paper", "title": "aging", "url": "u"}]}
    assert [i["id"] for i in mailer.top_items(day, W)] == ["a"]
    import json
    (tmp_path / "2026-12-12.json").write_text(json.dumps(day), encoding="utf-8")
    storage.update_index(tmp_path)
    idx = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))["days"][0]
    assert idx["glp1"] == 1 and idx["glp1_briefing"] == 1


def test_ozempic_face_flags_and_bonus():
    from pipeline.finalize import face_flags, apply_face_bonus
    W = {"briefing_threshold": 60, "bonus": {"ozempic_face": 8}}
    assert face_flags({"title": "Midface volume loss after semaglutide"}) == (True, False)
    assert face_flags({"title": "CaHA filler for facial volume after GLP-1 weight loss"}) == (True, True)
    assert face_flags({"title": "PDRN in fibroblasts"}) == (False, False)
    it = {"glp1": True, "face": True, "score": 55, "score_breakdown": {}}
    apply_face_bonus(it, W); apply_face_bonus(it, W)  # 두 번 불러도 한 번만
    assert it["score"] == 63 and it["score_breakdown"]["ozempic_face"] == 8
    gated = {"glp1": True, "face": True, "score": 58, "ai_gated": True, "score_breakdown": {}}
    apply_face_bonus(gated, W)
    assert gated["score"] == 59
