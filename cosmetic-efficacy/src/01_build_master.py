"""1단계: 성분 마스터 구축.

입력(data/raw/ 에 넣기만 하면 파일 종류를 자동 판별):
  - 국내 화장품 성분사전(엑셀/CSV): 국문명 · INCI(영문명) · CAS
  - EU CosIng CSV/엑셀: INCI name · CAS No · Function · Restriction
  - 식약처 기능성 고시 원료(notified_ingredients.csv): 성분명 · INCI · 효능 · 고시함량
  - 성분사전이 없으면 내장 seed_ingredients.csv(파일럿용 222종)를 사용

병합: 정규화 INCI(소문자·공백 정리) → CAS 순.
동의어: PubChem PUG REST(CAS 우선, 없으면 INCI)로 최대 10개. 추출물은 학명·일반명 추가.
"""
from __future__ import annotations

import io
import re
import sys
import urllib.parse

import pandas as pd
import requests

from common import (RAW, Progress, RateLimiter, connect, is_pilot, load_exclude,
                    norm_inci, pilot_ingredient_ids, with_backoff)

CAS_RE = re.compile(r"\b\d{2,7}-\d{2}-\d\b")
MAX_SYNONYMS = 10


# ---------------------------------------------------------------- 파일 읽기
HEADER_HINTS = ("inci", "성분명", "영문명", "국문")


def _header_index(rows) -> int:
    for i, cells in enumerate(rows[:40]):
        joined = " ".join(str(c).lower() for c in cells if isinstance(c, str))
        if any(h in joined for h in HEADER_HINTS):
            return i
    return 0


def read_table(path) -> pd.DataFrame | None:
    """CSV/엑셀을 읽고, 위쪽 안내문 줄을 건너뛰어 실제 헤더 행을 찾는다."""
    suffix = path.suffix.lower()
    try:
        if suffix in (".xlsx", ".xlsm", ".xls"):
            raw = pd.read_excel(path, header=None, dtype=str)
            if raw.empty:
                return None
            h = _header_index([raw.iloc[i].tolist() for i in range(min(40, len(raw)))])
            df = raw.iloc[h + 1:].copy()
            df.columns = [str(c).strip() for c in raw.iloc[h].tolist()]
            return df.dropna(how="all")
        if suffix not in (".csv", ".txt", ".tsv"):
            return None
        data = path.read_bytes()
        text = None
        for enc in ("utf-8-sig", "cp949", "euc-kr", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        lines = text.splitlines()
        h = _header_index([[ln] for ln in lines])
        header = lines[h] if lines else ""
        sep = "\t" if suffix == ".tsv" or header.count("\t") > header.count(",") else (
            ";" if header.count(";") > header.count(",") else ",")
        df = pd.read_csv(io.StringIO("\n".join(lines[h:])), dtype=str, sep=sep, on_bad_lines="skip")
        df.columns = [str(c).strip() for c in df.columns]
        return df.dropna(how="all")
    except Exception as e:  # 손상 파일 등
        print(f"  ! {path.name} 읽기 실패: {e}")
        return None


def find_col(df, *cands, exclude=()) -> str | None:
    for c in df.columns:
        k = str(c).lower().replace(" ", "").replace("_", "")
        if any(x in k for x in exclude):
            continue
        if any(x in k for x in cands):
            return c
    return None


def clean(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    s = str(v).strip()
    return "" if s.lower() in ("nan", "none", "-", "—") else s


def first_cas(s: str) -> str:
    m = CAS_RE.search(s or "")
    return m.group(0) if m else ""


# ---------------------------------------------------------------- 마스터 병합
class Master:
    def __init__(self):
        self.recs: dict[str, dict] = {}
        self.by_cas: dict[str, str] = {}
        self.by_ko: dict[str, str] = {}

    @staticmethod
    def make_key(inci, cas, ko):
        if inci:
            return norm_inci(inci)
        if cas:
            return "cas:" + first_cas(cas)
        return "ko:" + re.sub(r"\s+", "", ko)

    def find(self, inci="", cas="", ko=""):
        if inci and norm_inci(inci) in self.recs:
            return self.recs[norm_inci(inci)]
        c = first_cas(cas)
        if c and c in self.by_cas:
            return self.recs[self.by_cas[c]]
        k = re.sub(r"\s+", "", ko or "")
        if k and k in self.by_ko:
            return self.recs[self.by_ko[k]]
        return None

    def add(self, ko="", inci="", cas="", priority=0, **extra):
        if not (ko or inci or cas):
            return None
        rec = self.find(inci, cas, ko)
        if rec is None:
            key = self.make_key(inci, cas, ko)
            rec = {"key": key, "name_ko": "", "inci": "", "cas": "", "cosing_function": "",
                   "is_notified": 0, "notified_effect": "", "notified_dose": "", "restricted": 0,
                   "priority": priority, "origin": "seed"}
            self.recs[key] = rec
        rec["name_ko"] = rec["name_ko"] or ko
        rec["inci"] = rec["inci"] or inci
        rec["cas"] = rec["cas"] or cas
        for k, v in extra.items():
            if v not in ("", None):
                rec[k] = v
        self._index(rec)
        return rec

    def _index(self, rec):
        c = first_cas(rec["cas"])
        if c:
            self.by_cas.setdefault(c, rec["key"])
        if rec["name_ko"]:
            self.by_ko.setdefault(re.sub(r"\s+", "", rec["name_ko"]), rec["key"])


def classify(df) -> str:
    cols = " ".join(str(c).lower() for c in df.columns)
    if "function" in cols and "inci" in cols:
        return "cosing"
    if any(x in cols for x in ("성분명", "국문", "한글", "표준명")) and any(x in cols for x in ("inci", "영문", "cas")):
        return "dict"
    return "unknown"


LIBRARY_FILE = RAW / "library_eucosmetics.csv"
LIBRARY_SYNONYMS: dict[str, list[str]] = {}  # key → PubChem 동의어 원본(1단계 동의어 수집에서 사용)
INCHIKEY_LIKE = re.compile(r"^[A-Za-z]{14}-[A-Za-z]{8,10}(-[A-Za-z])?$")


def add_library(m: Master, con=None):
    if not LIBRARY_FILE.exists():
        return
    known = {}
    if con is not None:
        for r in con.execute("SELECT i.key, s.synonym FROM synonyms s JOIN ingredients i ON i.id=s.ingredient_id "
                             "WHERE i.origin<>'library'"):
            known.setdefault(norm_inci(r[1]), r[0])
    df = pd.read_csv(LIBRARY_FILE, dtype=str).fillna("")
    added = dup = 0
    for _, r in df.iterrows():
        name, cas = r["name"].strip(), r["cas"].strip()
        syns = [x for x in r["synonyms"].split("|") if x]
        if not name or INCHIKEY_LIKE.match(name):
            continue
        rec = m.find(name, cas)
        if rec is None:
            hit = next((known[norm_inci(x)] for x in [name] + syns[:15] if norm_inci(x) in known), None)
            rec = m.recs.get(hit) if hit else None
        if rec is not None:
            dup += 1
            if not rec["cas"] and cas:
                rec["cas"] = cas
                m._index(rec)
            continue
        rec = m.add(inci=name, cas=cas, priority=0, origin="library")
        LIBRARY_SYNONYMS[rec["key"]] = syns
        added += 1
    print(f"  - 화장품 단일 성분 라이브러리: {len(df):,}개 중 신규 {added:,} (기존 성분과 겹침 {dup:,})")


def build_master(con=None) -> Master:
    m = Master()
    files = sorted(p for p in RAW.glob("*") if p.is_file() and not p.name.startswith(("~", ".")))
    notified_files = [p for p in files if "notified" in p.name.lower() or "고시" in p.name]
    seed_file = RAW / "seed_ingredients.csv"
    others = [p for p in files if p not in notified_files and p != seed_file and p != LIBRARY_FILE
              and p.suffix.lower() in (".csv", ".xlsx", ".xls", ".xlsm", ".tsv", ".txt")]

    dict_tables, cosing_tables = [], []
    for p in others:
        df = read_table(p)
        if df is None:
            continue
        kind = classify(df)
        print(f"  - {p.name}: {len(df):,}행 → {'성분사전' if kind == 'dict' else 'CosIng' if kind == 'cosing' else '판별 불가(건너뜀)'}")
        if kind == "dict":
            dict_tables.append(df)
        elif kind == "cosing":
            cosing_tables.append(df)

    # 1) 성분사전 (없으면 seed)
    if dict_tables:
        for df in dict_tables:
            c_ko = find_col(df, "성분명", "국문", "한글", "표준명", exclude=("영문", "구명칭", "이전"))
            c_inci = find_col(df, "inci", "영문")
            c_cas = find_col(df, "cas")
            for _, r in df.iterrows():
                m.add(ko=clean(r.get(c_ko)) if c_ko else "", inci=clean(r.get(c_inci)) if c_inci else "",
                      cas=clean(r.get(c_cas)) if c_cas else "")
    else:
        print(f"  - 성분사전 파일이 없어 내장 목록({seed_file.name})을 사용합니다.")
        df = pd.read_csv(seed_file, dtype=str).fillna("")
        n = len(df)
        for i, r in df.iterrows():
            m.add(ko=r["name_ko"], inci=r["inci"], cas=r["cas"], priority=n - i,
                  cosing_function=r.get("cosing_function", ""),
                  restricted=int(r.get("restricted") or 0), origin=r.get("origin") or "seed")

    # 1-b) 화장품 단일 성분 라이브러리(0단계 결과) — 기존 성분과 이름·CAS·동의어가 겹치면 건너뜀
    add_library(m, con)

    # 2) CosIng 보강 (Function, 제한사항, 빠진 CAS)
    for df in cosing_tables:
        c_inci = find_col(df, "inciname", "inci")
        c_cas = find_col(df, "casno", "cas")
        c_fn = find_col(df, "function")
        c_res = find_col(df, "restriction")
        c_annex = find_col(df, "annex")
        matched = 0
        for _, r in df.iterrows():
            inci = clean(r.get(c_inci)) if c_inci else ""
            cas = clean(r.get(c_cas)) if c_cas else ""
            rec = m.find(inci, cas)
            if rec is None:
                continue
            matched += 1
            fn = clean(r.get(c_fn)) if c_fn else ""
            if fn:
                rec["cosing_function"] = fn.upper()
            res = clean(r.get(c_res)) if c_res else ""
            annex = clean(r.get(c_annex)) if c_annex else ""
            if res or re.search(r"\b(II|III)\b", annex):
                rec["restricted"] = 1
            if not rec["cas"] and first_cas(cas):
                rec["cas"] = cas
                m._index(rec)
        print(f"  - CosIng 매칭: {matched:,}건")

    # 3) 고시 원료
    for p in notified_files:
        df = read_table(p)
        if df is None:
            continue
        c_ko = find_col(df, "성분명", "국문")
        c_inci = find_col(df, "inci", "영문")
        c_eff = find_col(df, "효능")
        c_dose = find_col(df, "함량", "농도")
        n_new = 0
        for _, r in df.iterrows():
            ko = clean(r.get(c_ko)) if c_ko else ""
            inci = clean(r.get(c_inci)) if c_inci else ""
            eff = clean(r.get(c_eff)) if c_eff else ""
            dose = clean(r.get(c_dose)) if c_dose else ""
            rec = m.find(inci, "", ko)
            if rec is None:
                n_new += 1
                rec = m.add(ko=ko, inci=inci)
            rec["is_notified"] = 1
            effs = [e for e in rec["notified_effect"].split(",") if e]
            if eff and eff not in effs:
                effs.append(eff)
            rec["notified_effect"] = ",".join(effs)
            if dose:
                rec["notified_dose"] = ",".join(x for x in [rec["notified_dose"], f"{eff}:{dose}"] if x)
            if ko and not rec["name_ko"]:
                rec["name_ko"] = ko
        print(f"  - 고시 원료: {len(df)}행 반영 (마스터에 없어 새로 추가 {n_new})")
    return m


def save_master(con, m: Master):
    ex_names, ex_pats = load_exclude()
    keys = []
    for rec in m.recs.values():
        n = norm_inci(rec["inci"]) or norm_inci(rec["name_ko"])
        excluded = int(n in ex_names or any(re.search(p, n) for p in ex_pats) or not rec["inci"])
        con.execute(
            """INSERT INTO ingredients (key,name_ko,inci,cas,cosing_function,is_notified,notified_effect,
                   notified_dose,restricted,excluded,priority,origin)
               VALUES (:key,:name_ko,:inci,:cas,:cosing_function,:is_notified,:notified_effect,
                   :notified_dose,:restricted,:excluded,:priority,:origin)
               ON CONFLICT(key) DO UPDATE SET name_ko=excluded.name_ko, inci=excluded.inci,
                   cas=CASE WHEN excluded.cas<>'' THEN excluded.cas ELSE ingredients.cas END,
                   cosing_function=excluded.cosing_function, is_notified=excluded.is_notified,
                   notified_effect=excluded.notified_effect, notified_dose=excluded.notified_dose,
                   restricted=excluded.restricted, excluded=excluded.excluded, priority=excluded.priority,
                   origin=excluded.origin""",
            {**rec, "excluded": excluded},
        )
        keys.append(rec["key"])
    # 이번 원본에 없는 예전 성분은 2(비활성)로 표시 (수집 이력은 보존)
    con.execute("CREATE TEMP TABLE _k(key TEXT PRIMARY KEY)")
    con.executemany("INSERT OR IGNORE INTO _k VALUES (?)", [(k,) for k in keys])
    con.execute("UPDATE ingredients SET excluded=2 WHERE key NOT IN (SELECT key FROM _k)")
    con.execute("DROP TABLE _k")
    con.commit()


# ---------------------------------------------------------------- 동의어
BOTANICAL_RE = re.compile(r"\b(extract|oil|butter|juice|ferment|filtrate|lysate|powder|wax|water|jelly)\b", re.I)
NOT_SPECIES = {"secretion", "ferment", "jelly", "extract", "oil", "butter", "kernel", "seed", "leaf", "root",
               "flower", "fruit", "bark", "stem", "water", "juice", "powder", "filtrate", "lysate", "bran",
               "acid", "peel", "callus", "cell", "wax", "sprout", "whole", "plant"}
# 'Yeast Extract' → 'yeast' 처럼 너무 흔한 단어만 남는 경우는 동의어로 쓰지 않음
GENERIC_STEMS = {"yeast", "pearl", "plankton", "milk", "goat", "honey", "sugar", "salt", "clay", "mud"}
CODE_RE = re.compile(r"^(unii|chembl|dtxsid|dtxcid|schembl|nsc|einecs|ec |cas|zinc|akos|mfcd|hms|smr|brd|"
                     r"ccris|hsdb|bidd|bdbm|ncgc|cid|ks-|kbio|spectrum|prestwick|lopac|tox21|s\d|ac-|as-|"
                     r"db\d|d\d{5}|c\d{5}|fema|ins |e\d{3}|sr-|q\d|wln|bspbio|nci|mls|cpd|hy-|en300)", re.I)


# 제품명·일반어가 섞인 동의어는 효능 키워드와 겹쳐 검색을 오염시키므로 제거
PRODUCT_WORDS = re.compile(
    r"\b(serum|gel|cream|lotion|cleanser|soap|mask|essence|spray|toner|brightening|whitening|lightening|"
    r"shower|pads?|skincare|skin|hair|facial|face|body|powder|solution|standard|crs|impurity|analytical|"
    r"trade|mark|technical|methanol|ethanol|water|mg|ml|tablets?|capsules?|injection|usp|ep|bp|grade|"
    r"reagent|labeled|label|sulfate\s+salt|hydrate|anhydrous|sodium salt|radiolabeled|d\d|13c|14c|3h|"
    r"collagen|anti|aging|acne|spot|dark|cosmetic|derma|intimate|moistur\w*|hydrating|oil|shampoo|conditioner|kit|set|slim|from)\b", re.I)
INCHIKEY_RE = re.compile(r"^[A-Z]{14}-[A-Z]{8,10}(-[A-Z])?$")


def good_synonym(s: str) -> bool:
    s = s.strip()
    if not (4 <= len(s) <= 50):
        return False
    if CODE_RE.match(s) or CAS_RE.fullmatch(s) or INCHIKEY_RE.match(s):
        return False
    if PRODUCT_WORDS.search(s) or "." in s:
        return False
    if s.upper() == s:  # 전부 대문자 = 코드·상품명(ORISTAR MAP, KUX1ZNC9J2 …)
        return False
    if re.fullmatch(r"[A-Za-z0-9]{10}", s) and any(c.isdigit() for c in s):  # UNII 형태
        return False
    if re.fullmatch(r"\d[a-z0-9]{3}", s):  # PDB 리간드 코드
        return False
    if any(ch in s for ch in "()[]{};:=,_|\"<>@#%*+?"):
        return False
    if len(s.split()) > 5:
        return False
    digits = sum(ch.isdigit() for ch in s)
    if digits / len(s) > 0.3:
        return False
    if re.fullmatch(r"[A-Z0-9\- ]+", s) and len(s) <= 6:  # 짧은 약어 코드
        return False
    return True


def botanical_names(inci: str) -> list[str]:
    """'Glycyrrhiza Glabra (Licorice) Root Extract' → ['Glycyrrhiza glabra', 'licorice']"""
    out = []
    common = re.findall(r"\(([^)]+)\)", inci)
    base = re.sub(r"\([^)]*\)", " ", inci)
    words = base.split()
    if len(words) >= 2 and words[0].isalpha() and words[1].isalpha() and words[1].lower() not in NOT_SPECIES:
        out.append(f"{words[0].capitalize()} {words[1].lower()}")
    elif words and words[0].isalpha() and len(words) >= 2:
        # 'Propolis Extract' → 'propolis'
        stem = [w for w in words if w.lower() not in NOT_SPECIES]
        if stem and len(stem) < len(words) and " ".join(stem).lower() not in GENERIC_STEMS:
            out.append(" ".join(stem).lower())
    for c in common:
        c = c.strip()
        if c and c.lower() not in ("mushroom",) and not re.search(r"\d", c):
            out.append(c.lower())
    return out


def pubchem_synonyms(session, limiter, name: str) -> list[str] | None:
    """없으면 None, 있으면 동의어 리스트."""
    url = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/" + urllib.parse.quote(name, safe="") + "/synonyms/JSON"

    def call():
        limiter.wait()
        r = session.get(url, timeout=30)
        if r.status_code == 404 or r.status_code == 400:
            return None
        if r.status_code in (429, 500, 502, 503, 504):
            raise requests.HTTPError(f"HTTP {r.status_code}")
        r.raise_for_status()
        info = r.json().get("InformationList", {}).get("Information", [])
        return info[0].get("Synonym", []) if info else []

    return with_backoff(call, what="PubChem", tries=5,
                        retry_on=(requests.RequestException, ValueError))


def collect_synonyms(con):
    ex_names, _ = load_exclude()
    pilot = set(pilot_ingredient_ids(con)) if is_pilot() else None
    rows = con.execute(
        "SELECT id, key, inci, cas FROM ingredients WHERE excluded=0 AND id NOT IN (SELECT ingredient_id FROM pubchem_done) ORDER BY id"
    ).fetchall()
    if pilot is not None:
        rows = [r for r in rows if r["id"] in pilot]
    done_before = con.execute("SELECT COUNT(*) FROM pubchem_done").fetchone()[0]
    if not rows:
        print("  - 동의어: 모두 수집됨")
        return
    print(f"  - PubChem 동의어 수집: {len(rows):,}개 성분 (이미 완료 {done_before:,})")
    session = requests.Session()
    session.headers["User-Agent"] = "cosmetic-efficacy-db/1.0"
    limiter = RateLimiter(4.0)  # PubChem 권장: 초당 5회 이하
    prog = Progress(len(rows), label="동의어 ")
    try:
        for r in rows:
            iid, inci, cas = r["id"], r["inci"] or "", r["cas"] or ""
            syns: list[tuple[str, str]] = []
            status = "none"
            if r["key"] in LIBRARY_SYNONYMS:  # 라이브러리 성분: 0단계에서 받은 PubChem 동의어 사용(요청 없음)
                syns = [(x, "pubchem") for x in LIBRARY_SYNONYMS[r["key"]] if good_synonym(x)]
                status = "library"
            elif BOTANICAL_RE.search(inci):
                syns = [(s, "botanical") for s in botanical_names(inci)]
                status = "botanical"
            else:
                found = None
                for q in [first_cas(cas), inci]:
                    if not q:
                        continue
                    try:
                        found = pubchem_synonyms(session, limiter, q)
                    except Exception as e:
                        print(f"\n  ! PubChem 실패({inci}): {e} — 다음 실행 때 다시 시도")
                        found = "ERR"
                        break
                    if found:
                        break
                if found == "ERR":
                    prog.step(note=inci)
                    continue
                if found:
                    status = "pubchem"
                    if not cas:
                        cas_found = next((s for s in found if CAS_RE.fullmatch(s.strip())), "")
                        if cas_found:
                            con.execute("UPDATE ingredients SET cas=? WHERE id=?", (cas_found, iid))
                    syns = [(s, "pubchem") for s in found if good_synonym(s)]
            seen = {norm_inci(inci)}
            kept = 0
            for s, src in syns:
                n = norm_inci(s)
                if n in seen or n in ex_names:
                    continue
                seen.add(n)
                con.execute("INSERT OR IGNORE INTO synonyms VALUES (?,?,?)", (iid, s.strip(), src))
                kept += 1
                if kept >= MAX_SYNONYMS:
                    break
            con.execute("INSERT OR REPLACE INTO pubchem_done VALUES (?,?)", (iid, status))
            con.commit()
            prog.step(note=inci)
    except KeyboardInterrupt:
        con.commit()
        prog.finish()
        print("  중단됨. 다시 실행하면 이어서 수집합니다.")
        raise
    prog.finish()


def main():
    print("[1단계] 성분 마스터 구축")
    con = connect()
    m = build_master(con)
    save_master(con, m)
    tot = con.execute("SELECT COUNT(*), SUM(excluded=1), SUM(is_notified), SUM(restricted) FROM ingredients WHERE excluded<2").fetchone()
    print(f"  - 성분 {tot[0]:,}개 (일반어 제외 {tot[1] or 0}, 고시 {tot[2] or 0}, 사용제한 {tot[3] or 0})")
    collect_synonyms(con)
    n_syn = con.execute("SELECT COUNT(*) FROM synonyms").fetchone()[0]
    print(f"  - 동의어 총 {n_syn:,}개")
    con.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
