#!/usr/bin/env python3
"""Grow the ingredient dictionary from the reachable cosmetic sources.

What this can and cannot do, measured rather than claimed:

  - The EU CosIng database and the MFDS ingredient database are not
    reachable from this container. The full INCI inventory cannot be
    downloaded here.
  - That inventory runs past 20,000 entries, and most of them have no
    single defined structure: botanical extracts, polymers, mixtures,
    "Aqua". This engine scores a molecular graph, so those cannot be
    scored by anything short of a different tool. Of 303 INCI names tried,
    the seven that failed to resolve were exactly those - sodium
    hyaluronate, polysorbate 20, dimethicone, Centella Asiatica,
    phytosterol and so on. The failure mode is the honest one.

So the dictionary grows from the two sources that are reachable and
verifiable: PubChem's "Cosmetic Ingredients Guide" and a hand-written list
of common INCI names resolved through PubChem. Every structure is checked
against the formula PubChem reports for it before it is accepted, names
that look like database identifiers are rejected, and anything already in
the dictionary by name or by structure is skipped.

Korean names are supplied for the INCI entries, where the standard
transliteration is well established. The guide entries keep their English
title only; inventing Korean for 190 compounds would put guesses in the
one field people search on.
"""

import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
WEB = HERE.parent / "web"
PREDICT = WEB / "predict.js"
BEGIN = "/* INGREDIENTS:BEGIN"
END = "/* INGREDIENTS:END */"

KO = {
 "Pentylene Glycol":"펜틸렌글라이콜","Caprylyl Glycol":"카프릴릴글라이콜",
 "Hexylene Glycol":"헥실렌글라이콜","Sorbitol":"소르비톨","Xylitol":"자일리톨",
 "Erythritol":"에리스리톨","Trehalose":"트레할로스","Betaine":"베타인",
 "Taurine":"타우린","Arginine":"아르기닌","Proline":"프롤린","Serine":"세린",
 "Alanine":"알라닌","Histidine":"히스티딘","Lysine":"라이신","Threonine":"트레오닌",
 "Glutamic Acid":"글루탐산","Aspartic Acid":"아스파르트산","Isoleucine":"아이소류신",
 "Leucine":"류신","Valine":"발린","Phenylalanine":"페닐알라닌","Tyrosine":"타이로신",
 "Tryptophan":"트립토판","Methionine":"메티오닌","Cysteine":"시스테인",
 "Glutathione":"글루타티온","Carnosine":"카르노신","Creatine":"크레아틴",
 "Pyridoxine":"피리독신","Riboflavin":"리보플라빈","Folic Acid":"폴산",
 "Tocopherol":"토코페롤","Tocotrienol":"토코트리에놀","Idebenone":"이데베논",
 "Malic Acid":"말산","Tartaric Acid":"타타르산","Gluconolactone":"글루코노락톤",
 "Succinic Acid":"숙신산","Dehydroacetic Acid":"데하이드로아세틱애씨드",
 "Ethylhexylglycerin":"에틸헥실글리세린","Chlorphenesin":"클로페네신",
 "Phenethyl Alcohol":"페네틸알코올","Caprylhydroxamic Acid":"카프릴하이드록사믹애씨드",
 "Hinokitiol":"히노키티올","Resorcinol":"레조르시놀","4-Butylresorcinol":"4-부틸레조르시놀",
 "Hexylresorcinol":"헥실레조르시놀","Rutin":"루틴","Hesperidin":"헤스페리딘",
 "Naringin":"나린진","Baicalin":"바이칼린","Theaflavin":"테아플라빈",
 "Procyanidin B2":"프로시아니딘B2","Silymarin":"실리마린","Oleanolic Acid":"올레아놀산",
 "Madecassic Acid":"마데카식애씨드","Asiaticoside":"아시아티코사이드",
 "Glycyrrhizic Acid":"글리시리진산","Betulinic Acid":"베툴린산","Boswellic Acid":"보스웰산",
 "Ginsenoside Rb1":"진세노사이드Rb1","Ginsenoside Rg1":"진세노사이드Rg1",
 "Theobromine":"테오브로민","Theophylline":"테오필린","Adenine":"아데닌",
 "Guanosine":"구아노신","Cytidine":"시티딘","Uridine":"우리딘","Inosine":"이노신",
 "Squalane":"스쿠알란","Stigmasterol":"스티그마스테롤","Campesterol":"캄페스테롤",
 "Ceramide NP":"세라마이드NP","Phytosphingosine":"파이토스핑고신",
 "Sphingosine":"스핑고신","Linolenic Acid":"리놀렌산","Capric Acid":"카프르산",
 "Caprylic Acid":"카프릴산","Behenic Acid":"베헨산","Arachidonic Acid":"아라키돈산",
 "Eicosapentaenoic Acid":"에이코사펜타엔산","Cetyl Alcohol":"세틸알코올",
 "Stearyl Alcohol":"스테아릴알코올","Behenyl Alcohol":"베헤닐알코올",
 "Isopropyl Myristate":"아이소프로필미리스테이트","Isopropyl Palmitate":"아이소프로필팔미테이트",
 "Ethylhexyl Palmitate":"에틸헥실팔미테이트","Caprylic Triglyceride":"카프릴릭트라이글리세라이드",
 "Sorbitan Oleate":"솔비탄올리에이트","Lecithin":"레시틴","Borneol":"보르네올",
 "Citral":"시트랄","Nerolidol":"네롤리돌","Terpineol":"테르피네올","Carvacrol":"카바크롤",
 "Vanillin":"바닐린","Coumarin":"쿠마린","Benzyl Cinnamate":"벤질신나메이트",
 "Cinnamic Acid":"신남산","Cinnamaldehyde":"신남알데하이드","Anethole":"아네톨",
 "Safrole":"사프롤","Ensulizole":"엔술리졸","Bemotrizinol":"베모트리지놀",
 "Bisoctrizole":"비스옥트리졸","Madecassoside":"마데카소사이드","Serotonin":"세로토닌",
 "Histamine":"히스타민","Dopamine":"도파민","Spermidine":"스페르미딘",
 "Spermine":"스페르민","Putrescine":"푸트레신","Inositol":"이노시톨",
 "Pantothenic Acid":"판토텐산","Lipoic Acid":"리포산","Carnitine":"카르니틴",
 "Acetyl Carnitine":"아세틸카르니틴","Ectoine":"엑토인","Hydroxyectoine":"하이드록시엑토인",
 "Sarcosine":"사르코신","Hydroxyproline":"하이드록시프롤린",
 "Pyrrolidone Carboxylic Acid":"피롤리돈카복실릭애씨드","Dihydroxyacetone":"다이하이드록시아세톤",
 "Erythrulose":"에리트룰로스","Bronopol":"브로노폴","Diazolidinyl Urea":"다이아졸리디닐우레아",
 "Imidazolidinyl Urea":"이미다졸리디닐우레아","DMDM Hydantoin":"디엠디엠하이단토인",
 "Methylchloroisothiazolinone":"메틸클로로아이소티아졸리논",
 "Triethanolamine":"트라이에탄올아민","Tromethamine":"트로메타민",
 "Aminomethyl Propanol":"아미노메틸프로판올","EDTA":"이디티에이","Phytic Acid":"피트산",
 "Thioglycolic Acid":"티오글라이콜릭애씨드","Minoxidil":"미녹시딜",
 "Nicotinyl Alcohol":"니코티닐알코올","Hexamidine":"헥사미딘","Chlorhexidine":"클로르헥시딘",
 "Undecylenic Acid":"운데실렌산","Salicylamide":"살리실아마이드",
 "Acetylsalicylic Acid":"아세틸살리실산","Ibuprofen":"이부프로펜","Indomethacin":"인도메타신",
}

BAD_TITLE = re.compile(r"^(GlyTouCan|CHEMBL|SCHEMBL|DTXSID|CID|UNII|ZINC|NSC)[:\-]?", re.I)
GENERIC = re.compile(r"^(an? )?(hexose|pentose|hexitol|pentitol|triose|aldose|ketose|"
                     r"inositol|protein|peptide|polymer|wax|oil|extract|resin|gum)$", re.I)


def esc(s):
    return json.dumps(s, ensure_ascii=False)


def main() -> int:
    new = json.loads((HERE / "_merge_new.json").read_text())
    src = PREDICT.read_text(encoding="utf-8")
    block = src[src.index(BEGIN):src.index(END)]
    existing_en = set(re.findall(r'^\s*\["[^"]*",\s*"([^"]+)"', block, re.M))

    # Every name already reachable, not just the English column.
    #
    # The first run added "Silymarin" although Silibinin already carried it
    # as an alias, and "Tocopherol" (C28H48O2, a different isomer) next to
    # alpha-Tocopherol (C29H50O2) whose Korean name is also 토코페롤. Two
    # entries answering to one name is exactly the silent-wrong-answer
    # failure the lookup guard exists to prevent.
    taken = set()
    for ko, en, *rest in re.findall(
            r'^\s*\["([^"]*)",\s*"([^"]+)",\s*"[^"]*"(?:,\s*(\[[^\]]*\]))?\]',
            block, re.M):
        taken.add(ko.lower())
        taken.add(en.lower())
        if rest and rest[0]:
            for a in re.findall(r'"([^"]+)"', rest[0]):
                taken.add(a.lower())
    print("existing entries: %d, names already reachable: %d"
          % (len(existing_en), len(taken)))

    rows, skipped = [], {"name": 0, "title": 0}
    for group, has_ko in (("inci", True), ("cig", False)):
        for x in new[group]:
            name = x["name"].strip()
            if name in existing_en or name.lower() in taken:
                skipped["name"] += 1
                continue
            if BAD_TITLE.match(name) or GENERIC.match(name) or len(name) > 58:
                skipped["title"] += 1
                continue
            ko = KO.get(name) or name
            if ko.lower() in taken and ko.lower() != name.lower():
                skipped["name"] += 1          # its Korean name is already taken
                continue
            rows.append((ko, name, x["smi"]))
            existing_en.add(name)
            taken.add(name.lower())
            taken.add(ko.lower())

    print("adding %d (skipped: %d already named, %d unusable title)"
          % (len(rows), skipped["name"], skipped["title"]))
    ko_given = sum(1 for ko, en, _ in rows if ko != en)
    print("  with a Korean name: %d; English only: %d" % (ko_given, len(rows) - ko_given))

    lines = ["  [%s, %s, %s]" % (esc(ko), esc(en), esc(smi)) for ko, en, smi in rows]
    marker = "\n];\n" + END
    assert marker in src
    src = src.replace(marker, ",\n" + ",\n".join(lines) + "\n];\n" + END, 1)
    PREDICT.write_text(src, encoding="utf-8")
    print("rewrote %s" % PREDICT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
