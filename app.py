"""Streamlit UI for Collecting Papers — Modern, Minimal Research Paper Collector."""

from __future__ import annotations

import html
import importlib
import os
from datetime import date, time as dt_time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

import src.collector as _collector_mod
import src.config_manager as _config_mod

# Ensure freshly added symbols are visible even after Streamlit Cloud hot-reloads
if not hasattr(_config_mod, "resolve_papers_dir"):
    _config_mod = importlib.reload(_config_mod)
if not hasattr(_collector_mod, "generate_bibtex"):
    _collector_mod = importlib.reload(_collector_mod)

from src.collector import (
    DEFAULT_COLLECTED_IDS_PATH,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_PAPERS_DIR,
    Paper,
    collect_papers,
    fetch_openalex_works,
    generate_bibtex,
    generate_markdown,
    load_collected_ids,
    save_collected_ids,
    save_markdown,
    summarize_abstract_ja,
)
from src.config_manager import (
    DEFAULT_EXAMPLE_PATH,
    DEFAULT_LOCAL_PATH,
    decode_config_from_param,
    encode_config_to_param,
    export_config_yaml,
    import_config_yaml,
    is_web_mode,
    load_config,
    normalize_config,
    save_config,
)

resolve_papers_dir = getattr(
    _config_mod,
    "resolve_papers_dir",
    lambda cfg, default_dir=Path("papers"): (
        Path(str((cfg.get("output") or {}).get("papers_dir") or "").strip()).expanduser()
        if str((cfg.get("output") or {}).get("papers_dir") or "").strip()
        else Path(default_dir)
    ),
)
from src.notifier import send_notifications
from src.packager import build_local_app_zip
from src.presets import JOURNAL_PRESETS, get_all_preset_journals
from src.scheduler import (
    get_schedule_status,
    is_windows,
    list_saved_reports,
    open_papers_folder,
    register_daily_schedule,
    unregister_daily_schedule,
)

st.set_page_config(
    page_title="Collecting Papers — 新着論文収集",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

URL_CONFIG_PARAM_KEY = "cfg"
DEFAULT_WEB_BASE_URL = "https://collectingpapers.streamlit.app/"

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+JP:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', 'Noto Sans JP', -apple-system, BlinkMacSystemFont, sans-serif;
    color: #0F172A;
}

.block-container {
    max-width: 1120px;
    padding-top: 3.25rem;
    padding-bottom: 4rem;
}

/* Hide default Streamlit hamburger & footer noise */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }

/* Header */
.app-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 1rem;
    padding-bottom: 1.25rem;
    margin-bottom: 1.5rem;
    border-bottom: 1px solid #E2E8F0;
}
.app-title {
    font-size: 1.75rem;
    font-weight: 700;
    letter-spacing: -0.025em;
    color: #0F172A;
    margin: 0;
    line-height: 1.2;
}
.app-subtitle {
    font-size: 0.92rem;
    color: #64748B;
    margin-top: 0.35rem;
}
.mode-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.32rem 0.75rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    white-space: nowrap;
}
.mode-badge-web {
    background: #EFF6FF;
    color: #1D4ED8;
    border: 1px solid #BFDBFE;
}
.mode-badge-local {
    background: #ECFDF5;
    color: #047857;
    border: 1px solid #A7F3D0;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 1.5rem;
    border-bottom: 1px solid #E2E8F0;
    padding-bottom: 0;
}
.stTabs [data-baseweb="tab"] {
    padding: 0.65rem 0.2rem;
    font-size: 0.94rem;
    font-weight: 600;
    color: #64748B;
}
.stTabs [aria-selected="true"] {
    color: #0F172A !important;
}

/* Buttons */
.stButton > button, .stDownloadButton > button {
    border-radius: 8px;
    font-weight: 500;
    transition: all 0.15s ease;
}

/* Stats strip */
.stats-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    margin: 1rem 0 1.25rem 0;
}
.stat-chip {
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    padding: 0.45rem 0.85rem;
    font-size: 0.82rem;
    color: #475569;
}
.stat-chip strong {
    color: #0F172A;
    font-weight: 600;
    margin-left: 0.25rem;
}

/* Empty state */
.empty-state {
    background: #F8FAFC;
    border: 1px dashed #CBD5E1;
    border-radius: 12px;
    padding: 2.5rem 2rem;
    text-align: center;
    margin-top: 1.25rem;
}
.empty-state-title {
    font-size: 1.05rem;
    font-weight: 600;
    color: #1E293B;
    margin-bottom: 0.4rem;
}
.empty-state-desc {
    font-size: 0.88rem;
    color: #64748B;
    max-width: 540px;
    margin: 0 auto;
    line-height: 1.6;
}

/* Paper card */
.paper-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 1.25rem 1.4rem;
    margin-bottom: 0.85rem;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.paper-card:hover {
    border-color: #CBD5E1;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05);
}
.paper-card-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 1rem;
}
.paper-title {
    font-size: 1.08rem;
    font-weight: 600;
    line-height: 1.45;
    margin: 0;
}
.paper-title a {
    color: #0F172A;
    text-decoration: none;
}
.paper-title a:hover {
    color: #2563EB;
    text-decoration: underline;
}
.paper-index {
    color: #94A3B8;
    font-weight: 500;
    margin-right: 0.35rem;
    font-size: 0.95rem;
}
.score-pill {
    flex-shrink: 0;
    font-size: 0.8rem;
    font-weight: 700;
    padding: 0.25rem 0.65rem;
    border-radius: 999px;
    letter-spacing: 0.01em;
}
.score-high {
    background: #EEF2FF;
    color: #3730A3;
    border: 1px solid #C7D2FE;
}
.score-mid {
    background: #F0F9FF;
    color: #0369A1;
    border: 1px solid #BAE6FD;
}
.score-low {
    background: #F1F5F9;
    color: #475569;
    border: 1px solid #E2E8F0;
}
.paper-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem 1rem;
    margin-top: 0.6rem;
    font-size: 0.82rem;
    color: #64748B;
}
.meta-tag {
    display: inline-block;
    background: #F1F5F9;
    color: #334155;
    padding: 0.12rem 0.5rem;
    border-radius: 6px;
    font-size: 0.76rem;
    font-weight: 500;
}
.paper-authors {
    font-size: 0.82rem;
    color: #475569;
    margin-top: 0.35rem;
}
.score-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    margin-top: 0.55rem;
}
.score-tag {
    background: #FAFAFA;
    border: 1px solid #E2E8F0;
    color: #475569;
    font-size: 0.73rem;
    padding: 0.1rem 0.45rem;
    border-radius: 5px;
}
.summary-box {
    background: #F8FAFC;
    border-left: 3px solid #2563EB;
    border-radius: 0 8px 8px 0;
    padding: 0.8rem 1rem;
    margin-top: 0.85rem;
    font-size: 0.9rem;
    line-height: 1.65;
    color: #1E293B;
}
.summary-label {
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #2563EB;
    margin-bottom: 0.3rem;
}
.abstract-text {
    margin-top: 0.75rem;
    font-size: 0.87rem;
    line-height: 1.65;
    color: #334155;
}

/* Download / Feature cards */
.feature-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 1.4rem 1.5rem;
    height: 100%;
}
.feature-card h4 {
    margin: 0 0 0.5rem 0;
    font-size: 1.05rem;
    font-weight: 600;
    color: #0F172A;
}
.feature-card p {
    font-size: 0.88rem;
    color: #475569;
    line-height: 1.6;
    margin-bottom: 0.75rem;
}
.step-list {
    margin: 0.75rem 0 0 0;
    padding-left: 1.2rem;
    font-size: 0.86rem;
    color: #334155;
    line-height: 1.8;
}
.section-heading {
    font-size: 1.02rem;
    font-weight: 600;
    color: #0F172A;
    margin: 0 0 0.25rem 0;
}
.section-desc {
    font-size: 0.84rem;
    color: #64748B;
    margin-bottom: 0.85rem;
}
</style>
"""


@st.cache_data(ttl=1800, show_spinner=False)
def _cached_fetch_openalex_works(
    query: str,
    days_back: int,
    per_page: int,
    mailto: str,
) -> List[Dict[str, Any]]:
    """Cached wrapper around OpenAlex API fetch (TTL: 30 minutes)."""
    return fetch_openalex_works(
        query=query,
        days_back=days_back,
        per_page=per_page,
        mailto=mailto,
    )


def _lines_to_list(text: str) -> List[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _list_to_lines(items: List[str]) -> str:
    return "\n".join(items or [])


def _paper_cache_key(paper: Paper) -> str:
    keys = paper.identity_keys()
    return keys[0] if keys else paper.title


def _init_session_state(web_mode: bool) -> None:
    if "config" not in st.session_state:
        url_param = st.query_params.get(URL_CONFIG_PARAM_KEY)
        if isinstance(url_param, list):
            url_param = url_param[0] if url_param else ""

        restored_from_url = False
        st.session_state.url_restore_warning = ""
        st.session_state.url_restore_success = False

        if url_param:
            try:
                st.session_state.config = decode_config_from_param(str(url_param))
                st.session_state.config_source = "url_param"
                st.session_state.url_restore_success = True
                restored_from_url = True
            except ValueError as exc:
                st.session_state.url_restore_warning = (
                    f"URL の設定パラメータが不正なため、デフォルト設定にフォールバックしました（{exc}）"
                )

        if not restored_from_url:
            if web_mode:
                cfg, _ = load_config(
                    local_path=DEFAULT_EXAMPLE_PATH,
                    example_path=DEFAULT_EXAMPLE_PATH,
                )
                st.session_state.config = cfg
                st.session_state.config_source = "web_session"
            else:
                cfg, source = load_config(DEFAULT_LOCAL_PATH, DEFAULT_EXAMPLE_PATH)
                st.session_state.config = cfg
                st.session_state.config_source = source

    if "papers" not in st.session_state:
        st.session_state.papers = []
    if "last_stats" not in st.session_state:
        st.session_state.last_stats = None
    if "gemini_api_key" not in st.session_state:
        st.session_state.gemini_api_key = ""
    if "gemini_model" not in st.session_state:
        st.session_state.gemini_model = str(
            st.session_state.config.get("summary", {}).get("model") or DEFAULT_GEMINI_MODEL
        )
    if "auto_max_summaries" not in st.session_state:
        st.session_state.auto_max_summaries = int(
            st.session_state.config.get("summary", {}).get("auto_max_papers", 5)
        )
    if "summary_cache" not in st.session_state:
        st.session_state.summary_cache = {}
    if "config_version" not in st.session_state:
        st.session_state.config_version = 0
    if "session_collected_ids" not in st.session_state:
        st.session_state.session_collected_ids = set()


def _render_sidebar(web_mode: bool) -> Tuple[str, str, int]:
    with st.sidebar:
        st.markdown("#### Gemini 日本語要約（任意）")
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()
        user_key = st.text_input(
            "API キー",
            value=st.session_state.gemini_api_key,
            type="password",
            placeholder="未入力でも英語表示で利用可能",
            help="環境変数 GEMINI_API_KEY がある場合は自動で参照します。キーはセッション内のみ保持され、ファイルや URL には保存されません。",
        )
        st.session_state.gemini_api_key = user_key

        gemini_model = (
            st.text_input(
                "モデル名",
                value=st.session_state.gemini_model,
                help="例: gemini-2.5-flash / gemini-2.5-pro / gemini-2.0-flash",
            ).strip()
            or DEFAULT_GEMINI_MODEL
        )
        st.session_state.gemini_model = gemini_model

        auto_max_summaries = int(
            st.number_input(
                "収集時の自動要約上限（上位N件）",
                min_value=0,
                max_value=100,
                value=int(st.session_state.auto_max_summaries),
                step=1,
                help="0 で自動要約オフ。未要約の論文はカードのボタンから個別に要約できます。",
            )
        )
        st.session_state.auto_max_summaries = auto_max_summaries

        effective_key = user_key.strip() or env_key
        if effective_key:
            if auto_max_summaries > 0:
                st.caption(f"有効: 上位 {auto_max_summaries} 件を自動要約")
            else:
                st.caption("有効: 個別ボタン要約のみ")
        else:
            st.caption("未設定: 英語アブストラクトを表示")

        st.divider()
        st.markdown("#### 履歴・キャッシュ")
        collected_ids = (
            st.session_state.session_collected_ids
            if web_mode
            else load_collected_ids(DEFAULT_COLLECTED_IDS_PATH)
        )
        st.caption(f"既読として記録済み: **{len(collected_ids)} 件**")

        if st.button(
            "既読履歴をリセット",
            use_container_width=True,
            disabled=len(collected_ids) == 0,
        ):
            if web_mode:
                st.session_state.session_collected_ids = set()
            else:
                save_collected_ids([], DEFAULT_COLLECTED_IDS_PATH)
            st.rerun()
        if st.button("検索キャッシュを削除", use_container_width=True):
            _cached_fetch_openalex_works.clear()
            st.toast("検索キャッシュをクリアしました。")

        if web_mode:
            st.divider()
            st.caption(
                "Web モードでは設定はセッション内のみ保持されます。"
                "「設定」タブのブックマーク URL、または「自動収集アプリ (DL)」タブから設定付き ZIP を保存できます。"
            )

    return effective_key, gemini_model, auto_max_summaries


def _render_paper_cards(
    papers: List[Paper],
    effective_gemini_key: str,
    gemini_model: str,
) -> None:
    summary_cache: Dict[Tuple[str, str], str] = st.session_state.summary_cache

    for idx, paper in enumerate(papers, start=1):
        cache_key = (_paper_cache_key(paper), gemini_model)
        if not paper.summary_ja and cache_key in summary_cache:
            paper.summary_ja = summary_cache[cache_key]

        safe_title = html.escape(paper.title)
        safe_venue = html.escape(paper.venue or "Unknown Venue")
        safe_date = html.escape(paper.publication_date or "不明")
        authors_display = ", ".join(paper.authors[:6])
        if len(paper.authors) > 6:
            authors_display += f" ほか ({len(paper.authors)}名)"
        safe_authors = html.escape(authors_display or "著者情報なし")

        if paper.score >= 10:
            score_cls = "score-high"
        elif paper.score >= 4:
            score_cls = "score-mid"
        else:
            score_cls = "score-low"

        if paper.doi_url:
            title_html = f'<a href="{html.escape(paper.doi_url)}" target="_blank" rel="noopener">{safe_title}</a>'
        else:
            title_html = safe_title

        query_tags_html = "".join(
            f'<span class="meta-tag">{html.escape(q)}</span>' for q in paper.matched_queries
        )

        breakdown_html = ""
        if paper.score_breakdown:
            tags = "".join(
                f'<span class="score-tag">{html.escape(item)}</span>'
                for item in paper.score_breakdown
            )
            breakdown_html = f'<div class="score-tags">{tags}</div>'

        body_html = ""
        if paper.summary_ja:
            safe_sum = html.escape(paper.summary_ja).replace("\n", "<br>")
            body_html = (
                '<div class="summary-box">'
                '<div class="summary-label">Japanese Summary</div>'
                f"{safe_sum}"
                "</div>"
            )
        elif paper.abstract:
            safe_abs = html.escape(paper.abstract)
            body_html = f'<div class="abstract-text">{safe_abs}</div>'
        else:
            body_html = '<div class="abstract-text" style="color:#94A3B8;">アブストラクト情報がありません。</div>'

        card_html = (
            '<div class="paper-card">'
            '<div class="paper-card-top">'
            f'<div class="paper-title"><span class="paper-index">{idx:02d}</span>{title_html}</div>'
            f'<span class="score-pill {score_cls}">{paper.score} pt</span>'
            "</div>"
            '<div class="paper-meta">'
            f"<span>{safe_date}</span>"
            f"<span>&middot;</span>"
            f"<span>{safe_venue}</span>"
            f"{query_tags_html}"
            "</div>"
            f'<div class="paper-authors">{safe_authors}</div>'
            f"{breakdown_html}"
            f"{body_html}"
            "</div>"
        )
        st.markdown(card_html, unsafe_allow_html=True)

        # Compact interactive footer under card for on-demand summary / English abstract toggle
        if paper.summary_ja and paper.abstract:
            with st.expander("英語アブストラクトを表示"):
                st.write(paper.abstract)
        elif (not paper.summary_ja) and paper.abstract:
            btn_col, note_col = st.columns([1.4, 5.6])
            btn_disabled = not bool(effective_gemini_key)
            with btn_col:
                if st.button(
                    "日本語で要約",
                    key=f"ondemand_sum_{idx}_{_paper_cache_key(paper)}",
                    disabled=btn_disabled,
                    use_container_width=True,
                ):
                    with st.spinner("要約を生成しています..."):
                        ja_text = summarize_abstract_ja(
                            title=paper.title,
                            abstract=paper.abstract,
                            api_key=effective_gemini_key,
                            model=gemini_model,
                        )
                    if ja_text:
                        paper.summary_ja = ja_text
                        summary_cache[cache_key] = ja_text
                        st.rerun()
                    else:
                        st.warning("要約の生成に失敗しました。API キーやモデル名を確認してください。")
            with note_col:
                if btn_disabled:
                    st.caption("サイドバーで Gemini API キーを設定すると個別要約が利用できます。")


def _render_paper_table(papers: List[Paper]) -> None:
    rows = []
    for paper in papers:
        authors_display = ", ".join(paper.authors[:4])
        if len(paper.authors) > 4:
            authors_display += " et al."
        rows.append(
            {
                "スコア": paper.score,
                "タイトル": paper.title,
                "DOI / URL": paper.doi_url,
                "クエリ": ", ".join(paper.matched_queries),
                "著者": authors_display,
                "公開日": paper.publication_date,
                "掲載先": paper.venue,
                "要約 / アブストラクト": paper.summary_ja or paper.abstract,
            }
        )
    df = pd.DataFrame(rows)
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "DOI / URL": st.column_config.LinkColumn("DOI / URL"),
            "スコア": st.column_config.NumberColumn("スコア", format="%d pt"),
        },
    )


def _render_collection_tab(
    effective_gemini_key: str,
    gemini_model: str,
    auto_max_summaries: int,
    web_mode: bool,
) -> None:
    config = st.session_state.config
    enabled_queries = [
        q for q in config.get("queries", []) if q.get("enabled", True) and q.get("query", "").strip()
    ]

    # Top action bar
    bar_col1, bar_col2, bar_col3 = st.columns([2.4, 2.2, 1.4])
    with bar_col1:
        run_clicked = st.button(
            f"新着論文を収集（{len(enabled_queries)}クエリ / 直近{config['fetch']['days_back']}日）",
            type="primary",
            use_container_width=True,
            disabled=len(enabled_queries) == 0,
        )
    with bar_col2:
        opt_c1, opt_c2 = st.columns(2)
        with opt_c1:
            exclude_collected = st.checkbox("既読を除外", value=True)
        with opt_c2:
            save_new_ids = st.checkbox("既読に記録", value=True)
    with bar_col3:
        view_mode = st.radio(
            "表示形式",
            options=["カード", "テーブル"],
            horizontal=True,
            label_visibility="collapsed",
        )

    if len(enabled_queries) == 0:
        st.warning("有効な検索クエリがありません。「設定」タブからクエリを追加・有効化してください。")

    if run_clicked:
        progress_bar = st.progress(0.0, text="OpenAlex から新着論文を取得しています...")

        def on_progress(ratio: float, message: str) -> None:
            progress_bar.progress(min(max(ratio, 0.0), 1.0), text=message)

        papers, stats = collect_papers(
            config=config,
            exclude_collected=exclude_collected,
            collected_ids_path=DEFAULT_COLLECTED_IDS_PATH,
            gemini_api_key=effective_gemini_key,
            progress_callback=on_progress,
            save_new_ids=(save_new_ids and not web_mode),
            collected_ids_override=st.session_state.session_collected_ids if web_mode else None,
            gemini_model=gemini_model,
            max_auto_summaries=auto_max_summaries,
            work_fetcher=_cached_fetch_openalex_works,
        )
        if web_mode and save_new_ids:
            for paper in papers:
                st.session_state.session_collected_ids.update(paper.identity_keys())

        summary_cache: Dict[Tuple[str, str], str] = st.session_state.summary_cache
        for paper in papers:
            if paper.summary_ja:
                summary_cache[(_paper_cache_key(paper), gemini_model)] = paper.summary_ja

        st.session_state.papers = papers
        st.session_state.last_stats = stats
        progress_bar.empty()

    stats = st.session_state.last_stats
    if stats:
        for err in stats.get("errors") or []:
            st.error(err)
        st.markdown(
            '<div class="stats-strip">'
            f'<div class="stat-chip">表示<strong>{stats["returned"]}件</strong></div>'
            f'<div class="stat-chip">取得<strong>{stats["raw_fetched"]}件</strong></div>'
            f'<div class="stat-chip">重複除外後<strong>{stats["after_dedup"]}件</strong></div>'
            f'<div class="stat-chip">既読除外<strong>{stats["excluded_collected"]}件</strong></div>'
            f'<div class="stat-chip">ノイズ除外<strong>{stats["excluded_noise"]}件</strong></div>'
            "</div>",
            unsafe_allow_html=True,
        )

    papers: List[Paper] = st.session_state.papers
    if not papers:
        if stats is not None:
            st.markdown(
                '<div class="empty-state">'
                '<div class="empty-state-title">条件に一致する新着論文は見つかりませんでした</div>'
                '<div class="empty-state-desc">「設定」タブで対象期間を広げるか、検索クエリ・既読除外のチェックを見直して再度お試しください。</div>'
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="empty-state">'
                '<div class="empty-state-title">最新論文をスコアリングして一覧表示します</div>'
                '<div class="empty-state-desc">左上の「新着論文を収集」ボタンを押すと、OpenAlex API から論文を取得して関連度順に並べ替えます。検索キーワードや優先論文誌は「設定」タブから自由にカスタマイズできます。</div>'
                "</div>",
                unsafe_allow_html=True,
            )
        return

    today_str = date.today().isoformat()
    md_content = generate_markdown(papers, date_str=today_str)
    bib_content = generate_bibtex(papers)

    if web_mode:
        dl_col1, dl_col2, _ = st.columns([1.8, 1.8, 2.4])
        with dl_col1:
            st.download_button(
                label=f"Markdown をダウンロード ({today_str}.md)",
                data=md_content.encode("utf-8"),
                file_name=f"{today_str}.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with dl_col2:
            st.download_button(
                label=f"BibTeX をダウンロード ({today_str}.bib)",
                data=bib_content.encode("utf-8"),
                file_name=f"{today_str}.bib",
                mime="application/x-bibtex",
                use_container_width=True,
            )
    else:
        target_papers_dir = resolve_papers_dir(config, DEFAULT_PAPERS_DIR)
        act_col1, act_col2, act_col3 = st.columns(3)
        with act_col1:
            if st.button(f"{today_str}.md をローカル保存", use_container_width=True):
                saved_path = save_markdown(md_content, target_papers_dir, date_str=today_str)
                st.toast(f"保存しました: {saved_path}")
        with act_col2:
            st.download_button(
                label=f"Markdown (.md) ダウンロード",
                data=md_content.encode("utf-8"),
                file_name=f"{today_str}.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with act_col3:
            st.download_button(
                label=f"BibTeX (.bib) ダウンロード",
                data=bib_content.encode("utf-8"),
                file_name=f"{today_str}.bib",
                mime="application/x-bibtex",
                use_container_width=True,
            )

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
    if view_mode == "カード":
        _render_paper_cards(papers, effective_gemini_key, gemini_model)
    else:
        _render_paper_table(papers)


def _render_settings_tab(web_mode: bool) -> None:
    cfg = st.session_state.config
    ver = st.session_state.config_version

    # 1. Search queries
    st.markdown('<div class="section-heading">検索クエリ</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-desc">行の追加・削除・ON/OFF が可能です。AND / OR などの OpenAlex 検索構文が使えます。</div>',
        unsafe_allow_html=True,
    )
    queries_df = pd.DataFrame(
        cfg.get("queries") or [{"name": "", "query": "", "enabled": True}],
        columns=["enabled", "name", "query"],
    )
    edited_queries_df = st.data_editor(
        queries_df,
        num_rows="dynamic",
        use_container_width=True,
        key=f"queries_editor_{ver}",
        column_config={
            "enabled": st.column_config.CheckboxColumn("有効", default=True),
            "name": st.column_config.TextColumn("クエリ名", required=True),
            "query": st.column_config.TextColumn("検索式 (OpenAlex search)", required=True),
        },
    )

    st.divider()

    # 2. Scoring & Priority Journals
    st.markdown('<div class="section-heading">関連度スコアリング & 優先論文誌</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-desc">タイトル・アブストラクト・掲載誌・著者に応じてスコアを加点し、重要な論文を上位に表示します。</div>',
        unsafe_allow_html=True,
    )
    scoring = cfg.get("scoring", {})
    s_col1, s_col2, s_col3 = st.columns(3)
    with s_col1:
        high_kw_text = st.text_area(
            "高加点 (+5) キーワード",
            value=_list_to_lines(scoring.get("high_keywords", [])),
            height=130,
            help="1行に1キーワード",
            key=f"high_kw_{ver}",
        )
    with s_col2:
        med_kw_text = st.text_area(
            "中加点 (+2) キーワード",
            value=_list_to_lines(scoring.get("medium_keywords", [])),
            height=130,
            help="1行に1キーワード",
            key=f"med_kw_{ver}",
        )
    with s_col3:
        low_kw_text = st.text_area(
            "低加点 (+1) キーワード",
            value=_list_to_lines(scoring.get("low_keywords", [])),
            height=130,
            help="1行に1キーワード",
            key=f"low_kw_{ver}",
        )

    j_col, a_col = st.columns(2)
    with j_col:
        preset_categories = ["すべての分野"] + list(JOURNAL_PRESETS.keys())
        p_c1, p_c2 = st.columns([1.2, 2.2])
        with p_c1:
            selected_cat = st.selectbox(
                "論文誌プリセット（分野）",
                options=preset_categories,
                key=f"journal_preset_cat_{ver}",
            )
        with p_c2:
            preset_options = (
                get_all_preset_journals()
                if selected_cat == "すべての分野"
                else JOURNAL_PRESETS[selected_cat]
            )
            selected_presets = st.multiselect(
                "代表的な論文誌・プレプリントを選択",
                options=preset_options,
                placeholder="Nature, Science, arXiv ...",
                key=f"journal_preset_multi_{ver}",
            )
        if st.button(
            "選択した論文誌をリストに追加",
            key=f"add_preset_journals_{ver}",
            disabled=len(selected_presets) == 0,
        ):
            current_list = list(scoring.get("priority_journals", []))
            for j in selected_presets:
                if j not in current_list:
                    current_list.append(j)
            st.session_state.config["scoring"]["priority_journals"] = current_list
            st.session_state.config_version += 1
            st.rerun()

        journals_text = st.text_area(
            "優先ジャーナル・プレプリント (+3)",
            value=_list_to_lines(scoring.get("priority_journals", [])),
            height=130,
            help="1行に1つ（自由入力可）",
            key=f"journals_{ver}",
        )
    with a_col:
        authors_text = st.text_area(
            "ウォッチ研究者 (+4)",
            value=_list_to_lines(scoring.get("watched_authors", [])),
            height=130,
            help="1行に1名（英語表記推奨）",
            key=f"authors_{ver}",
        )
        exclude_text = st.text_area(
            "ノイズ除外キーワード",
            value=_list_to_lines(cfg.get("exclude_keywords", [])),
            height=115,
            help="タイトルまたはアブストラクトに含まれる論文を除外（1行に1つ）",
            key=f"exclude_keywords_{ver}",
        )

    st.divider()

    # 3. Fetch parameters
    st.markdown('<div class="section-heading">取得条件</div>', unsafe_allow_html=True)
    fetch = cfg.get("fetch", {})
    f_col1, f_col2, f_col3, f_col4 = st.columns(4)
    with f_col1:
        days_back = st.number_input(
            "対象期間（直近N日）",
            min_value=1,
            max_value=365,
            value=int(fetch.get("days_back", 7)),
            step=1,
            key=f"days_back_{ver}",
        )
    with f_col2:
        max_display = st.number_input(
            "表示上限件数",
            min_value=1,
            max_value=500,
            value=int(fetch.get("max_results_display", 50)),
            step=5,
            key=f"max_display_{ver}",
        )
    with f_col3:
        max_per_query = st.number_input(
            "クエリ毎取得上限",
            min_value=1,
            max_value=200,
            value=int(fetch.get("max_results_per_query", 25)),
            step=5,
            key=f"max_per_query_{ver}",
        )
    with f_col4:
        mailto = st.text_input(
            "OpenAlex メール（任意）",
            value=str(fetch.get("mailto", "")),
            placeholder="you@example.com",
            key=f"mailto_{ver}",
        )

    notif_cfg = cfg.get("notifications", {})
    discord_url = str(notif_cfg.get("discord_webhook_url", ""))
    slack_url = str(notif_cfg.get("slack_webhook_url", ""))
    notif_max_items = int(notif_cfg.get("max_items", 5))
    notify_on_empty = bool(notif_cfg.get("notify_on_empty", False))

    if not web_mode:
        with st.expander("ローカル自動収集時の通知設定（Discord / Slack Webhook）"):
            n_col1, n_col2 = st.columns(2)
            with n_col1:
                discord_url = st.text_input(
                    "Discord Webhook URL",
                    value=discord_url,
                    type="password",
                    placeholder="https://discord.com/api/webhooks/...",
                    key=f"discord_url_{ver}",
                )
            with n_col2:
                slack_url = st.text_input(
                    "Slack Incoming Webhook URL",
                    value=slack_url,
                    type="password",
                    placeholder="https://hooks.slack.com/services/...",
                    key=f"slack_url_{ver}",
                )
            n_col3, n_col4 = st.columns(2)
            with n_col3:
                notif_max_items = st.number_input(
                    "通知に含める上位件数",
                    min_value=1,
                    max_value=20,
                    value=notif_max_items,
                    step=1,
                    key=f"notif_max_items_{ver}",
                )
            with n_col4:
                notify_on_empty = st.checkbox(
                    "新着0件のときも通知する",
                    value=notify_on_empty,
                    key=f"notify_on_empty_{ver}",
                )

    # Save / Reset action row
    st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
    btn_col1, btn_col2 = st.columns([3, 1])
    save_label = "設定をセッションに適用" if web_mode else "設定を config.local.yaml に保存"
    with btn_col1:
        if st.button(save_label, type="primary", use_container_width=True):
            parsed_queries: List[Dict[str, Any]] = []
            for _, row in edited_queries_df.iterrows():
                q_name = str(row.get("name") or "").strip() if pd.notna(row.get("name")) else ""
                q_expr = str(row.get("query") or "").strip() if pd.notna(row.get("query")) else ""
                q_enabled = bool(row.get("enabled")) if pd.notna(row.get("enabled")) else True
                if q_name or q_expr:
                    parsed_queries.append(
                        {"name": q_name or q_expr[:40], "query": q_expr, "enabled": q_enabled}
                    )

            new_config = normalize_config(
                {
                    "fetch": {
                        "days_back": int(days_back),
                        "max_results_display": int(max_display),
                        "max_results_per_query": int(max_per_query),
                        "mailto": mailto.strip(),
                    },
                    "queries": parsed_queries,
                    "exclude_keywords": _lines_to_list(exclude_text),
                    "scoring": {
                        "high_keywords": _lines_to_list(high_kw_text),
                        "medium_keywords": _lines_to_list(med_kw_text),
                        "low_keywords": _lines_to_list(low_kw_text),
                        "priority_journals": _lines_to_list(journals_text),
                        "watched_authors": _lines_to_list(authors_text),
                    },
                    "notifications": {
                        "discord_webhook_url": discord_url.strip(),
                        "slack_webhook_url": slack_url.strip(),
                        "max_items": int(notif_max_items),
                        "notify_on_empty": bool(notify_on_empty),
                    },
                    "summary": {
                        "model": st.session_state.gemini_model,
                        "auto_max_papers": int(st.session_state.auto_max_summaries),
                    },
                    "output": {
                        "papers_dir": str(
                            (st.session_state.config.get("output") or {}).get("papers_dir") or ""
                        ).strip(),
                    },
                }
            )
            st.session_state.config = new_config
            if web_mode:
                st.success("設定を適用しました。下のブックマーク URL または YAML エクスポートで保存できます。")
            else:
                save_config(new_config, DEFAULT_LOCAL_PATH)
                st.session_state.config_source = "local"
                st.success("config.local.yaml に保存しました（Git 管理対象外）。")

    with btn_col2:
        if st.button("サンプルに戻す", use_container_width=True):
            example_cfg, _ = load_config(
                local_path=DEFAULT_EXAMPLE_PATH,
                example_path=DEFAULT_EXAMPLE_PATH,
            )
            st.session_state.config = example_cfg
            st.session_state.gemini_model = example_cfg["summary"]["model"]
            st.session_state.auto_max_summaries = example_cfg["summary"]["auto_max_papers"]
            st.session_state.config_version += 1
            st.rerun()

    st.divider()

    # 4. Bookmark URL & YAML Import/Export
    st.markdown('<div class="section-heading">設定の保存・共有（ブックマーク URL / YAML）</div>', unsafe_allow_html=True)
    share_col1, share_col2 = st.columns(2)

    with share_col1:
        st.caption("ブラウザでブックマークすると、次回アクセス時に現在の設定が自動復元されます（API キーや Webhook URL は含まれません）。")
        encoded_cfg = encode_config_to_param(st.session_state.config)
        bookmark_url = f"{DEFAULT_WEB_BASE_URL}?{URL_CONFIG_PARAM_KEY}={encoded_cfg}"

        u_c1, u_c2 = st.columns([2, 1])
        with u_c1:
            if st.button(
                "現在の設定を URL に反映",
                key=f"sync_url_param_{ver}",
                use_container_width=True,
            ):
                st.query_params[URL_CONFIG_PARAM_KEY] = encoded_cfg
                st.toast("アドレスバーを更新しました。そのままブックマークできます。")
        with u_c2:
            if st.button(
                "URL クリア",
                key=f"clear_url_param_{ver}",
                use_container_width=True,
            ):
                if URL_CONFIG_PARAM_KEY in st.query_params:
                    del st.query_params[URL_CONFIG_PARAM_KEY]
                st.toast("URL パラメータをクリアしました。")
        with st.expander("設定復元用 URL をコピー"):
            st.code(bookmark_url, language=None)

    with share_col2:
        st.caption("YAML ファイルとして保存・読み込みできます（GitHub Actions の `COLLECT_CONFIG_YAML` にもそのまま貼り付け可能です）。")
        st.download_button(
            label="現在の設定を YAML ダウンロード",
            data=export_config_yaml(st.session_state.config).encode("utf-8"),
            file_name="collecting_papers_config.yaml",
            mime="application/x-yaml",
            use_container_width=True,
        )
        uploaded = st.file_uploader(
            "YAML ファイルをインポート",
            type=["yaml", "yml"],
            key=f"yaml_uploader_{ver}",
            label_visibility="collapsed",
        )
        if uploaded is not None:
            if st.button("アップロードした YAML を適用", key=f"apply_upload_{ver}", use_container_width=True):
                try:
                    imported = import_config_yaml(uploaded.getvalue().decode("utf-8"))
                    st.session_state.config = imported
                    st.session_state.gemini_model = imported["summary"]["model"]
                    st.session_state.auto_max_summaries = imported["summary"]["auto_max_papers"]
                    st.session_state.config_version += 1
                    st.success("YAML 設定を読み込みました。")
                    st.rerun()
                except Exception as exc:
                    st.error(f"インポートに失敗しました: {exc}")


def _render_local_automation_tab(
    effective_gemini_key: str,
    gemini_model: str,
    auto_max_summaries: int,
) -> None:
    cfg = st.session_state.config
    target_papers_dir = resolve_papers_dir(cfg, DEFAULT_PAPERS_DIR)

    st.markdown('<div class="section-heading">保存先フォルダ設定</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-desc">自動収集・手動保存の Markdown レポートを保存するフォルダを指定できます（空欄の場合はアプリ内の <code>papers/</code> フォルダ）。</div>',
        unsafe_allow_html=True,
    )
    dir_col1, dir_col2 = st.columns([3.5, 1.2])
    with dir_col1:
        current_raw_dir = str((cfg.get("output") or {}).get("papers_dir") or "")
        new_papers_dir = st.text_input(
            "保存先フォルダのパス",
            value=current_raw_dir,
            placeholder=r"例: C:\gemini\papers または空欄でデフォルト (papers/)",
            label_visibility="collapsed",
            key=f"output_papers_dir_{st.session_state.config_version}",
        )
    with dir_col2:
        if st.button("保存先を適用", use_container_width=True):
            updated = normalize_config(cfg)
            updated["output"]["papers_dir"] = new_papers_dir.strip()
            save_config(updated, DEFAULT_LOCAL_PATH)
            st.session_state.config = updated
            st.session_state.config_source = "local"
            st.success(f"保存先を更新しました: `{resolve_papers_dir(updated, DEFAULT_PAPERS_DIR).resolve()}`")
            st.rerun()

    st.caption(f"現在の保存先: `{target_papers_dir.resolve()}`")

    st.divider()
    st.markdown('<div class="section-heading">自動収集・自動保存スケジュール</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-desc">アプリを開いていなくても、毎日決まった時刻に裏側で新着論文を収集し、上の保存先フォルダへ <code>YYYY-MM-DD.md</code> を自動保存します（Slack / Discord 通知設定にも対応）。</div>',
        unsafe_allow_html=True,
    )

    status = get_schedule_status()
    col_sched, col_now = st.columns(2)

    with col_sched:
        if status.get("registered"):
            next_run = status.get("next_run") or "確認中"
            st.success(f"自動収集は **ON** です（次回実行予定: {next_run}）")
        else:
            st.info("自動収集スケジュールは現在 **OFF** です。")

        selected_time = st.time_input(
            "毎日自動収集を実行する時刻",
            value=dt_time(8, 0),
            step=900,
            key="local_auto_time",
        )
        time_str = selected_time.strftime("%H:%M")

        b_c1, b_c2 = st.columns(2)
        with b_c1:
            if st.button(
                f"毎日 {time_str} で自動収集を ON",
                type="primary",
                use_container_width=True,
                disabled=not is_windows(),
            ):
                ok, msg = register_daily_schedule(time_str=time_str)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
        with b_c2:
            if st.button(
                "自動収集を OFF にする",
                use_container_width=True,
                disabled=not status.get("registered", False),
            ):
                ok, msg = unregister_daily_schedule()
                if ok:
                    st.info(msg)
                    st.rerun()
                else:
                    st.error(msg)

    with col_now:
        st.markdown(
            '<div class="feature-card">'
            "<h4>今すぐ自動収集＆ローカル保存</h4>"
            "<p>現在の設定で新着論文を収集し、指定した保存先フォルダへ <code>YYYY-MM-DD.md</code> として保存します。Webhook が設定されていれば通知も送信します。</p>"
            "</div>",
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
        run_c1, run_c2 = st.columns(2)
        with run_c1:
            if st.button("今すぐ収集して保存", type="primary", use_container_width=True):
                with st.spinner("新着論文を収集・保存しています..."):
                    papers, stats = collect_papers(
                        config=st.session_state.config,
                        exclude_collected=True,
                        collected_ids_path=DEFAULT_COLLECTED_IDS_PATH,
                        gemini_api_key=effective_gemini_key,
                        save_new_ids=True,
                        gemini_model=gemini_model,
                        max_auto_summaries=auto_max_summaries,
                    )
                    today_str = date.today().isoformat()
                    md_text = generate_markdown(papers, date_str=today_str)
                    saved_path = save_markdown(md_text, target_papers_dir, date_str=today_str)
                    notif = send_notifications(st.session_state.config, papers, date_str=today_str)
                    st.session_state.papers = papers
                    st.session_state.last_stats = stats
                notified = [k for k, v in notif.items() if v]
                extra = f" / 通知送信: {', '.join(notified)}" if notified else ""
                st.success(f"{len(papers)} 件を `{saved_path}` に保存しました{extra}")
        with run_c2:
            if st.button("保存フォルダを開く", use_container_width=True):
                if open_papers_folder(target_papers_dir):
                    st.toast("保存先フォルダを開きました。")
                else:
                    st.info(f"保存先: `{target_papers_dir.resolve()}`")

    st.divider()
    st.markdown('<div class="section-heading">保存済みの論文レポート</div>', unsafe_allow_html=True)
    saved_files = list_saved_reports(target_papers_dir, limit=15)
    if not saved_files:
        st.caption("この保存先フォルダにはまだレポートがありません。「今すぐ収集して保存」または自動収集を実行するとここに一覧表示され、クリックして内容を確認できます。")
    else:
        for report_path in saved_files:
            with st.expander(f"{report_path.name}"):
                content = report_path.read_text(encoding="utf-8")
                st.markdown(content)


def _render_download_tab() -> None:
    st.markdown('<div class="section-heading">自動収集アプリをダウンロードして使う</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-desc">この Web サイトで設定した検索キーワードや優先論文誌をそのまま含めた、ローカル実行・毎朝自動収集対応のアプリ一式（ZIP）をダウンロードできます。</div>',
        unsafe_allow_html=True,
    )

    col_local, col_cloud = st.columns(2)

    with col_local:
        st.markdown(
            '<div class="feature-card">'
            "<h4>ローカル自動収集版（Windows / macOS / Linux）</h4>"
            "<p>現在の設定を <code>config.local.yaml</code> として同梱した ZIP を生成します（API キー・Webhook URL は安全のため含まれません）。</p>"
            '<ol class="step-list">'
            "<li>下のボタンから ZIP をダウンロードして解凍</li>"
            "<li>Windows は <code>scripts\\start_app.bat</code> をダブルクリックして起動</li>"
            "<li>毎朝自動収集したい場合は PowerShell で <code>.\\scripts\\register_windows_task.ps1 -Time \"08:00\"</code> を実行</li>"
            "</ol>"
            "</div>",
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
        include_cfg = st.checkbox(
            "現在のカスタム設定を config.local.yaml として同梱する",
            value=True,
            key="dl_include_current_cfg",
        )
        zip_bytes = build_local_app_zip(
            current_config=st.session_state.config,
            include_current_config=include_cfg,
        )
        st.download_button(
            label="自動収集アプリ一式をダウンロード (.zip)",
            data=zip_bytes,
            file_name="collecting-papers-local.zip",
            mime="application/zip",
            type="primary",
            use_container_width=True,
        )

    with col_cloud:
        st.markdown(
            '<div class="feature-card">'
            "<h4>PC 電源オフでも動くクラウド自動収集（GitHub Actions）</h4>"
            "<p>GitHub リポジトリをフォークして Secrets を登録するだけで、毎朝 9:00（JST）に自動収集し、Discord / Slack へ新着上位論文を通知できます。</p>"
            '<ol class="step-list">'
            "<li>「設定」タブから現在の設定を YAML エクスポート</li>"
            "<li>GitHub の <code>Settings → Secrets → Actions</code> に <code>COLLECT_CONFIG_YAML</code> 等を登録</li>"
            "<li><code>Actions</code> タブの <strong>Daily Paper Collection</strong> を有効化</li>"
            "</ol>"
            "</div>",
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
        st.link_button(
            "GitHub リポジトリを開く",
            "https://github.com/kkaakkeehh-beep/Collecting-Papers",
            use_container_width=True,
        )


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    web_mode = is_web_mode()
    _init_session_state(web_mode)

    badge_html = (
        '<span class="mode-badge mode-badge-web">Web Mode</span>'
        if web_mode
        else '<span class="mode-badge mode-badge-local">Local Mode</span>'
    )
    st.markdown(
        '<div class="app-header">'
        "<div>"
        '<h1 class="app-title">Collecting Papers</h1>'
        '<div class="app-subtitle">OpenAlex から新着論文を自動収集・関連度スコアリングするパーソナル研究ツール</div>'
        "</div>"
        f"{badge_html}"
        "</div>",
        unsafe_allow_html=True,
    )

    if st.session_state.get("url_restore_warning"):
        st.warning(st.session_state.url_restore_warning)
    elif st.session_state.get("url_restore_success"):
        st.toast("ブックマーク URL から設定を復元しました。")
        st.session_state.url_restore_success = False

    effective_gemini_key, gemini_model, auto_max_summaries = _render_sidebar(web_mode)

    third_tab_label = "自動収集アプリ (DL)" if web_mode else "自動収集"
    tab_collect, tab_settings, tab_third = st.tabs(
        ["論文収集", "設定", third_tab_label]
    )
    with tab_collect:
        _render_collection_tab(
            effective_gemini_key,
            gemini_model,
            auto_max_summaries,
            web_mode,
        )
    with tab_settings:
        _render_settings_tab(web_mode)
    with tab_third:
        if web_mode:
            _render_download_tab()
        else:
            _render_local_automation_tab(
                effective_gemini_key,
                gemini_model,
                auto_max_summaries,
            )


if __name__ == "__main__":
    main()
