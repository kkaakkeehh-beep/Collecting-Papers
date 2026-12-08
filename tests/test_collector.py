"""Unit tests for src/collector.py."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.collector import (
    Paper,
    calculate_score,
    collect_papers,
    deduplicate_papers,
    escape_bibtex,
    fetch_openalex_works,
    generate_bibtex,
    generate_markdown,
    load_collected_ids,
    reconstruct_abstract,
    save_collected_ids,
    save_markdown,
    should_exclude,
)


class TestReconstructAbstract:
    def test_reconstructs_words_in_order(self) -> None:
        inverted = {
            "learning": [2],
            "Deep": [0],
            "is": [3],
            "machine": [1],
            "powerful.": [4],
        }
        assert reconstruct_abstract(inverted) == "Deep machine learning is powerful."

    def test_handles_repeated_words(self) -> None:
        inverted = {"the": [0, 3], "cat": [1], "chased": [2], "mouse": [4]}
        assert reconstruct_abstract(inverted) == "the cat chased the mouse"

    def test_handles_none_and_empty(self) -> None:
        assert reconstruct_abstract(None) == ""
        assert reconstruct_abstract({}) == ""


class TestDeduplicatePapers:
    def test_deduplicates_by_openalex_id_and_merges_queries(self) -> None:
        p1 = Paper(
            openalex_id="https://openalex.org/W123",
            doi="https://doi.org/10.1000/abc",
            title="Paper A",
            authors=["Alice"],
            publication_date="2026-12-01",
            venue="Nature",
            abstract="Abstract A",
            matched_queries=["Query 1"],
        )
        p2 = Paper(
            openalex_id="https://openalex.org/W123",
            doi="10.1000/ABC",
            title="Paper A",
            authors=["Alice"],
            publication_date="2026-12-01",
            venue="Nature",
            abstract="",
            matched_queries=["Query 2"],
        )
        result = deduplicate_papers([p1, p2])
        assert len(result) == 1
        assert result[0].matched_queries == ["Query 1", "Query 2"]
        assert result[0].abstract == "Abstract A"

    def test_deduplicates_by_normalized_doi(self) -> None:
        p1 = Paper(
            openalex_id="https://openalex.org/W100",
            doi="https://doi.org/10.1234/TEST.1",
            title="Same DOI",
            authors=[],
            publication_date="2026-12-01",
            venue="arXiv",
            abstract="",
            matched_queries=["Q1"],
        )
        p2 = Paper(
            openalex_id="https://openalex.org/W200",
            doi="doi:10.1234/test.1",
            title="Same DOI",
            authors=[],
            publication_date="2026-12-01",
            venue="arXiv",
            abstract="Filled abstract",
            matched_queries=["Q2"],
        )
        result = deduplicate_papers([p1, p2])
        assert len(result) == 1
        assert result[0].matched_queries == ["Q1", "Q2"]
        assert result[0].abstract == "Filled abstract"


class TestNoiseExclude:
    def test_excludes_case_insensitively_in_title_or_abstract(self) -> None:
        excludes = ["retracted", "erratum"]
        assert should_exclude("RETRACTED: Study on X", "Normal text", excludes) is True
        assert should_exclude("Normal Title", "This is an Erratum notice.", excludes) is True
        assert should_exclude("Clean Paper", "Solid empirical findings.", excludes) is False

    def test_empty_exclude_list(self) -> None:
        assert should_exclude("Any Title", "Any Abstract", []) is False


class TestScoring:
    def test_calculates_all_scoring_components(self) -> None:
        paper = Paper(
            openalex_id="https://openalex.org/W999",
            doi="10.1000/xyz",
            title="Open-Source Benchmark for Foundation Models",
            authors=["Jane Doe", "Yoshua Bengio"],
            publication_date="2026-12-05",
            venue="Nature Machine Intelligence",
            abstract="This survey introduces a new framework and dataset.",
        )
        scoring_cfg = {
            "high_keywords": ["benchmark", "open-source"],  # +5 * 2 = +10
            "medium_keywords": ["survey", "dataset"],       # +2 * 2 = +4
            "low_keywords": ["framework"],                  # +1 * 1 = +1
            "priority_journals": ["Nature", "Science"],     # +3 (matched once)
            "watched_authors": ["Yoshua Bengio", "Other"],  # +4
        }
        score, breakdown = calculate_score(paper, scoring_cfg)
        assert score == 22
        assert len(breakdown) == 7

    def test_zero_score_when_nothing_matches(self) -> None:
        paper = Paper(
            openalex_id="https://openalex.org/W1",
            doi="",
            title="Unrelated Topic",
            authors=["Unknown Author"],
            publication_date="2026-12-05",
            venue="Local Journal",
            abstract="No matching terms here.",
        )
        score, breakdown = calculate_score(paper, {"high_keywords": ["quantum"]})
        assert score == 0
        assert breakdown == []


class TestRetryAndPipeline:
    def test_fetch_retries_on_429_and_succeeds(self) -> None:
        resp_429 = MagicMock()
        resp_429.status_code = 429

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = {"results": [{"id": "https://openalex.org/W1"}]}
        resp_200.raise_for_status.return_value = None

        session = MagicMock()
        session.get.side_effect = [resp_429, resp_200]

        results = fetch_openalex_works(
            query="test",
            days_back=7,
            per_page=5,
            session=session,
            max_retries=3,
            backoff_seconds=0.0,
        )
        assert len(results) == 1
        assert session.get.call_count == 2

    def test_empty_queries_returns_empty_result(self, tmp_path: Path) -> None:
        config = {
            "fetch": {"days_back": 7, "max_results_display": 10, "max_results_per_query": 10},
            "queries": [{"name": "Disabled", "query": "ai", "enabled": False}],
            "exclude_keywords": [],
            "scoring": {},
        }
        papers, stats = collect_papers(
            config=config,
            collected_ids_path=tmp_path / "collected_ids.json",
        )
        assert papers == []
        assert stats["queries_run"] == 0
        assert stats["returned"] == 0

    def test_collect_papers_filters_collected_and_noise_and_sorts(self, tmp_path: Path) -> None:
        ids_path = tmp_path / "collected_ids.json"
        save_collected_ids(["w_already_read"], ids_path)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "results": [
                {
                    "id": "https://openalex.org/W_already_read",
                    "doi": "https://doi.org/10.1000/read",
                    "display_name": "Already Read Paper",
                    "publication_date": "2026-12-06",
                    "authorships": [],
                    "primary_location": {"source": {"display_name": "arXiv"}},
                    "abstract_inverted_index": {"benchmark": [0]},
                },
                {
                    "id": "https://openalex.org/W_noise",
                    "doi": "https://doi.org/10.1000/noise",
                    "display_name": "Erratum: Broken Paper",
                    "publication_date": "2026-12-06",
                    "authorships": [],
                    "primary_location": {"source": {"display_name": "Nature"}},
                    "abstract_inverted_index": {"benchmark": [0]},
                },
                {
                    "id": "https://openalex.org/W_low",
                    "doi": "https://doi.org/10.1000/low",
                    "display_name": "Simple Study",
                    "publication_date": "2026-12-06",
                    "authorships": [],
                    "primary_location": {"source": {"display_name": "Other"}},
                    "abstract_inverted_index": {"review": [0]},
                },
                {
                    "id": "https://openalex.org/W_high",
                    "doi": "https://doi.org/10.1000/high",
                    "display_name": "Benchmark Paper",
                    "publication_date": "2026-12-05",
                    "authorships": [{"author": {"display_name": "Fei-Fei Li"}}],
                    "primary_location": {"source": {"display_name": "Nature"}},
                    "abstract_inverted_index": {"open-source": [0]},
                },
            ]
        }

        session = MagicMock()
        session.get.return_value = mock_resp

        config = {
            "fetch": {"days_back": 7, "max_results_display": 10, "max_results_per_query": 10},
            "queries": [{"name": "AI", "query": "ai", "enabled": True}],
            "exclude_keywords": ["erratum"],
            "scoring": {
                "high_keywords": ["benchmark", "open-source"],
                "medium_keywords": [],
                "low_keywords": ["review"],
                "priority_journals": ["Nature"],
                "watched_authors": ["Fei-Fei Li"],
            },
        }

        papers, stats = collect_papers(
            config=config,
            exclude_collected=True,
            collected_ids_path=ids_path,
            gemini_api_key="",
            session=session,
            save_new_ids=True,
        )

        assert len(papers) == 2
        assert papers[0].title == "Benchmark Paper"
        assert papers[0].score == 17  # +5 +5 +3 +4
        assert papers[1].title == "Simple Study"
        assert papers[1].score == 1
        assert stats["excluded_collected"] == 1
        assert stats["excluded_noise"] == 1

        saved_ids = load_collected_ids(ids_path)
        assert "w_high" in saved_ids
        assert "10.1000/high" in saved_ids

    def test_generate_and_save_markdown_empty_and_non_empty(self, tmp_path: Path) -> None:
        empty_md = generate_markdown([], date_str="2026-12-08")
        assert "収集件数: 0 件" in empty_md
        assert "該当する新着論文はありませんでした。" in empty_md

        paper = Paper(
            openalex_id="https://openalex.org/W1",
            doi="https://doi.org/10.1000/test",
            title="Test Title",
            authors=["Author One"],
            publication_date="2026-12-08",
            venue="Nature",
            abstract="English abstract text.",
            matched_queries=["AI"],
            score=8,
            score_breakdown=["+5 (高加点: benchmark)", "+3 (優先誌: Nature)"],
        )
        md = generate_markdown([paper], date_str="2026-12-08")
        assert "[Test Title](https://doi.org/10.1000/test)" in md
        assert "English abstract text." in md

        saved = save_markdown(md, papers_dir=tmp_path / "papers", date_str="2026-12-08")
        assert saved.exists()
        assert saved.name == "2026-12-08.md"


class TestAutoSummaryLimits:
    def _make_mock_session(self) -> MagicMock:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "results": [
                {
                    "id": f"https://openalex.org/W_{i}",
                    "doi": f"https://doi.org/10.1000/p{i}",
                    "display_name": f"Paper {i}",
                    "publication_date": f"2026-12-0{i + 1}",
                    "authorships": [],
                    "primary_location": {"source": {"display_name": "arXiv"}},
                    "abstract_inverted_index": {"abstract": [0], f"body{i}": [1]},
                }
                for i in range(4)
            ]
        }
        session = MagicMock()
        session.get.return_value = mock_resp
        return session

    def test_auto_summary_respects_max_limit_and_model(self, tmp_path: Path) -> None:
        config = {
            "fetch": {"days_back": 7, "max_results_display": 10, "max_results_per_query": 10},
            "queries": [{"name": "AI", "query": "ai", "enabled": True}],
            "exclude_keywords": [],
            "scoring": {},
            "summary": {"model": "gemini-2.5-pro", "auto_max_papers": 2},
        }
        session = self._make_mock_session()

        with patch("src.collector.summarize_abstract_ja", return_value="- 要約テスト") as mock_sum:
            papers, _ = collect_papers(
                config=config,
                exclude_collected=False,
                collected_ids_path=tmp_path / "ids.json",
                gemini_api_key="dummy-key",
                session=session,
                save_new_ids=False,
            )

        assert len(papers) == 4
        assert mock_sum.call_count == 2
        assert mock_sum.call_args.kwargs["model"] == "gemini-2.5-pro"
        assert papers[0].summary_ja == "- 要約テスト"
        assert papers[1].summary_ja == "- 要約テスト"
        assert papers[2].summary_ja == ""
        assert papers[3].summary_ja == ""

    def test_auto_summary_zero_disables_automatic_summarization(self, tmp_path: Path) -> None:
        config = {
            "fetch": {"days_back": 7, "max_results_display": 10, "max_results_per_query": 10},
            "queries": [{"name": "AI", "query": "ai", "enabled": True}],
            "exclude_keywords": [],
            "scoring": {},
            "summary": {"model": "gemini-2.5-flash", "auto_max_papers": 0},
        }
        session = self._make_mock_session()

        with patch("src.collector.summarize_abstract_ja", return_value="- 要約") as mock_sum:
            papers, _ = collect_papers(
                config=config,
                exclude_collected=False,
                collected_ids_path=tmp_path / "ids.json",
                gemini_api_key="dummy-key",
                session=session,
                save_new_ids=False,
            )

        assert len(papers) == 4
        assert mock_sum.call_count == 0
        assert all(p.summary_ja == "" for p in papers)


class TestBibTeXExport:
    def test_escape_bibtex_special_chars(self) -> None:
        raw = r"100% A & B_test #1 $5 {x} ~ ^ \path"
        escaped = escape_bibtex(raw)
        assert r"\%" in escaped
        assert r"\&" in escaped
        assert r"\_" in escaped
        assert r"\#" in escaped
        assert r"\$" in escaped
        assert r"\{" in escaped and r"\}" in escaped
        assert r"\textasciitilde{}" in escaped
        assert r"\textasciicircum{}" in escaped
        assert r"\textbackslash{}" in escaped

    def test_generate_bibtex_empty_and_deduped_keys(self) -> None:
        assert "% No papers collected." in generate_bibtex([])

        p1 = Paper(
            openalex_id="https://openalex.org/W1",
            doi="https://doi.org/10.1000/a_1",
            title="A Benchmark for 100% Open & Fast LLMs",
            authors=["Yoshua Bengio", "Jane Doe"],
            publication_date="2026-12-08",
            venue="Nature & Science",
            abstract="Text",
        )
        p2 = Paper(
            openalex_id="https://openalex.org/W2",
            doi="",
            title="The Benchmark Study",
            authors=["Yoshua Bengio"],
            publication_date="2026-12-07",
            venue="arXiv",
            abstract="Text",
        )
        bib = generate_bibtex([p1, p2])
        assert "@article{bengio2026benchmark," in bib
        assert "@article{bengio2026benchmark_2," in bib
        assert r"title = {A Benchmark for 100\% Open \& Fast LLMs}" in bib
        assert "author = {Yoshua Bengio and Jane Doe}" in bib
        assert "year = {2026}" in bib
        assert r"journal = {Nature \& Science}" in bib
        assert r"doi = {10.1000/a\_1}" in bib
        assert "url = {https://doi.org/10.1000/a_1}" in bib
