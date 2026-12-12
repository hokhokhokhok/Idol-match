"""ClinicalTrials.gov API v2 수집기: 최근 신규·업데이트된 GLP-1 × 피부/모발/체성분 시험."""
from __future__ import annotations

import logging
from datetime import date

from .http import TIMEOUT, session

log = logging.getLogger(__name__)
BASE = "https://clinicaltrials.gov/api/v2/studies"


def fetch(term: str, start: date, end: date | None = None, max_pages: int = 10) -> list[dict]:
    s = session()
    params = {
        "query.term": term,
        "filter.advanced": f"AREA[LastUpdatePostDate]RANGE[{start.isoformat()},{end.isoformat() if end else 'MAX'}]",
        "pageSize": 100,
        "format": "json",
    }
    studies: list[dict] = []
    for _ in range(max_pages):
        r = s.get(BASE, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
        studies.extend(data.get("studies", []))
        token = data.get("nextPageToken")
        if not token:
            break
        params["pageToken"] = token
    log.info("ClinicalTrials.gov %d건", len(studies))
    return studies


def normalize(study: dict, start: date) -> dict:
    p = study.get("protocolSection", {})
    ident = p.get("identificationModule", {})
    status = p.get("statusModule", {})
    desc = p.get("descriptionModule", {})
    cond = p.get("conditionsModule", {})
    arms = p.get("armsInterventionsModule", {})
    outc = p.get("outcomesModule", {})
    spm = p.get("sponsorCollaboratorsModule", {})
    sponsor = spm.get("leadSponsor", {}).get("name", "")
    sponsor_class = spm.get("leadSponsor", {}).get("class", "")
    collaborators = [c.get("name", "") for c in spm.get("collaborators", []) if c.get("name")]
    officials = p.get("contactsLocationsModule", {}).get("overallOfficials", [])
    pi = next((o.get("name", "") for o in officials if o.get("name")), "")
    pi_aff = next((o.get("affiliation", "") for o in officials if o.get("affiliation")), "")
    locs = p.get("contactsLocationsModule", {}).get("locations", [])
    trial_country = next((l.get("country", "") for l in locs if l.get("country")), "")
    design = p.get("designModule", {})

    nct = ident.get("nctId", "")
    title = ident.get("briefTitle") or ident.get("officialTitle") or nct
    interventions = [f"{i.get('type', '')}: {i.get('name', '')}" for i in arms.get("interventions", [])]
    primary = [o.get("measure", "") for o in outc.get("primaryOutcomes", [])]
    secondary = [o.get("measure", "") for o in outc.get("secondaryOutcomes", [])]
    first_post = status.get("studyFirstPostDateStruct", {}).get("date", "")
    last_update = status.get("lastUpdatePostDateStruct", {}).get("date", "")
    is_new = bool(first_post) and first_post >= start.isoformat()

    abstract = "\n".join(
        x
        for x in [
            desc.get("briefSummary", ""),
            "Conditions: " + "; ".join(cond.get("conditions", [])),
            "Interventions: " + "; ".join(interventions),
            "Primary outcomes: " + "; ".join(primary),
            "Secondary outcomes: " + "; ".join(secondary[:10]),
        ]
        if x
    )
    return {
        "id": f"nct:{nct}:{last_update}",
        "source": "clinicaltrials",
        "type": "trial",
        "evidence": "clinical_trial",
        "title": title,
        "abstract": abstract,
        "match_text": " ".join([title, abstract, " ".join(cond.get("keywords", []))]),
        "url": f"https://clinicaltrials.gov/study/{nct}",
        "nct": nct,
        "doi": "",
        "journal": f"ClinicalTrials.gov · {status.get('overallStatus', '')} · {', '.join(design.get('phases', []) or [design.get('studyType', '')])}",
        "published": last_update,
        "authors": [x for x in [pi] if x],
        "last_author": pi,
        "affiliation": pi_aff or sponsor,
        "institutions": [x for x in [pi_aff, sponsor] + collaborators if x][:4],
        "sponsor": sponsor,
        "sponsor_class": sponsor_class,  # INDUSTRY / OTHER(학계·병원) / NIH ...
        "country": {"United States": "USA", "Korea, Republic of": "Korea", "United Kingdom": "UK"}.get(trial_country, trial_country),
        "trial_status": "신규" if is_new else "업데이트",
    }


def collect(kw, start: date, end: date) -> list[dict]:
    term = kw.raw.get("ctgov", {}).get("query_term")
    if not term:
        return []
    return [normalize(st, start) for st in fetch(term, start, end)]
