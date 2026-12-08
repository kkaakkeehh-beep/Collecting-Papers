"""Core paper collection, filtering, scoring, summarization, and export logic."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

import requests

logger = logging.getLogger(__name__)

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
GEMINI_API_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

SCORE_WEIGHTS = {
    "high_keywords": 5,
    "medium_keywords": 2,
    "low_keywords": 1,
    "priority_journals": 3,
    "watched_authors": 4,
}

DEFAULT_COLLECTED_IDS_PATH = Path("data/collected_ids.json")
DEFAULT_PAPERS_DIR = Path("papers")


@dataclass
class Paper:
    """Normalized representation of a collected research paper."""

    openalex_id: str
    doi: str
    title: str
    authors: List[str]
    publication_date: str
    venue: str
    abstract: str
    matched_queries: List[str] = field(default_factory=list)
    score: int = 0
    score_breakdown: List[str] = field(default_factory=list)
    summary_ja: str = ""

    @property
    def doi_url(self) -> str:
        if self.doi:
            if self.doi.startswith("http://") or self.doi.startswith("https://"):
                return self.doi
            return f"https://doi.org/{self.doi}"
        if self.openalex_id.startswith("http://") or self.openalex_id.startswith("https://"):
            return self.openalex_id
        return f"https://openalex.org/{self.openalex_id}" if self.openalex_id else ""

    def identity_keys(self) -> List[str]:
        keys: List[str] = []
        norm_oa = normalize_openalex_id(self.openalex_id)
        if norm_oa:
            keys.append(norm_oa)
        norm_doi = normalize_doi(self.doi)
        if norm_doi:
            keys.append(norm_doi)
        return keys


def normalize_openalex_id(raw_id: Optional[str]) -> str:
    if not raw_id:
        return ""
    value = str(raw_id).strip()
    if value.startswith("https://openalex.org/"):
        value = value[len("https://openalex.org/") :]
    elif value.startswith("http://openalex.org/"):
        value = value[len("http://openalex.org/") :]
    return value.strip().lower()


def normalize_doi(raw_doi: Optional[str]) -> str:
    if not raw_doi:
        return ""
    value = str(raw_doi).strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if value.startswith(prefix):
            value = value[len(prefix) :]
    return value.strip()


def reconstruct_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
    """Reconstruct plain text abstract from OpenAlex abstract_inverted_index."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""

    positions: List[Tuple[int, str]] = []
    for word, indices in inverted_index.items():
        if not isinstance(indices, list):
            continue
        for pos in indices:
            if isinstance(pos, int) and pos >= 0:
                positions.append((pos, str(word)))

    if not positions:
        return ""

    positions.sort(key=lambda item: item[0])
    return " ".join(word for _, word in positions).strip()


def parse_openalex_work(work: Dict[str, Any], query_name: str) -> Paper:
    """Convert raw OpenAlex work JSON into a Paper dataclass."""
    openalex_id = str(work.get("id") or "").strip()
    doi = str(work.get("doi") or "").strip()
    title = str(work.get("display_name") or work.get("title") or "Untitled").strip()
    publication_date = str(work.get("publication_date") or "").strip()

    authors: List[str] = []
    for authorship in work.get("authorships") or []:
        if not isinstance(authorship, dict):
            continue
        author_obj = authorship.get("author") or {}
        name = str(author_obj.get("display_name") or "").strip()
        if name:
            authors.append(name)

    venue = ""
    primary_location = work.get("primary_location") or {}
    if isinstance(primary_location, dict):
        source = primary_location.get("source") or {}
        if isinstance(source, dict):
            venue = str(source.get("display_name") or "").strip()
    if not venue:
        best_oa = work.get("best_oa_location") or {}
        if isinstance(best_oa, dict):
            source = best_oa.get("source") or {}
            if isinstance(source, dict):
                venue = str(source.get("display_name") or "").strip()
    if not venue:
        venue = "Unknown Venue"

    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))

    return Paper(
        openalex_id=openalex_id,
        doi=doi,
        title=title,
        authors=authors,
        publication_date=publication_date,
        venue=venue,
        abstract=abstract,
        matched_queries=[query_name] if query_name else [],
    )


def fetch_openalex_works(
    query: str,
    days_back: int = 7,
    per_page: int = 25,
    mailto: str = "",
    session: Optional[requests.Session] = None,
    max_retries: int = 3,
    backoff_seconds: float = 1.0,
    timeout: int = 20,
    today: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Fetch recent works from OpenAlex API with exponential backoff retry."""
    if not query or not query.strip():
        return []

    ref_date = today or datetime.now(timezone.utc).date()
    from_date = (ref_date - timedelta(days=max(1, int(days_back)))).isoformat()

    params: Dict[str, Any] = {
        "search": query.strip(),
        "filter": f"from_publication_date:{from_date}",
        "sort": "publication_date:desc",
        "per-page": max(1, min(200, int(per_page))),
    }
    headers: Dict[str, str] = {
        "User-Agent": "CollectingPapersApp/1.0",
    }
    if mailto and mailto.strip():
        clean_mail = mailto.strip()
        params["mailto"] = clean_mail
        headers["User-Agent"] = f"CollectingPapersApp/1.0 (mailto:{clean_mail})"

    client = session or requests.Session()
    last_error: Optional[Exception] = None

    for attempt in range(max_retries):
        try:
            response = client.get(
                OPENALEX_WORKS_URL,
                params=params,
                headers=headers,
                timeout=timeout,
            )
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = requests.HTTPError(
                    f"OpenAlex API returned HTTP {response.status_code}",
                    response=response,
                )
                if attempt < max_retries - 1:
                    sleep_time = backoff_seconds * (2**attempt)
                    time.sleep(sleep_time)
                    continue
                response.raise_for_status()

            response.raise_for_status()
            payload = response.json()
            results = payload.get("results")
            return results if isinstance(results, list) else []
        except requests.RequestException as exc:
            last_error = exc
            if attempt < max_retries - 1:
                sleep_time = backoff_seconds * (2**attempt)
                time.sleep(sleep_time)
                continue
            raise

    if last_error:
        raise last_error
    return []


def deduplicate_papers(papers: Iterable[Paper]) -> List[Paper]:
    """Deduplicate papers by OpenAlex ID or normalized DOI, merging matched_queries."""
    deduped: List[Paper] = []
    key_to_paper: Dict[str, Paper] = {}

    for paper in papers:
        keys = paper.identity_keys()
        existing: Optional[Paper] = None
        for key in keys:
            if key in key_to_paper:
                existing = key_to_paper[key]
                break

        if existing is not None:
            for q in paper.matched_queries:
                if q and q not in existing.matched_queries:
                    existing.matched_queries.append(q)
            if not existing.abstract and paper.abstract:
                existing.abstract = paper.abstract
            if not existing.doi and paper.doi:
                existing.doi = paper.doi
            for key in keys:
                key_to_paper[key] = existing
        else:
            deduped.append(paper)
            for key in keys:
                key_to_paper[key] = paper

    return deduped


def should_exclude(title: str, abstract: str, exclude_keywords: Iterable[str]) -> bool:
    """Return True if any exclude keyword appears in title or abstract (case-insensitive)."""
    combined = f"{title or ''}\n{abstract or ''}".lower()
    for kw in exclude_keywords or []:
        cleaned = str(kw).strip().lower()
        if cleaned and cleaned in combined:
            return True
    return False


def calculate_score(
    paper: Paper,
    scoring_config: Dict[str, Any],
) -> Tuple[int, List[str]]:
    """Calculate relevance score and breakdown for a paper."""
    score = 0
    breakdown: List[str] = []
    combined_text = f"{paper.title}\n{paper.abstract}".lower()

    for key, label in (
        ("high_keywords", "高加点"),
        ("medium_keywords", "中加点"),
        ("low_keywords", "低加点"),
    ):
        weight = SCORE_WEIGHTS[key]
        for kw in scoring_config.get(key) or []:
            cleaned = str(kw).strip()
            if cleaned and cleaned.lower() in combined_text:
                score += weight
                breakdown.append(f"+{weight} ({label}: {cleaned})")

    venue_lower = (paper.venue or "").lower()
    for journal in scoring_config.get("priority_journals") or []:
        cleaned = str(journal).strip()
        if cleaned and cleaned.lower() in venue_lower:
            weight = SCORE_WEIGHTS["priority_journals"]
            score += weight
            breakdown.append(f"+{weight} (優先誌: {cleaned})")
            break

    authors_lower = [a.lower() for a in paper.authors]
    for watched in scoring_config.get("watched_authors") or []:
        cleaned = str(watched).strip()
        if not cleaned:
            continue
        watched_lower = cleaned.lower()
        if any(watched_lower in author_name for author_name in authors_lower):
            weight = SCORE_WEIGHTS["watched_authors"]
            score += weight
            breakdown.append(f"+{weight} (研究者: {cleaned})")

    return score, breakdown


def load_collected_ids(path: Path = DEFAULT_COLLECTED_IDS_PATH) -> Set[str]:
    """Load previously collected OpenAlex IDs / DOIs from JSON."""
    target = Path(path)
    if not target.exists():
        return set()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return set()

    if isinstance(data, dict) and isinstance(data.get("ids"), list):
        return {str(item).strip().lower() for item in data["ids"] if str(item).strip()}
    if isinstance(data, list):
        return {str(item).strip().lower() for item in data if str(item).strip()}
    return set()


def save_collected_ids(
    ids: Iterable[str],
    path: Path = DEFAULT_COLLECTED_IDS_PATH,
) -> Path:
    """Persist collected paper IDs to JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    sorted_ids = sorted({str(item).strip().lower() for item in ids if str(item).strip()})
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "ids": sorted_ids,
    }
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def record_collected_papers(
    papers: Iterable[Paper],
    path: Path = DEFAULT_COLLECTED_IDS_PATH,
) -> Set[str]:
    """Merge paper identity keys into collected_ids.json and save."""
    existing = load_collected_ids(path)
    for paper in papers:
        existing.update(paper.identity_keys())
    save_collected_ids(existing, path)
    return existing


def summarize_abstract_ja(
    title: str,
    abstract: str,
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    session: Optional[requests.Session] = None,
    timeout: int = 30,
) -> str:
    """Summarize paper abstract into 3 Japanese lines using Gemini REST API.

    Returns empty string if api_key or abstract is empty, or if the API call fails.
    """
    if not api_key or not api_key.strip() or not abstract or not abstract.strip():
        return ""

    prompt = (
        "以下の論文タイトルと英語アブストラクトを読み、内容を日本語で簡潔に3行の箇条書き"
        "（「- 」で始める3行）で要約してください。余計な前置きは不要です。\n\n"
        f"タイトル: {title}\n"
        f"アブストラクト:\n{abstract}"
    )

    url = GEMINI_API_URL_TEMPLATE.format(model=model)
    client = session or requests.Session()
    try:
        response = client.post(
            url,
            params={"key": api_key.strip()},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2},
            },
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(str(p.get("text") or "") for p in parts).strip()
        return text
    except Exception as exc:
        logger.warning("Gemini summarization failed for '%s': %s", title, exc)
        return ""


def collect_papers(
    config: Dict[str, Any],
    exclude_collected: bool = True,
    collected_ids_path: Path = DEFAULT_COLLECTED_IDS_PATH,
    gemini_api_key: Optional[str] = None,
    session: Optional[requests.Session] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None,
    save_new_ids: bool = True,
    collected_ids_override: Optional[Set[str]] = None,
    gemini_model: Optional[str] = None,
    max_auto_summaries: Optional[int] = None,
    work_fetcher: Optional[Callable[[str, int, int, str], List[Dict[str, Any]]]] = None,
) -> Tuple[List[Paper], Dict[str, Any]]:
    """Run full paper collection pipeline based on config.

    Returns:
        (papers, stats) where stats contains counts and any per-query warnings.
    """
    fetch_cfg = config.get("fetch") or {}
    days_back = int(fetch_cfg.get("days_back", 7))
    max_display = int(fetch_cfg.get("max_results_display", 50))
    per_query = int(fetch_cfg.get("max_results_per_query", 25))
    mailto = str(fetch_cfg.get("mailto") or "").strip()

    enabled_queries = [
        q
        for q in (config.get("queries") or [])
        if isinstance(q, dict) and q.get("enabled", True) and str(q.get("query") or "").strip()
    ]

    stats: Dict[str, Any] = {
        "queries_run": len(enabled_queries),
        "raw_fetched": 0,
        "after_dedup": 0,
        "excluded_collected": 0,
        "excluded_noise": 0,
        "returned": 0,
        "errors": [],
    }

    if not enabled_queries:
        if progress_callback:
            progress_callback(1.0, "有効な検索クエリがありません。")
        return [], stats

    all_papers: List[Paper] = []
    client = session or requests.Session()

    for idx, q in enumerate(enabled_queries):
        q_name = str(q.get("name") or q.get("query")).strip()
        q_expr = str(q.get("query")).strip()
        if progress_callback:
            progress_callback(
                idx / max(len(enabled_queries), 1) * 0.6,
                f"クエリ実行中 ({idx + 1}/{len(enabled_queries)}): {q_name}",
            )
        try:
            if work_fetcher is not None:
                works = work_fetcher(q_expr, days_back, per_query, mailto)
            else:
                works = fetch_openalex_works(
                    query=q_expr,
                    days_back=days_back,
                    per_page=per_query,
                    mailto=mailto,
                    session=client,
                )
            stats["raw_fetched"] += len(works)
            for work in works:
                all_papers.append(parse_openalex_work(work, q_name))
        except Exception as exc:
            error_msg = f"クエリ '{q_name}' の取得に失敗しました: {exc}"
            logger.error(error_msg)
            stats["errors"].append(error_msg)

    deduped = deduplicate_papers(all_papers)
    stats["after_dedup"] = len(deduped)

    if exclude_collected:
        collected_ids = (
            set(collected_ids_override)
            if collected_ids_override is not None
            else load_collected_ids(collected_ids_path)
        )
    else:
        collected_ids = set()
    exclude_keywords = config.get("exclude_keywords") or []
    scoring_config = config.get("scoring") or {}

    filtered: List[Paper] = []
    for paper in deduped:
        if exclude_collected and any(k in collected_ids for k in paper.identity_keys()):
            stats["excluded_collected"] += 1
            continue
        if should_exclude(paper.title, paper.abstract, exclude_keywords):
            stats["excluded_noise"] += 1
            continue
        score, breakdown = calculate_score(paper, scoring_config)
        paper.score = score
        paper.score_breakdown = breakdown
        filtered.append(paper)

    filtered.sort(key=lambda p: (p.score, p.publication_date), reverse=True)
    result_papers = filtered[:max_display]
    stats["returned"] = len(result_papers)

    effective_gemini_key = (
        gemini_api_key if gemini_api_key is not None else os.environ.get("GEMINI_API_KEY", "")
    )
    summary_cfg = config.get("summary") or {}
    effective_model = (
        str(gemini_model).strip()
        if gemini_model and str(gemini_model).strip()
        else str(summary_cfg.get("model") or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    )
    if max_auto_summaries is not None:
        effective_auto_max = max(0, int(max_auto_summaries))
    else:
        try:
            effective_auto_max = max(0, int(summary_cfg.get("auto_max_papers", 5)))
        except (TypeError, ValueError):
            effective_auto_max = 5

    if (
        effective_gemini_key
        and effective_gemini_key.strip()
        and result_papers
        and effective_auto_max > 0
    ):
        targets = result_papers[:effective_auto_max]
        total = len(targets)
        for idx, paper in enumerate(targets):
            if progress_callback:
                progress_callback(
                    0.6 + (idx / total) * 0.35,
                    f"Gemini日本語要約を生成中 ({idx + 1}/{total})...",
                )
            paper.summary_ja = summarize_abstract_ja(
                title=paper.title,
                abstract=paper.abstract,
                api_key=effective_gemini_key,
                model=effective_model,
                session=client,
            )

    if save_new_ids and result_papers:
        record_collected_papers(result_papers, collected_ids_path)

    if progress_callback:
        progress_callback(1.0, f"完了: {len(result_papers)} 件の論文を取得しました。")

    return result_papers, stats


def generate_markdown(
    papers: List[Paper],
    date_str: Optional[str] = None,
) -> str:
    """Generate a Markdown report for collected papers."""
    report_date = date_str or date.today().isoformat()
    lines: List[str] = [
        f"# 新着論文レポート ({report_date})",
        "",
        f"- 収集件数: {len(papers)} 件",
        "",
    ]

    if not papers:
        lines.append("該当する新着論文はありませんでした。")
        return "\n".join(lines) + "\n"

    for idx, paper in enumerate(papers, start=1):
        title_md = f"[{paper.title}]({paper.doi_url})" if paper.doi_url else paper.title
        authors_str = ", ".join(paper.authors[:8])
        if len(paper.authors) > 8:
            authors_str += f" ほか ({len(paper.authors)}名)"
        if not authors_str:
            authors_str = "不明"

        queries_str = ", ".join(paper.matched_queries) if paper.matched_queries else "-"
        breakdown_str = " / ".join(paper.score_breakdown) if paper.score_breakdown else "加点なし"

        lines.extend(
            [
                f"## {idx}. {title_md}",
                "",
                f"- **関連度スコア**: {paper.score} ({breakdown_str})",
                f"- **該当クエリ**: {queries_str}",
                f"- **著者**: {authors_str}",
                f"- **公開日**: {paper.publication_date or '不明'}",
                f"- **ジャーナル／プレプリント**: {paper.venue or '不明'}",
                "",
            ]
        )

        if paper.summary_ja:
            lines.append("### 日本語要約")
            lines.append(paper.summary_ja)
            lines.append("")
        elif paper.abstract:
            lines.append("### Abstract")
            lines.append(paper.abstract)
            lines.append("")
        else:
            lines.append("### Abstract")
            lines.append("*(アブストラクト情報なし)*")
            lines.append("")

        lines.append("---")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def save_markdown(
    markdown_text: str,
    papers_dir: Path = DEFAULT_PAPERS_DIR,
    date_str: Optional[str] = None,
) -> Path:
    """Save generated Markdown to papers/YYYY-MM-DD.md."""
    report_date = date_str or date.today().isoformat()
    target_dir = Path(papers_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / f"{report_date}.md"
    target_file.write_text(markdown_text, encoding="utf-8")
    return target_file


_BIBTEX_STOPWORDS = {"a", "an", "the", "of", "in", "on", "for", "to", "with", "and", "by"}


def escape_bibtex(text: str) -> str:
    """Escape LaTeX/BibTeX special characters safely."""
    if not text:
        return ""
    # Replace backslash first using a temporary placeholder to avoid double-escaping braces
    placeholder = "\x00BACKSLASH\x00"
    escaped = text.replace("\\", placeholder)
    replacements = [
        ("{", r"\{"),
        ("}", r"\}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    for src, dst in replacements:
        escaped = escaped.replace(src, dst)
    return escaped.replace(placeholder, r"\textbackslash{}")


def generate_bibtex_key(paper: Paper, used_keys: Set[str]) -> str:
    """Generate a unique, readable BibTeX citation key for a paper."""
    if paper.authors:
        first_author = paper.authors[0].strip()
        last_token = first_author.split()[-1] if first_author.split() else "anon"
        author_slug = re.sub(r"[^a-zA-Z0-9]", "", last_token).lower() or "anon"
    else:
        author_slug = "anon"

    year_match = re.match(r"(\d{4})", paper.publication_date or "")
    year_slug = year_match.group(1) if year_match else "nd"

    title_words = re.findall(r"[a-zA-Z0-9]+", (paper.title or "").lower())
    title_slug = ""
    for w in title_words:
        if w not in _BIBTEX_STOPWORDS and len(w) >= 2:
            title_slug = w[:16]
            break
    if not title_slug:
        title_slug = title_words[0][:16] if title_words else "paper"

    base_key = f"{author_slug}{year_slug}{title_slug}"
    key = base_key
    suffix = 2
    while key in used_keys:
        key = f"{base_key}_{suffix}"
        suffix += 1
    used_keys.add(key)
    return key


def generate_bibtex(papers: List[Paper]) -> str:
    """Generate a BibTeX (.bib) string from collected papers."""
    if not papers:
        return "% No papers collected.\n"

    used_keys: Set[str] = set()
    entries: List[str] = []

    for paper in papers:
        key = generate_bibtex_key(paper, used_keys)
        year_match = re.match(r"(\d{4})", paper.publication_date or "")
        year_val = year_match.group(1) if year_match else ""
        authors_val = " and ".join(escape_bibtex(a) for a in paper.authors) if paper.authors else "Unknown"
        title_val = escape_bibtex(paper.title)
        journal_val = escape_bibtex(paper.venue or "Unknown Venue")
        norm_doi = normalize_doi(paper.doi)
        url_val = paper.doi_url

        fields: List[str] = [
            f"  title = {{{title_val}}}",
            f"  author = {{{authors_val}}}",
        ]
        if year_val:
            fields.append(f"  year = {{{year_val}}}")
        fields.append(f"  journal = {{{journal_val}}}")
        if norm_doi:
            fields.append(f"  doi = {{{escape_bibtex(norm_doi)}}}")
        if url_val:
            fields.append(f"  url = {{{url_val}}}")

        body = ",\n".join(fields)
        entries.append(f"@article{{{key},\n{body}\n}}")

    return "\n\n".join(entries) + "\n"
