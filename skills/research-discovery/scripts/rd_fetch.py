#!/usr/bin/env python3
"""Multi-source bibliographic fetcher & normalizer for research-discovery.

Supports:
- openalex   (https://api.openalex.org/works; cursor w/ API key, page w/o key)
- pubmed     (NCBI E-utilities esearch + efetch XML)
- europepmc  (Europe PMC REST search API with cursorMark)
- arxiv      (arXiv Atom API with strict 3.10s spacing)
- local      (Local .ris and .bib BibTeX files)

Features:
- Normalized output schema (references/database-routing.md Section 3).
- Cross-process rate limiting via rd_common.CrossProcessRateLimiter.
- Transparent automatic recalibration when raw hits < 50 (broaden) or > 5,000
  (tighten), with exact before/after metrics logged in queries_log.json.
- Automatic OpenAlex fallback when a secondary API fails (unless --no-fallback).

Python 3.9+ stdlib only.
"""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rd_common import (
    APIRequestError,
    RateLimitError,
    clean_text,
    deduplicate_works,
    http_get_json,
    http_get_text,
    load_env_var,
    make_normalized_work,
    normalize_arxiv_id,
    normalize_doi,
    normalize_pmcid,
    normalize_pmid,
    reconstruct_abstract,
    utc_now_iso,
    write_json,
)

OPENALEX_URL = "https://api.openalex.org/works"
OPENALEX_SELECT = ",".join(
    [
        "id",
        "ids",
        "doi",
        "title",
        "publication_year",
        "cited_by_count",
        "fwci",
        "type",
        "primary_location",
        "authorships",
        "keywords",
        "topics",
        "abstract_inverted_index",
        "open_access",
        "best_oa_location",
        "locations",
    ]
)
PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
EUROPEPMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
ARXIV_URL = "https://export.arxiv.org/api/query"

RECAL_LOW_THRESHOLD = 50
RECAL_HIGH_THRESHOLD = 5000

# Minimal country name -> ISO-2 mapping for extracting countries from PubMed/EPMC affiliations
_COUNTRY_NAME_TO_ISO2: Dict[str, str] = {
    "united states": "US",
    "usa": "US",
    "u.s.a.": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "canada": "CA",
    "australia": "AU",
    "new zealand": "NZ",
    "germany": "DE",
    "france": "FR",
    "netherlands": "NL",
    "sweden": "SE",
    "norway": "NO",
    "denmark": "DK",
    "finland": "FI",
    "switzerland": "CH",
    "austria": "AT",
    "belgium": "BE",
    "ireland": "IE",
    "italy": "IT",
    "spain": "ES",
    "portugal": "PT",
    "poland": "PL",
    "greece": "GR",
    "japan": "JP",
    "south korea": "KR",
    "republic of korea": "KR",
    "china": "CN",
    "taiwan": "TW",
    "hong kong": "HK",
    "singapore": "SG",
    "india": "IN",
    "indonesia": "ID",
    "malaysia": "MY",
    "thailand": "TH",
    "vietnam": "VN",
    "philippines": "PH",
    "pakistan": "PK",
    "bangladesh": "BD",
    "nepal": "NP",
    "sri lanka": "LK",
    "brazil": "BR",
    "mexico": "MX",
    "colombia": "CO",
    "argentina": "AR",
    "chile": "CL",
    "peru": "PE",
    "south africa": "ZA",
    "nigeria": "NG",
    "kenya": "KE",
    "ethiopia": "ET",
    "ghana": "GH",
    "uganda": "UG",
    "tanzania": "TZ",
    "egypt": "EG",
    "morocco": "MA",
    "turkey": "TR",
    "iran": "IR",
    "saudi arabia": "SA",
    "israel": "IL",
    "united arab emirates": "AE",
    "qatar": "QA",
    "russia": "RU",
    "ukraine": "UA",
    "czech republic": "CZ",
    "czechia": "CZ",
    "hungary": "HU",
    "romania": "RO",
    "kenya": "KE",
}


def _extract_countries_from_affiliations(affiliations: Sequence[str]) -> List[str]:
    found: List[str] = []
    seen = set()
    for aff in affiliations:
        low = aff.lower()
        for cname, code in _COUNTRY_NAME_TO_ISO2.items():
            if code in seen:
                continue
            if re.search(rf"\b{re.escape(cname)}\b", low):
                seen.add(code)
                found.append(code)
    return found


def _extract_query_tokens(query: str) -> List[str]:
    """Extracts informative phrases/tokens from a Boolean query for relevance ranking."""
    phrases = re.findall(r'"([^"]+)"', query)
    stripped = re.sub(r'"[^"]+"', " ", query)
    words = [
        w.lower()
        for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}", stripped)
        if w.upper() not in {"AND", "OR", "NOT", "ANDNOT"}
    ]
    out: List[str] = []
    seen = set()
    for tok in [p.strip().lower() for p in phrases if p.strip()] + words:
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _broaden_query_expr(query: str) -> str:
    """Produces a gentler broadened query (unquotes phrases / softens strict AND)."""
    q = query.strip()
    if '"' in q:
        q = q.replace('"', "")
    if re.search(r"\bAND\b", q):
        # Relax multi-clause AND into space-separated keyword matching for broader recall
        q = re.sub(r"\s+\bAND\b\s+", " ", q)
    q = re.sub(r"[()]+", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def _tighten_query_expr(query: str) -> str:
    """Tightens an unquoted space-separated query by joining distinct terms with AND."""
    q = query.strip()
    if re.search(r"\b(AND|OR)\b", q) or '"' in q:
        return q
    tokens = [t for t in q.split() if len(t) > 2]
    if len(tokens) >= 2:
        return " AND ".join(tokens[:6])
    return q


def _score_query_match(work: Dict[str, Any], tokens: Sequence[str]) -> float:
    if not tokens:
        return 1.0
    title_l = (work.get("title") or "").lower()
    abs_l = (work.get("abstract") or "").lower()
    kw_l = " ".join(work.get("keywords") or []).lower()
    score = 0.0
    for tok in tokens:
        if tok in title_l:
            score += 3.0
        if tok in kw_l:
            score += 2.0
        if tok in abs_l:
            score += 1.0
    return score


# ---------------------------------------------------------------------------
# 1. OpenAlex Fetcher
# ---------------------------------------------------------------------------


def _build_openalex_filter(
    query: str,
    year_from: Optional[int],
    year_to: Optional[int],
    types: str,
    language: str,
    use_search_param: bool = False,
    require_abstract: bool = False,
) -> Tuple[str, Optional[str]]:
    parts: List[str] = []
    search_param: Optional[str] = None

    if use_search_param:
        search_param = query
    else:
        parts.append(f"title_and_abstract.search:({query})")

    if year_from is not None and year_to is not None:
        parts.append(f"publication_year:{year_from}-{year_to}")
    elif year_from is not None:
        parts.append(f"publication_year:>{year_from - 1}")
    elif year_to is not None:
        parts.append(f"publication_year:<{year_to + 1}")

    if types and types.lower() != "all":
        parts.append(f"type:{types}")
    if language and language.lower() != "all":
        parts.append(f"language:{language}")
    if require_abstract:
        parts.append("has_abstract:true")

    parts.append("is_retracted:false")
    parts.append("is_paratext:false")
    return ",".join(parts), search_param


def _transform_openalex_work(raw: Dict[str, Any], facet: str) -> Dict[str, Any]:
    ids = raw.get("ids") or {}
    primary_loc = raw.get("primary_location") or {}
    source = primary_loc.get("source") or {}
    journal = source.get("display_name") or ""

    authors: List[str] = []
    countries: List[str] = []
    for auth in raw.get("authorships") or []:
        aname = (auth.get("author") or {}).get("display_name")
        if aname:
            authors.append(aname)
        for cc in auth.get("countries") or []:
            if cc:
                countries.append(cc)
        for inst in auth.get("institutions") or []:
            icc = inst.get("country_code")
            if icc:
                countries.append(icc)

    keywords = [
        kw.get("display_name")
        for kw in (raw.get("keywords") or [])
        if isinstance(kw, dict) and kw.get("display_name")
    ]
    topics = []
    for t in raw.get("topics") or []:
        if isinstance(t, dict) and t.get("display_name"):
            topics.append(
                {
                    "name": t.get("display_name") or "",
                    "subfield": (t.get("subfield") or {}).get("display_name") or "",
                    "field": (t.get("field") or {}).get("display_name") or "",
                    "domain": (t.get("domain") or {}).get("display_name") or "",
                }
            )

    arxiv_id: Optional[str] = None
    doi_raw = raw.get("doi")
    if doi_raw and "10.48550/arxiv." in str(doi_raw).lower():
        arxiv_id = str(doi_raw).lower().split("10.48550/arxiv.", 1)[1]
    if not arxiv_id:
        for loc in raw.get("locations") or []:
            lurl = (loc or {}).get("landing_page_url") or ""
            if "arxiv.org/abs/" in lurl.lower():
                arxiv_id = normalize_arxiv_id(lurl)
                break

    oa = raw.get("open_access") or {}
    best_oa = raw.get("best_oa_location") or {}
    oa_url = oa.get("oa_url") or best_oa.get("pdf_url") or best_oa.get("landing_page_url")

    return make_normalized_work(
        work_id=raw.get("id") or "",
        title=raw.get("title") or "",
        source_db="openalex",
        doi=doi_raw,
        pmid=ids.get("pmid"),
        pmcid=ids.get("pmcid"),
        arxiv_id=arxiv_id,
        publication_year=raw.get("publication_year"),
        cited_by_count=raw.get("cited_by_count", 0),
        fwci=raw.get("fwci"),
        work_type=raw.get("type") or "article",
        journal=journal,
        authors=authors,
        countries=countries,
        keywords=keywords,
        topics=topics,
        abstract=reconstruct_abstract(raw.get("abstract_inverted_index")),
        query_facets=[facet],
        is_oa=bool(oa.get("is_oa", False)),
        oa_url=oa_url,
    )


def _fetch_openalex_pages(
    query: str,
    limit: int,
    facet: str,
    year_from: Optional[int],
    year_to: Optional[int],
    types: str,
    language: str,
    mailto: Optional[str],
    api_key: Optional[str],
    use_search_param: bool = False,
    require_abstract: bool = False,
    probe_only: bool = False,
) -> Tuple[List[Dict[str, Any]], int, Dict[str, Any]]:
    filter_str, search_param = _build_openalex_filter(
        query=query,
        year_from=year_from,
        year_to=year_to,
        types=types,
        language=language,
        use_search_param=use_search_param,
        require_abstract=require_abstract,
    )

    works: List[Dict[str, Any]] = []
    meta_count = 0
    pages_fetched = 0
    cursor: Optional[str] = "*" if api_key else None
    remaining_usd: Optional[str] = None

    while len(works) < limit:
        per_page = 1 if probe_only else min(200, limit - len(works))
        params: Dict[str, Any] = {
            "filter": filter_str,
            "per-page": per_page,
            "select": OPENALEX_SELECT,
        }
        if search_param:
            params["search"] = search_param
        if mailto:
            params["mailto"] = mailto
        if api_key:
            params["api_key"] = api_key
            params["cursor"] = cursor
        else:
            params["page"] = pages_fetched + 1

        data, headers = http_get_json(
            OPENALEX_URL,
            source="openalex",
            params=params,
            has_api_key=bool(api_key),
            mailto=mailto,
        )
        remaining_usd = headers.get("x-ratelimit-remaining-usd", remaining_usd)
        meta = data.get("meta") or {}
        if pages_fetched == 0:
            meta_count = int(meta.get("count") or 0)
        results = data.get("results") or []
        pages_fetched += 1

        if probe_only:
            break

        for item in results:
            works.append(_transform_openalex_work(item, facet=facet))
            if len(works) >= limit:
                break

        if not results or len(results) < per_page:
            break
        if api_key:
            cursor = meta.get("next_cursor")
            if not cursor:
                break
        else:
            if pages_fetched * per_page >= min(meta_count, 10000):
                break

    info = {
        "filter": filter_str,
        "search": search_param,
        "pages_fetched": pages_fetched,
        "remaining_usd": remaining_usd,
    }
    return works, meta_count, info


def fetch_openalex(
    query: str,
    limit: int,
    facet: str,
    year_from: Optional[int],
    year_to: Optional[int],
    types: str,
    language: str,
    mailto: Optional[str],
    api_key: Optional[str],
    recalibrate: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    recal_notes: List[str] = []
    # First page fetch simultaneously yields exact meta_count and up to min(200, limit) works
    # unless recalibration triggers on page 1 count!
    active_query = query
    active_yfrom = year_from
    active_search_param = False
    require_abstract = False

    # Probe hit count first only when recalibration is enabled; wait: on page 1 if we fetch
    # directly and count is in [50, 5000] we save an API call!
    initial_limit = min(limit, 200) if recalibrate else limit
    works, raw_hits, info = _fetch_openalex_pages(
        query=active_query,
        limit=initial_limit,
        facet=facet,
        year_from=active_yfrom,
        year_to=year_to,
        types=types,
        language=language,
        mailto=mailto,
        api_key=api_key,
        use_search_param=False,
        require_abstract=False,
    )
    final_hits = raw_hits

    if recalibrate and raw_hits < RECAL_LOW_THRESHOLD:
        broadened_q = _broaden_query_expr(query)
        relaxed_yfrom = max(2000, year_from - 5) if (year_from is not None and year_from > 2005) else year_from
        cand_works, cand_hits, cand_info = _fetch_openalex_pages(
            query=broadened_q,
            limit=limit,
            facet=facet,
            year_from=relaxed_yfrom,
            year_to=year_to,
            types="all" if cand_is_needed(raw_hits) else types,
            language=language,
            mailto=mailto,
            api_key=api_key,
            use_search_param=True,
            require_abstract=False,
        )
        if cand_hits > raw_hits:
            recal_notes.append(
                f"Auto-broadened (raw hits {raw_hits} < {RECAL_LOW_THRESHOLD}): "
                f"switched to full-text search '{broadened_q}'"
                + (f", relaxed year_from {year_from}->{relaxed_yfrom}" if relaxed_yfrom != year_from else "")
                + f" => {cand_hits} hits."
            )
            works, final_hits, info = cand_works, cand_hits, cand_info
            active_query = broadened_q
            active_yfrom = relaxed_yfrom
            active_search_param = True
        else:
            recal_notes.append(
                f"Attempted auto-broadening (raw hits {raw_hits} < {RECAL_LOW_THRESHOLD}) "
                f"but broadened search yielded {cand_hits} hits; retained original query."
            )
    elif recalibrate and raw_hits > RECAL_HIGH_THRESHOLD:
        tight_q = _tighten_query_expr(query)
        if tight_q != query:
            cand_works, cand_hits, cand_info = _fetch_openalex_pages(
                query=tight_q,
                limit=limit,
                facet=facet,
                year_from=year_from,
                year_to=year_to,
                types=types,
                language=language,
                mailto=mailto,
                api_key=api_key,
                use_search_param=False,
                require_abstract=True,
            )
            if 0 < cand_hits < raw_hits:
                recal_notes.append(
                    f"Auto-tightened (raw hits {raw_hits} > {RECAL_HIGH_THRESHOLD}): "
                    f"tightened query to '{tight_q}' with title_and_abstract.search + has_abstract:true "
                    f"=> {cand_hits} hits (retained top {len(cand_works)} by relevance)."
                )
                works, final_hits, info = cand_works, cand_hits, cand_info
                active_query = tight_q
            else:
                recal_notes.append(
                    f"High hit volume ({raw_hits} > {RECAL_HIGH_THRESHOLD}); retained top {limit} "
                    f"title_and_abstract relevance-ranked works."
                )
        else:
            # Query already uses explicit Boolean/phrase scoping in title_and_abstract.search;
            # avoid redundant slow re-query and rank top works directly.
            if len(works) < limit and raw_hits > len(works):
                works, final_hits, info = _fetch_openalex_pages(
                    query=active_query,
                    limit=limit,
                    facet=facet,
                    year_from=active_yfrom,
                    year_to=year_to,
                    types=types,
                    language=language,
                    mailto=mailto,
                    api_key=api_key,
                    use_search_param=False,
                    require_abstract=True,
                )
            tokens = _extract_query_tokens(query)
            works.sort(
                key=lambda w: (_score_query_match(w, tokens), int(w.get("cited_by_count") or 0)),
                reverse=True,
            )
            recal_notes.append(
                f"High hit volume ({raw_hits} > {RECAL_HIGH_THRESHOLD}) on scoped Boolean query; "
                f"re-ranked by title/abstract query-token density and kept top {min(limit, len(works))} works."
            )
    elif len(works) < limit and raw_hits > len(works):
        # Fetch full requested limit
        works, final_hits, info = _fetch_openalex_pages(
            query=active_query,
            limit=limit,
            facet=facet,
            year_from=active_yfrom,
            year_to=year_to,
            types=types,
            language=language,
            mailto=mailto,
            api_key=api_key,
            use_search_param=active_search_param,
            require_abstract=require_abstract,
        )

    log_entry = {
        "source": "openalex",
        "facet": facet,
        "original_query": query,
        "effective_query": active_query,
        "raw_hit_count": raw_hits,
        "effective_hit_count": final_hits,
        "fetched_count": len(works),
        "recalibration_notes": recal_notes,
        "api_details": info,
    }
    return works, log_entry


def cand_is_needed(raw_hits: int) -> bool:
    return raw_hits < 15


# ---------------------------------------------------------------------------
# 2. PubMed E-utilities Fetcher
# ---------------------------------------------------------------------------


def _parse_pubmed_xml(xml_text: str, facet: str) -> List[Dict[str, Any]]:
    works: List[Dict[str, Any]] = []
    root = ET.fromstring(xml_text)
    for art in root.findall(".//PubmedArticle"):
        pmid_el = art.find(".//MedlineCitation/PMID")
        pmid = normalize_pmid(pmid_el.text if pmid_el is not None else None)
        article = art.find(".//MedlineCitation/Article")
        if article is None:
            continue

        title_el = article.find("ArticleTitle")
        title = clean_text("".join(title_el.itertext()) if title_el is not None else "")

        # Publication year
        pub_year: Optional[int] = None
        for yp in [
            ".//Journal/JournalIssue/PubDate/Year",
            ".//Journal/JournalIssue/PubDate/MedlineDate",
            ".//ArticleDate/Year",
        ]:
            el = article.find(yp)
            if el is not None and el.text:
                m = re.search(r"(19|20)\d{2}", el.text)
                if m:
                    pub_year = int(m.group(0))
                    break

        journal_el = article.find(".//Journal/Title")
        journal = clean_text(journal_el.text if journal_el is not None else "")

        # Abstract (supports structured Label sections)
        abs_parts: List[str] = []
        for ab in article.findall(".//Abstract/AbstractText"):
            txt = clean_text("".join(ab.itertext()))
            if not txt:
                continue
            label = ab.attrib.get("Label")
            abs_parts.append(f"{label}: {txt}" if label else txt)
        abstract = " ".join(abs_parts)

        # Authors & affiliations
        authors: List[str] = []
        affiliations: List[str] = []
        for au in article.findall(".//AuthorList/Author"):
            fore = clean_text(au.findtext("ForeName"))
            last = clean_text(au.findtext("LastName"))
            coll = clean_text(au.findtext("CollectiveName"))
            if last and fore:
                authors.append(f"{fore} {last}")
            elif last:
                authors.append(last)
            elif coll:
                authors.append(coll)
            for af in au.findall(".//AffiliationInfo/Affiliation"):
                if af.text:
                    affiliations.append(af.text)

        # Keywords + MeSH descriptors
        keywords: List[str] = []
        for kw in art.findall(".//MedlineCitation/KeywordList/Keyword"):
            txt = clean_text("".join(kw.itertext()))
            if txt:
                keywords.append(txt)
        for mh in art.findall(".//MedlineCitation/MeshHeadingList/MeshHeading/DescriptorName"):
            txt = clean_text(mh.text)
            if txt:
                keywords.append(txt)

        # Article IDs (DOI, PMCID)
        doi: Optional[str] = None
        pmcid: Optional[str] = None
        for aid in art.findall(".//PubmedData/ArticleIdList/ArticleId"):
            id_type = (aid.attrib.get("IdType") or "").lower()
            if id_type == "doi" and aid.text:
                doi = normalize_doi(aid.text)
            elif id_type == "pmc" and aid.text:
                pmcid = normalize_pmcid(aid.text)

        pub_types = [clean_text(pt.text).lower() for pt in article.findall(".//PublicationTypeList/PublicationType") if pt.text]
        work_type = "review" if any("review" in pt for pt in pub_types) else "article"
        oa_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/" if pmcid else None

        works.append(
            make_normalized_work(
                work_id=f"PMID:{pmid}" if pmid else (f"doi:{doi}" if doi else title[:60]),
                title=title,
                source_db="pubmed",
                doi=doi,
                pmid=pmid,
                pmcid=pmcid,
                publication_year=pub_year,
                cited_by_count=0,
                work_type=work_type,
                journal=journal,
                authors=authors,
                countries=_extract_countries_from_affiliations(affiliations),
                keywords=keywords,
                topics=[],
                abstract=abstract,
                query_facets=[facet],
                is_oa=bool(pmcid),
                oa_url=oa_url,
            )
        )
    return works


def _pubmed_esearch(
    term: str,
    retmax: int,
    year_from: Optional[int],
    year_to: Optional[int],
    api_key: Optional[str],
    mailto: Optional[str],
) -> Tuple[List[str], int]:
    params: Dict[str, Any] = {
        "db": "pubmed",
        "term": term,
        "retmax": retmax,
        "retmode": "json",
        "sort": "relevance",
    }
    if year_from is not None or year_to is not None:
        params["datetype"] = "pdat"
        params["mindate"] = f"{year_from or 1900}/01/01"
        params["maxdate"] = f"{year_to or 2100}/12/31"
    if api_key:
        params["api_key"] = api_key
    if mailto:
        params["email"] = mailto
    data, _ = http_get_json(
        PUBMED_ESEARCH_URL,
        source="pubmed",
        params=params,
        has_api_key=bool(api_key),
        mailto=mailto,
    )
    es = data.get("esearchresult") or {}
    return list(es.get("idlist") or []), int(es.get("count") or 0)


def fetch_pubmed(
    query: str,
    limit: int,
    facet: str,
    year_from: Optional[int],
    year_to: Optional[int],
    mailto: Optional[str],
    api_key: Optional[str],
    recalibrate: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    recal_notes: List[str] = []
    active_query = query
    active_yfrom = year_from

    pmids, raw_hits = _pubmed_esearch(active_query, limit, active_yfrom, year_to, api_key, mailto)
    final_hits = raw_hits

    if recalibrate and raw_hits < RECAL_LOW_THRESHOLD:
        broad_q = _broaden_query_expr(query)
        relaxed_yfrom = max(2000, year_from - 5) if (year_from is not None and year_from > 2005) else year_from
        cand_ids, cand_hits = _pubmed_esearch(broad_q, limit, relaxed_yfrom, year_to, api_key, mailto)
        if cand_hits > raw_hits:
            recal_notes.append(
                f"Auto-broadened PubMed (raw hits {raw_hits} < {RECAL_LOW_THRESHOLD}): "
                f"'{broad_q}' (year_from={relaxed_yfrom}) => {cand_hits} hits."
            )
            pmids, final_hits = cand_ids, cand_hits
            active_query, active_yfrom = broad_q, relaxed_yfrom
    elif recalibrate and raw_hits > RECAL_HIGH_THRESHOLD:
        tight_q = f"({query}) AND hasabstract[text]"
        cand_ids, cand_hits = _pubmed_esearch(tight_q, limit, year_from, year_to, api_key, mailto)
        if 0 < cand_hits <= raw_hits:
            recal_notes.append(
                f"Auto-tightened PubMed (raw hits {raw_hits} > {RECAL_HIGH_THRESHOLD}): "
                f"added hasabstract[text] => {cand_hits} hits."
            )
            pmids, final_hits = cand_ids, cand_hits
            active_query = tight_q

    works: List[Dict[str, Any]] = []
    batch_size = 100
    for start in range(0, min(len(pmids), limit), batch_size):
        chunk = pmids[start : start + batch_size]
        params: Dict[str, Any] = {
            "db": "pubmed",
            "id": ",".join(chunk),
            "retmode": "xml",
        }
        if api_key:
            params["api_key"] = api_key
        if mailto:
            params["email"] = mailto
        xml_text, _ = http_get_text(
            PUBMED_EFETCH_URL,
            source="pubmed",
            params=params,
            has_api_key=bool(api_key),
            mailto=mailto,
        )
        works.extend(_parse_pubmed_xml(xml_text, facet=facet))

    return works[:limit], {
        "source": "pubmed",
        "facet": facet,
        "original_query": query,
        "effective_query": active_query,
        "raw_hit_count": raw_hits,
        "effective_hit_count": final_hits,
        "fetched_count": len(works[:limit]),
        "recalibration_notes": recal_notes,
    }


# ---------------------------------------------------------------------------
# 3. Europe PMC Fetcher
# ---------------------------------------------------------------------------


def _build_epmc_query(query: str, year_from: Optional[int], year_to: Optional[int], has_abstract: bool = False) -> str:
    q = f"({query})"
    if year_from is not None or year_to is not None:
        yf = year_from or 1900
        yt = year_to or 2100
        q += f" AND (FIRST_PDATE:[{yf}-01-01 TO {yt}-12-31])"
    if has_abstract:
        q += " AND HAS_ABSTRACT:Y"
    return q


def _fetch_epmc_pages(
    epmc_query: str,
    limit: int,
    facet: str,
    mailto: Optional[str],
) -> Tuple[List[Dict[str, Any]], int]:
    works: List[Dict[str, Any]] = []
    cursor = "*"
    hit_count = 0
    page = 0

    while len(works) < limit:
        page_size = min(100, limit - len(works))
        params = {
            "query": epmc_query,
            "format": "json",
            "resultType": "core",
            "pageSize": page_size,
            "cursorMark": cursor,
        }
        data, _ = http_get_json(EUROPEPMC_URL, source="europepmc", params=params, mailto=mailto)
        if page == 0:
            hit_count = int(data.get("hitCount") or 0)
        results = (data.get("resultList") or {}).get("result") or []
        page += 1
        if not results:
            break

        for r in results:
            pmid = normalize_pmid(r.get("pmid"))
            pmcid = normalize_pmcid(r.get("pmcid"))
            doi = normalize_doi(r.get("doi"))
            rid = r.get("id") or pmid or pmcid or doi or ""

            authors: List[str] = []
            affiliations: List[str] = []
            for au in ((r.get("authorList") or {}).get("author") or []):
                fn = au.get("fullName") or " ".join(
                    x for x in [au.get("firstName"), au.get("lastName")] if x
                )
                if fn:
                    authors.append(fn)
                for aff_item in ((au.get("authorAffiliationDetailsList") or {}).get("authorAffiliation") or []):
                    if isinstance(aff_item, dict) and aff_item.get("affiliation"):
                        affiliations.append(aff_item["affiliation"])
                if au.get("affiliation"):
                    affiliations.append(au["affiliation"])

            keywords: List[str] = []
            for kw in ((r.get("keywordList") or {}).get("keyword") or []):
                if kw:
                    keywords.append(str(kw))
            for mh in ((r.get("meshHeadingList") or {}).get("meshHeading") or []):
                if isinstance(mh, dict) and mh.get("descriptorName"):
                    keywords.append(str(mh["descriptorName"]))

            journal = ((r.get("journalInfo") or {}).get("journal") or {}).get("title") or r.get("journalTitle") or ""
            is_oa = str(r.get("isOpenAccess") or "").upper() == "Y"
            oa_url = None
            for ft in ((r.get("fullTextUrlList") or {}).get("fullTextUrl") or []):
                if isinstance(ft, dict) and ft.get("url"):
                    if str(ft.get("availabilityCode") or "").upper() == "OA":
                        oa_url = ft["url"]
                        break
                    if not oa_url:
                        oa_url = ft["url"]

            pub_types = [str(pt).lower() for pt in ((r.get("pubTypeList") or {}).get("pubType") or [])]
            work_type = "review" if any("review" in pt for pt in pub_types) else "article"

            works.append(
                make_normalized_work(
                    work_id=f"EPMC:{rid}",
                    title=r.get("title") or "",
                    source_db="europepmc",
                    doi=doi,
                    pmid=pmid,
                    pmcid=pmcid,
                    publication_year=r.get("pubYear"),
                    cited_by_count=r.get("citedByCount", 0),
                    work_type=work_type,
                    journal=journal,
                    authors=authors,
                    countries=_extract_countries_from_affiliations(affiliations),
                    keywords=keywords,
                    topics=[],
                    abstract=r.get("abstractText") or "",
                    query_facets=[facet],
                    is_oa=is_oa,
                    oa_url=oa_url,
                )
            )
            if len(works) >= limit:
                break

        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == cursor or len(results) < page_size:
            break
        cursor = next_cursor

    return works, hit_count


def fetch_europepmc(
    query: str,
    limit: int,
    facet: str,
    year_from: Optional[int],
    year_to: Optional[int],
    mailto: Optional[str],
    recalibrate: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    recal_notes: List[str] = []
    active_query = query
    epmc_q = _build_epmc_query(active_query, year_from, year_to, has_abstract=False)
    works, raw_hits = _fetch_epmc_pages(epmc_q, min(limit, 100) if recalibrate else limit, facet, mailto)
    final_hits = raw_hits

    if recalibrate and raw_hits < RECAL_LOW_THRESHOLD:
        broad_q = _broaden_query_expr(query)
        relaxed_yfrom = max(2000, year_from - 5) if (year_from is not None and year_from > 2005) else year_from
        cand_epmc_q = _build_epmc_query(broad_q, relaxed_yfrom, year_to, has_abstract=False)
        cand_works, cand_hits = _fetch_epmc_pages(cand_epmc_q, limit, facet, mailto)
        if cand_hits > raw_hits:
            recal_notes.append(
                f"Auto-broadened Europe PMC (raw hits {raw_hits} < {RECAL_LOW_THRESHOLD}): "
                f"'{broad_q}' => {cand_hits} hits."
            )
            works, final_hits, active_query = cand_works, cand_hits, broad_q
    elif recalibrate and raw_hits > RECAL_HIGH_THRESHOLD:
        tight_epmc_q = _build_epmc_query(f"TITLE_ABS:({query})", year_from, year_to, has_abstract=True)
        cand_works, cand_hits = _fetch_epmc_pages(tight_epmc_q, limit, facet, mailto)
        if 0 < cand_hits < raw_hits:
            recal_notes.append(
                f"Auto-tightened Europe PMC (raw hits {raw_hits} > {RECAL_HIGH_THRESHOLD}): "
                f"scoped to TITLE_ABS + HAS_ABSTRACT:Y => {cand_hits} hits."
            )
            works, final_hits = cand_works, cand_hits
    elif len(works) < limit and raw_hits > len(works):
        works, final_hits = _fetch_epmc_pages(epmc_q, limit, facet, mailto)

    return works[:limit], {
        "source": "europepmc",
        "facet": facet,
        "original_query": query,
        "effective_query": active_query,
        "raw_hit_count": raw_hits,
        "effective_hit_count": final_hits,
        "fetched_count": len(works[:limit]),
        "recalibration_notes": recal_notes,
    }


# ---------------------------------------------------------------------------
# 4. arXiv Atom Fetcher (Strict 3.10s rate limit)
# ---------------------------------------------------------------------------

_ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
    "arxiv": "http://arxiv.org/schemas/atom",
}


def _to_arxiv_search_query(query: str, field_prefix: str = "all") -> str:
    """Translates a generic Boolean query into arXiv query syntax safely."""
    q = query.strip()
    if any(p in q for p in ("all:", "ti:", "abs:", "cat:", "au:")):
        return q
    # Tokenize into quoted phrases, parens, Boolean ops, and bare words
    parts = re.findall(r'"[^"]+"|\(|\)|\bANDNOT\b|\bAND\b|\bOR\b|[^\s()]+', q)
    out: List[str] = []
    for tok in parts:
        if tok in {"(", ")", "AND", "OR", "ANDNOT"}:
            out.append(tok)
        elif tok.upper() == "NOT":
            out.append("ANDNOT")
        elif tok.startswith('"') and tok.endswith('"'):
            out.append(f"{field_prefix}:{tok}")
        else:
            out.append(f"{field_prefix}:{tok}")
    return " ".join(out)


def _fetch_arxiv_pages(
    arxiv_query: str,
    limit: int,
    facet: str,
    year_from: Optional[int],
    year_to: Optional[int],
    mailto: Optional[str],
) -> Tuple[List[Dict[str, Any]], int]:
    works: List[Dict[str, Any]] = []
    total_results = 0
    start = 0
    max_pages = 3 if (year_from or year_to) else 2
    pages = 0

    while len(works) < limit and pages < max_pages:
        batch = min(100, max(limit - len(works), 50 if (year_from or year_to) else limit - len(works)))
        params = {
            "search_query": arxiv_query,
            "start": start,
            "max_results": batch,
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        xml_text, _ = http_get_text(ARXIV_URL, source="arxiv", params=params, mailto=mailto)
        root = ET.fromstring(xml_text)
        if pages == 0:
            tot_el = root.find("opensearch:totalResults", _ATOM_NS)
            total_results = int(tot_el.text) if (tot_el is not None and tot_el.text and tot_el.text.isdigit()) else 0
        entries = root.findall("atom:entry", _ATOM_NS)
        pages += 1
        if not entries:
            break

        for entry in entries:
            raw_id = entry.findtext("atom:id", default="", namespaces=_ATOM_NS)
            arxiv_id = normalize_arxiv_id(raw_id, strip_version=True)
            title = clean_text(entry.findtext("atom:title", default="", namespaces=_ATOM_NS))
            abstract = clean_text(entry.findtext("atom:summary", default="", namespaces=_ATOM_NS))
            published = entry.findtext("atom:published", default="", namespaces=_ATOM_NS)
            pub_year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None

            if year_from is not None and pub_year is not None and pub_year < year_from:
                continue
            if year_to is not None and pub_year is not None and pub_year > year_to:
                continue

            authors = [
                clean_text(a.findtext("atom:name", default="", namespaces=_ATOM_NS))
                for a in entry.findall("atom:author", _ATOM_NS)
            ]
            cats = [
                c.attrib.get("term", "")
                for c in entry.findall("atom:category", _ATOM_NS)
                if c.attrib.get("term")
            ]
            pcat_el = entry.find("arxiv:primary_category", _ATOM_NS)
            pcat = pcat_el.attrib.get("term", "") if pcat_el is not None else (cats[0] if cats else "")
            topics = [{"name": pcat, "subfield": pcat, "field": "arXiv", "domain": "Preprint"}] if pcat else []

            doi = normalize_doi(entry.findtext("arxiv:doi", default="", namespaces=_ATOM_NS))
            journal = clean_text(entry.findtext("arxiv:journal_ref", default="", namespaces=_ATOM_NS)) or "arXiv"

            pdf_url = None
            for lk in entry.findall("atom:link", _ATOM_NS):
                if lk.attrib.get("title") == "pdf" or lk.attrib.get("type") == "application/pdf":
                    pdf_url = lk.attrib.get("href")
                    break
            if not pdf_url and arxiv_id:
                pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

            works.append(
                make_normalized_work(
                    work_id=f"arXiv:{arxiv_id}" if arxiv_id else raw_id,
                    title=title,
                    source_db="arxiv",
                    doi=doi,
                    arxiv_id=arxiv_id,
                    publication_year=pub_year,
                    cited_by_count=0,
                    work_type="preprint",
                    journal=journal,
                    authors=authors,
                    countries=[],
                    keywords=cats,
                    topics=topics,
                    abstract=abstract,
                    query_facets=[facet],
                    is_oa=True,
                    oa_url=pdf_url,
                )
            )
            if len(works) >= limit:
                break

        start += len(entries)
        if len(entries) < batch or start >= total_results:
            break

    return works, total_results


def fetch_arxiv(
    query: str,
    limit: int,
    facet: str,
    year_from: Optional[int],
    year_to: Optional[int],
    mailto: Optional[str],
    recalibrate: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    recal_notes: List[str] = []
    active_q = _to_arxiv_search_query(query, field_prefix="all")
    works, raw_hits = _fetch_arxiv_pages(active_q, limit, facet, year_from, year_to, mailto)
    final_hits = raw_hits

    if recalibrate and raw_hits < RECAL_LOW_THRESHOLD:
        broad_raw = _broaden_query_expr(query)
        broad_arxiv = _to_arxiv_search_query(broad_raw, field_prefix="all")
        if broad_arxiv != active_q:
            cand_works, cand_hits = _fetch_arxiv_pages(broad_arxiv, limit, facet, year_from, year_to, mailto)
            if cand_hits > raw_hits:
                recal_notes.append(
                    f"Auto-broadened arXiv (raw hits {raw_hits} < {RECAL_LOW_THRESHOLD}): "
                    f"'{broad_arxiv}' => {cand_hits} hits."
                )
                works, final_hits, active_q = cand_works, cand_hits, broad_arxiv
    elif recalibrate and raw_hits > RECAL_HIGH_THRESHOLD:
        tight_arxiv = _to_arxiv_search_query(query, field_prefix="abs")
        if tight_arxiv != active_q:
            cand_works, cand_hits = _fetch_arxiv_pages(tight_arxiv, limit, facet, year_from, year_to, mailto)
            if 0 < cand_hits < raw_hits:
                recal_notes.append(
                    f"Auto-tightened arXiv (raw hits {raw_hits} > {RECAL_HIGH_THRESHOLD}): "
                    f"scoped to abstract '{tight_arxiv}' => {cand_hits} hits."
                )
                works, final_hits, active_q = cand_works, cand_hits, tight_arxiv

    return works[:limit], {
        "source": "arxiv",
        "facet": facet,
        "original_query": query,
        "effective_query": active_q,
        "raw_hit_count": raw_hits,
        "effective_hit_count": final_hits,
        "fetched_count": len(works[:limit]),
        "recalibration_notes": recal_notes,
    }


# ---------------------------------------------------------------------------
# 5. Local RIS & BibTeX Parsers (Pure Stdlib)
# ---------------------------------------------------------------------------


def parse_ris_file(path: Path, facet: str = "local") -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    records: List[Dict[str, Any]] = []
    cur: Dict[str, List[str]] = {}
    last_tag: Optional[str] = None
    tag_re = re.compile(r"^([A-Z0-9]{2})\s{1,2}-\s?(.*)$")

    def flush(rec: Dict[str, List[str]], idx: int) -> Optional[Dict[str, Any]]:
        if not rec:
            return None
        title = " ".join(rec.get("TI") or rec.get("T1") or []).strip()
        if not title:
            return None
        authors = rec.get("AU") or rec.get("A1") or []
        journal = " ".join(rec.get("JO") or rec.get("JF") or rec.get("T2") or []).strip()
        abstract = " ".join(rec.get("AB") or rec.get("N2") or []).strip()
        doi = normalize_doi((rec.get("DO") or [None])[0])
        url = (rec.get("UR") or rec.get("L1") or [None])[0]
        if not doi and url and "doi.org/" in url.lower():
            doi = normalize_doi(url)
        pmid = normalize_pmid((rec.get("AN") or [None])[0]) if any("pubmed" in u.lower() for u in (rec.get("UR") or [])) else None
        arxiv_id = None
        for u in rec.get("UR") or []:
            if "arxiv.org/" in u.lower():
                arxiv_id = normalize_arxiv_id(u, strip_version=True)
                break
        py_raw = " ".join(rec.get("PY") or rec.get("Y1") or rec.get("DA") or [])
        ym = re.search(r"(19|20)\d{2}", py_raw)
        pub_year = int(ym.group(0)) if ym else None
        keywords = list(rec.get("KW") or [])
        ty = ((rec.get("TY") or ["JOUR"])[0]).upper()
        work_type = "article" if ty in {"JOUR", "EJOUR"} else ty.lower()
        wid = f"local:ris:{path.stem}:{idx}"
        if doi:
            wid = f"https://doi.org/{doi}"
        return make_normalized_work(
            work_id=wid,
            title=title,
            source_db="local",
            doi=doi,
            pmid=pmid,
            arxiv_id=arxiv_id,
            publication_year=pub_year,
            cited_by_count=0,
            work_type=work_type,
            journal=journal,
            authors=authors,
            keywords=keywords,
            abstract=abstract,
            query_facets=[facet],
            is_oa=bool(url),
            oa_url=url,
        )

    rec_idx = 0
    for line in text.splitlines():
        m = tag_re.match(line)
        if m:
            tag, val = m.group(1), m.group(2).strip()
            if tag == "ER":
                rec_idx += 1
                item = flush(cur, rec_idx)
                if item:
                    records.append(item)
                cur = {}
                last_tag = None
            else:
                cur.setdefault(tag, []).append(val)
                last_tag = tag
        elif last_tag and line.strip():
            cur[last_tag][-1] = (cur[last_tag][-1] + " " + line.strip()).strip()
    if cur:
        rec_idx += 1
        item = flush(cur, rec_idx)
        if item:
            records.append(item)
    return records


def _strip_bibtex_braces(val: str) -> str:
    s = val.strip()
    while (s.startswith("{") and s.endswith("}")) or (s.startswith('"') and s.endswith('"')):
        s = s[1:-1].strip()
    s = s.replace("{", "").replace("}", "")
    return clean_text(s)


def parse_bibtex_file(path: Path, facet: str = "local") -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    records: List[Dict[str, Any]] = []
    # Find @type{key, ...} using brace depth tracking
    i = 0
    n = len(text)
    rec_idx = 0

    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        m = re.match(r"@([A-Za-z]+)\s*([{(])", text[at:])
        if not m:
            i = at + 1
            continue
        entry_type = m.group(1).lower()
        open_ch = m.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        pos = at + m.end()
        depth = 1
        start_body = pos
        while pos < n and depth > 0:
            ch = text[pos]
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
            pos += 1
        body = text[start_body : pos - 1].strip()
        i = pos

        if entry_type in {"comment", "preamble", "string"}:
            continue
        comma = body.find(",")
        if comma == -1:
            continue
        cite_key = body[:comma].strip()
        fields_str = body[comma + 1 :]

        # Parse key = value pairs cleanly respecting nested braces and quotes
        fields: Dict[str, str] = {}
        kpos = 0
        flen = len(fields_str)
        while kpos < flen:
            km = re.match(r"\s*([A-Za-z0-9_-]+)\s*=\s*", fields_str[kpos:])
            if not km:
                kpos += 1
                continue
            fname = km.group(1).lower()
            vpos = kpos + km.end()
            if vpos >= flen:
                break
            if fields_str[vpos] == "{":
                bdepth = 1
                vstart = vpos + 1
                vpos += 1
                while vpos < flen and bdepth > 0:
                    if fields_str[vpos] == "{":
                        bdepth += 1
                    elif fields_str[vpos] == "}":
                        bdepth -= 1
                    vpos += 1
                fval = fields_str[vstart : vpos - 1]
            elif fields_str[vpos] == '"':
                vstart = vpos + 1
                vpos += 1
                while vpos < flen:
                    if fields_str[vpos] == '"' and fields_str[vpos - 1] != "\\":
                        break
                    vpos += 1
                fval = fields_str[vstart:vpos]
                vpos += 1
            else:
                vstart = vpos
                while vpos < flen and fields_str[vpos] not in ",\r\n":
                    vpos += 1
                fval = fields_str[vstart:vpos]
            fields[fname] = _strip_bibtex_braces(fval)
            # Advance past trailing comma
            while vpos < flen and fields_str[vpos] in " \t\r\n,#":
                vpos += 1
            kpos = vpos

        title = fields.get("title", "")
        if not title:
            continue
        rec_idx += 1
        authors_raw = fields.get("author", "")
        authors = [clean_text(a) for a in re.split(r"\s+and\s+", authors_raw, flags=re.I) if a.strip()]
        ym = re.search(r"(19|20)\d{2}", fields.get("year", ""))
        pub_year = int(ym.group(0)) if ym else None
        doi = normalize_doi(fields.get("doi"))
        pmid = normalize_pmid(fields.get("pmid"))
        arxiv_id = normalize_arxiv_id(fields.get("eprint"), strip_version=True) if (
            "arxiv" in fields.get("archiveprefix", "").lower() or "arxiv" in fields.get("journal", "").lower()
        ) else None
        kw_raw = fields.get("keywords") or fields.get("author_keywords") or ""
        keywords = [clean_text(k) for k in re.split(r"[;,]", kw_raw) if k.strip()]
        journal = fields.get("journal") or fields.get("booktitle") or ""
        url = fields.get("url") or None
        wid = f"https://doi.org/{doi}" if doi else f"local:bib:{cite_key or rec_idx}"

        records.append(
            make_normalized_work(
                work_id=wid,
                title=title,
                source_db="local",
                doi=doi,
                pmid=pmid,
                arxiv_id=arxiv_id,
                publication_year=pub_year,
                cited_by_count=0,
                work_type="article" if entry_type == "article" else entry_type,
                journal=journal,
                authors=authors,
                keywords=keywords,
                abstract=fields.get("abstract", ""),
                query_facets=[facet],
                is_oa=bool(url),
                oa_url=url,
            )
        )
    return records


def fetch_local_files(
    files: Sequence[Path],
    query: Optional[str],
    limit: int,
    facet: str,
    year_from: Optional[int],
    year_to: Optional[int],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    raw_works: List[Dict[str, Any]] = []
    file_stats: List[Dict[str, Any]] = []
    for fpath in files:
        p = Path(fpath)
        if not p.exists():
            raise FileNotFoundError(f"Local bibliographic file not found: {p}")
        ext = p.suffix.lower()
        if ext == ".ris":
            recs = parse_ris_file(p, facet=facet)
        elif ext in {".bib", ".bibtex"}:
            recs = parse_bibtex_file(p, facet=facet)
        else:
            raise ValueError(f"Unsupported local file extension '{ext}' for {p} (expected .ris or .bib)")
        raw_works.extend(recs)
        file_stats.append({"file": str(p), "parsed_records": len(recs)})

    filtered: List[Dict[str, Any]] = []
    tokens = _extract_query_tokens(query) if (query and query.strip() not in {"", "*"}) else []
    for w in raw_works:
        py = w.get("publication_year")
        if year_from is not None and py is not None and py < year_from:
            continue
        if year_to is not None and py is not None and py > year_to:
            continue
        if tokens and _score_query_match(w, tokens) <= 0.0:
            continue
        filtered.append(w)

    if tokens:
        filtered.sort(key=lambda w: _score_query_match(w, tokens), reverse=True)

    return filtered[:limit], {
        "source": "local",
        "facet": facet,
        "original_query": query or "*",
        "effective_query": query or "*",
        "raw_hit_count": len(raw_works),
        "effective_hit_count": len(filtered),
        "fetched_count": len(filtered[:limit]),
        "files": file_stats,
        "recalibration_notes": [],
    }


# ---------------------------------------------------------------------------
# Subcommand Entrypoint: run(args)
# ---------------------------------------------------------------------------


def _load_query_specs(args: argparse.Namespace) -> List[Dict[str, Any]]:
    if args.queries_file:
        qpath = Path(args.queries_file)
        if not qpath.exists():
            raise FileNotFoundError(f"Queries file not found: {qpath}")
        raw = json.loads(qpath.read_text(encoding="utf-8"))
        specs: List[Dict[str, Any]] = []
        if isinstance(raw, dict):
            for facet, expr in raw.items():
                specs.append({"facet": str(facet), "query": str(expr), "limit": args.limit})
        elif isinstance(raw, list):
            for idx, item in enumerate(raw, 1):
                if isinstance(item, dict) and item.get("query"):
                    specs.append(
                        {
                            "facet": str(item.get("facet") or f"facet_{idx}"),
                            "query": str(item["query"]),
                            "limit": int(item.get("limit") or args.limit),
                        }
                    )
        else:
            raise ValueError("--queries-file must contain a JSON list of {facet, query} or object {facet: query}")
        if not specs:
            raise ValueError("--queries-file contained no valid queries")
        return specs

    if args.source == "local":
        return [{"facet": args.facet, "query": args.query or "*", "limit": args.limit}]

    if not args.query or not args.query.strip():
        raise ValueError(f"--query (or --queries-file) is required for --source {args.source}")
    return [{"facet": args.facet, "query": args.query.strip(), "limit": args.limit}]


def run(args: argparse.Namespace) -> int:
    source = args.source.lower().strip()
    if source == "local" and not args.local_file:
        raise ValueError("--local-file PATH is required when --source local is selected")

    mailto = load_env_var("OPENALEX_MAILTO", args.mailto)
    oa_key = load_env_var("OPENALEX_API_KEY", args.api_key if source == "openalex" else None)
    ncbi_key = load_env_var("NCBI_API_KEY", args.api_key if source == "pubmed" else None)
    recalibrate = not bool(getattr(args, "no_recalibrate", False))
    allow_fallback = not bool(getattr(args, "no_fallback", False))

    specs = _load_query_specs(args)
    all_works: List[Dict[str, Any]] = []
    query_logs: List[Dict[str, Any]] = []
    recal_notes_all: List[str] = []
    fallback_used = False

    for spec in specs:
        q = spec["query"]
        facet = spec["facet"]
        qlimit = spec["limit"]

        if source == "local":
            works, log_entry = fetch_local_files(
                files=args.local_file,
                query=q,
                limit=qlimit,
                facet=facet,
                year_from=args.year_from,
                year_to=args.year_to,
            )
        elif source == "openalex":
            works, log_entry = fetch_openalex(
                query=q,
                limit=qlimit,
                facet=facet,
                year_from=args.year_from,
                year_to=args.year_to,
                types=args.types,
                language=args.language,
                mailto=mailto,
                api_key=oa_key,
                recalibrate=recalibrate,
            )
        else:
            try:
                if source == "pubmed":
                    works, log_entry = fetch_pubmed(
                        query=q,
                        limit=qlimit,
                        facet=facet,
                        year_from=args.year_from,
                        year_to=args.year_to,
                        mailto=mailto,
                        api_key=ncbi_key,
                        recalibrate=recalibrate,
                    )
                elif source == "europepmc":
                    works, log_entry = fetch_europepmc(
                        query=q,
                        limit=qlimit,
                        facet=facet,
                        year_from=args.year_from,
                        year_to=args.year_to,
                        mailto=mailto,
                        recalibrate=recalibrate,
                    )
                elif source == "arxiv":
                    works, log_entry = fetch_arxiv(
                        query=q,
                        limit=qlimit,
                        facet=facet,
                        year_from=args.year_from,
                        year_to=args.year_to,
                        mailto=mailto,
                        recalibrate=recalibrate,
                    )
                else:
                    raise ValueError(f"Unsupported source: {source}")
            except (RateLimitError, APIRequestError) as exc:
                if not allow_fallback:
                    raise
                fallback_used = True
                note = f"Secondary source '{source}' failed ({exc}); fell back transparently to OpenAlex."
                recal_notes_all.append(note)
                works, log_entry = fetch_openalex(
                    query=q,
                    limit=qlimit,
                    facet=facet,
                    year_from=args.year_from,
                    year_to=args.year_to,
                    types=args.types,
                    language=args.language,
                    mailto=mailto,
                    api_key=oa_key,
                    recalibrate=recalibrate,
                )
                log_entry["fallback_from"] = source
                log_entry["fallback_reason"] = str(exc)

        all_works.extend(works)
        query_logs.append(log_entry)
        recal_notes_all.extend(log_entry.get("recalibration_notes") or [])

    # Optional supplemental local file merge alongside API fetch
    if source != "local" and args.local_file:
        l_works, l_log = fetch_local_files(
            files=args.local_file,
            query=None,
            limit=args.limit,
            facet="local_supplement",
            year_from=args.year_from,
            year_to=args.year_to,
        )
        all_works.extend(l_works)
        query_logs.append(l_log)

    deduped, dedup_stats = deduplicate_works(all_works)
    # Enforce explicit --limit deterministically
    deduped.sort(
        key=lambda w: (
            -(w.get("publication_year") or 0),
            -(w.get("cited_by_count") or 0),
            w.get("id") or "",
        )
    )
    final_works = deduped[: args.limit]

    years_present = [w["publication_year"] for w in final_works if isinstance(w.get("publication_year"), int)]
    year_range = [
        args.year_from if args.year_from is not None else (min(years_present) if years_present else None),
        args.year_to if args.year_to is not None else (max(years_present) if years_present else None),
    ]
    generated_at = utc_now_iso()

    if args.query:
        query_label = args.query
    elif args.queries_file:
        query_label = f"queries_file:{args.queries_file}"
    elif args.local_file:
        query_label = "local:" + ",".join(Path(p).name for p in args.local_file)
    else:
        query_label = "*"

    corpus_payload = {
        "metadata": {
            "generated_at": generated_at,
            "source": "openalex" if fallback_used else source,
            "requested_source": source,
            "query": query_label,
            "year_range": year_range,
            "requested_limit": args.limit,
            "total_works": len(final_works),
            "fallback_used": fallback_used,
            "recalibration_notes": recal_notes_all,
        },
        "works": final_works,
    }
    out_path = write_json(args.output, corpus_payload)

    log_path = args.log_output or (out_path.parent / "queries_log.json")
    log_payload = {
        "generated_at": generated_at,
        "requested_source": source,
        "effective_source": "openalex" if fallback_used else source,
        "fallback_used": fallback_used,
        "year_range": year_range,
        "requested_limit": args.limit,
        "queries": query_logs,
        "deduplication": dedup_stats,
        "final_kept_works": len(final_works),
        "recalibration_notes": recal_notes_all,
    }
    written_log = write_json(log_path, log_payload)

    print(
        f"fetch[{source}{'->openalex' if fallback_used else ''}]: "
        f"kept={len(final_works)} (raw={dedup_stats['input_count']}, "
        f"unique={dedup_stats['unique_count']}, limit={args.limit}) -> {out_path}"
    )
    if recal_notes_all:
        print(f"recalibration/fallback: {len(recal_notes_all)} note(s) logged in {written_log}")
    else:
        print(f"log -> {written_log}")
    return 0
