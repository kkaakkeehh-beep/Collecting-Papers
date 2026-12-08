"""Streamlit UI for the Generic New Paper Collector (Collecting Papers)."""

from __future__ import annotations

import os
from datetime import date
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from src.collector import (
    DEFAULT_COLLECTED_IDS_PATH,
    DEFAULT_PAPERS_DIR,
    Paper,
    collect_papers,
    generate_markdown,
    load_collected_ids,
    save_collected_ids,
    save_markdown,
)
from src.config_manager import (
    DEFAULT_EXAMPLE_PATH,
    DEFAULT_LOCAL_PATH,
    export_config_yaml,
    import_config_yaml,
    is_web_mode,
    load_config,
    normalize_config,
    save_config,
)
from src.presets import JOURNAL_PRESETS, get_all_preset_journals

st.set_page_config(
    page_title="新着論文収集アプリ | Collecting Papers",
    page_icon="📚",
    layout="wide",
)


def _lines_to_list(text: str) -> List[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _list_to_lines(items: List[str]) -> str:
    return "\n".join(items or [])


def _init_session_state(web_mode: bool) -> None:
    if "config" not in st.session_state:
        if web_mode:
            cfg, source = load_config(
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
    if "config_version" not in st.session_state:
        st.session_state.config_version = 0
    if "session_collected_ids" not in st.session_state:
        st.session_state.session_collected_ids = set()


def _render_sidebar(web_mode: bool) -> str:
    with st.sidebar:
        st.header("🧭 ステータス・オプション")

        if web_mode:
            st.info("🌐 **Web モード**（共有環境）\n\n設定・既読履歴はこのブラウザのセッション内のみ保持されます。YAML エクスポートで設定を手元に保存できます。")
        else:
            source = st.session_state.config_source
            if source == "local":
                st.success("💻 **ローカルモード**\n\n設定元: `config.local.yaml`")
            elif source == "example":
                st.info("💻 **ローカルモード**\n\n設定元: `config.example.yaml`（初回テンプレート）")
            else:
                st.warning("💻 **ローカルモード**\n\n設定元: デフォルト設定")

        st.divider()
        st.subheader("🤖 日本語要約（任意）")
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()
        user_key = st.text_input(
            "Gemini API キー",
            value=st.session_state.gemini_api_key,
            type="password",
            help="未入力の場合、環境変数 GEMINI_API_KEY があれば使用します。キーはセッション内のみ保持され、設定ファイルには保存されません。",
        )
        st.session_state.gemini_api_key = user_key

        effective_key = user_key.strip() or env_key
        if effective_key:
            st.caption("状態: Gemini 日本語3行要約が有効です")
        else:
            st.caption("状態: キー未設定（英語アブストラクトをそのまま表示）")

        st.divider()
        st.subheader("🗂️ 既読（収集済み）管理")
        if web_mode:
            collected_ids = st.session_state.session_collected_ids
        else:
            collected_ids = load_collected_ids(DEFAULT_COLLECTED_IDS_PATH)

        st.metric("記録済み論文ID数", len(collected_ids))
        if st.button("既読履歴をリセット", use_container_width=True, disabled=len(collected_ids) == 0):
            if web_mode:
                st.session_state.session_collected_ids = set()
            else:
                save_collected_ids([], DEFAULT_COLLECTED_IDS_PATH)
            st.success("既読履歴をリセットしました。")
            st.rerun()

        if web_mode:
            st.divider()
            st.caption(
                "💡 **毎朝の自動収集を使いたい場合**\n\n"
                "GitHub からアプリをダウンロードしてローカル実行すると、`auto_collect.py` による定期自動収集や Discord / Slack 通知が利用できます。"
            )

    return effective_key


def _render_paper_cards(papers: List[Paper]) -> None:
    for idx, paper in enumerate(papers, start=1):
        with st.container(border=True):
            col_title, col_score = st.columns([5, 1])
            with col_title:
                if paper.doi_url:
                    st.markdown(f"### {idx}. [{paper.title}]({paper.doi_url})")
                else:
                    st.markdown(f"### {idx}. {paper.title}")
            with col_score:
                st.metric("関連度スコア", f"{paper.score} pt")

            authors_display = ", ".join(paper.authors[:6])
            if len(paper.authors) > 6:
                authors_display += f" ほか ({len(paper.authors)}名)"
            if not authors_display:
                authors_display = "不明"

            meta_cols = st.columns(3)
            meta_cols[0].caption(f"📅 **公開日**: {paper.publication_date or '不明'}")
            meta_cols[1].caption(f"🏛️ **掲載先**: {paper.venue or '不明'}")
            meta_cols[2].caption(
                f"🔎 **該当クエリ**: {', '.join(paper.matched_queries) or '-'}"
            )
            st.caption(f"✍️ **著者**: {authors_display}")

            if paper.score_breakdown:
                st.caption(f"⭐ **スコア内訳**: {' / '.join(paper.score_breakdown)}")

            if paper.summary_ja:
                st.markdown("**日本語要約**")
                st.markdown(paper.summary_ja)
                if paper.abstract:
                    with st.expander("英語アブストラクトを表示"):
                        st.write(paper.abstract)
            elif paper.abstract:
                st.markdown("**Abstract**")
                st.write(paper.abstract)
            else:
                st.caption("*(アブストラクト情報なし)*")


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
                "リンク": paper.doi_url,
                "該当クエリ": ", ".join(paper.matched_queries),
                "著者": authors_display,
                "公開日": paper.publication_date,
                "ジャーナル／プレプリント": paper.venue,
                "要約 / アブストラクト": paper.summary_ja or paper.abstract,
            }
        )
    df = pd.DataFrame(rows)
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "リンク": st.column_config.LinkColumn("DOI / OpenAlex"),
            "スコア": st.column_config.NumberColumn("スコア", format="%d pt"),
        },
    )


def _render_collection_tab(effective_gemini_key: str, web_mode: bool) -> None:
    config = st.session_state.config
    enabled_queries = [
        q for q in config.get("queries", []) if q.get("enabled", True) and q.get("query", "").strip()
    ]

    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([2, 2, 2])
    with ctrl_col1:
        exclude_collected = st.checkbox(
            "既読（収集済み）を除外して新着のみ取得",
            value=True,
        )
    with ctrl_col2:
        save_new_ids = st.checkbox(
            "取得した論文を既読として記録する",
            value=True,
        )
    with ctrl_col3:
        view_mode = st.radio(
            "表示形式",
            options=["カード表示", "テーブル表示"],
            horizontal=True,
            label_visibility="collapsed",
        )

    run_clicked = st.button(
        f"🚀 新着論文を収集（有効クエリ: {len(enabled_queries)}件 / 直近{config['fetch']['days_back']}日間）",
        type="primary",
        use_container_width=True,
        disabled=len(enabled_queries) == 0,
    )

    if len(enabled_queries) == 0:
        st.warning("有効な検索クエリがありません。「⚙️ 設定管理」タブからクエリを追加・有効化してください。")

    if run_clicked:
        progress_bar = st.progress(0.0, text="論文収集を開始しています...")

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
        )
        if web_mode and save_new_ids:
            for paper in papers:
                st.session_state.session_collected_ids.update(paper.identity_keys())

        st.session_state.papers = papers
        st.session_state.last_stats = stats
        progress_bar.empty()

    stats = st.session_state.last_stats
    if stats:
        for err in stats.get("errors") or []:
            st.error(err)

        m_cols = st.columns(5)
        m_cols[0].metric("表示件数", stats["returned"])
        m_cols[1].metric("生取得数", stats["raw_fetched"])
        m_cols[2].metric("重複除外後", stats["after_dedup"])
        m_cols[3].metric("既読除外", stats["excluded_collected"])
        m_cols[4].metric("ノイズ除外", stats["excluded_noise"])

    papers: List[Paper] = st.session_state.papers
    if not papers:
        if stats is not None:
            st.info("条件に一致する新着論文は見つかりませんでした。対象期間やクエリ設定を見直してみてください。")
        else:
            st.info("「🚀 新着論文を収集」ボタンを押すと、OpenAlex API から最新論文を取得・スコアリングします。")
        return

    today_str = date.today().isoformat()
    md_content = generate_markdown(papers, date_str=today_str)

    if web_mode:
        st.download_button(
            label=f"⬇️ Markdownレポートをダウンロード ({today_str}.md)",
            data=md_content.encode("utf-8"),
            file_name=f"{today_str}.md",
            mime="text/markdown",
            type="primary",
            use_container_width=True,
        )
    else:
        act_col1, act_col2, _ = st.columns([2, 2, 4])
        with act_col1:
            if st.button(f"💾 papers/{today_str}.md にローカル保存", use_container_width=True):
                saved_path = save_markdown(md_content, DEFAULT_PAPERS_DIR, date_str=today_str)
                st.success(f"保存しました: `{saved_path}`")
        with act_col2:
            st.download_button(
                label=f"⬇️ Markdownをダウンロード ({today_str}.md)",
                data=md_content.encode("utf-8"),
                file_name=f"{today_str}.md",
                mime="text/markdown",
                use_container_width=True,
            )

    st.divider()
    if view_mode == "カード表示":
        _render_paper_cards(papers)
    else:
        _render_paper_table(papers)


def _render_settings_tab(web_mode: bool) -> None:
    cfg = st.session_state.config
    ver = st.session_state.config_version

    st.subheader("📥 設定のインポート / エクスポート")
    imp_col, exp_col = st.columns(2)
    with imp_col:
        uploaded = st.file_uploader(
            "YAML設定ファイルをインポート",
            type=["yaml", "yml"],
            key=f"yaml_uploader_{ver}",
        )
        if uploaded is not None:
            if st.button("アップロードした設定を適用", key=f"apply_upload_{ver}"):
                try:
                    raw_text = uploaded.getvalue().decode("utf-8")
                    imported = import_config_yaml(raw_text)
                    st.session_state.config = imported
                    st.session_state.config_version += 1
                    msg = (
                        "YAML設定を読み込みました。"
                        if web_mode
                        else "YAML設定を読み込みました。「config.local.yaml に保存」で永続化できます。"
                    )
                    st.success(msg)
                    st.rerun()
                except Exception as exc:
                    st.error(f"インポートに失敗しました: {exc}")

    with exp_col:
        st.write(
            "現在の設定を YAML ファイルとしてダウンロードできます（Web 版のバックアップやローカル版への移行に便利です）。"
        )
        st.download_button(
            label="⬇️ 現在の設定をYAMLエクスポート",
            data=export_config_yaml(cfg).encode("utf-8"),
            file_name="collecting_papers_config.yaml",
            mime="application/x-yaml",
            use_container_width=True,
        )

    st.divider()
    st.subheader("🔎 検索クエリリスト")
    st.caption("行の追加・編集・削除・ON/OFF切り替えが可能です。検索式では AND / OR などのOpenAlex検索構文が使えます。")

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
    st.subheader("🚫 ノイズ除外キーワード")
    exclude_text = st.text_area(
        "タイトルまたはアブストラクトに含まれる場合に除外するキーワード（1行に1つ）",
        value=_list_to_lines(cfg.get("exclude_keywords", [])),
        height=110,
        key=f"exclude_keywords_{ver}",
    )

    st.divider()
    st.subheader("⭐ 関連度スコアリング設定")
    scoring = cfg.get("scoring", {})
    s_col1, s_col2, s_col3 = st.columns(3)
    with s_col1:
        high_kw_text = st.text_area(
            "高加点 (+5) キーワード（1行に1つ）",
            value=_list_to_lines(scoring.get("high_keywords", [])),
            height=140,
            key=f"high_kw_{ver}",
        )
    with s_col2:
        med_kw_text = st.text_area(
            "中加点 (+2) キーワード（1行に1つ）",
            value=_list_to_lines(scoring.get("medium_keywords", [])),
            height=140,
            key=f"med_kw_{ver}",
        )
    with s_col3:
        low_kw_text = st.text_area(
            "低加点 (+1) キーワード（1行に1つ）",
            value=_list_to_lines(scoring.get("low_keywords", [])),
            height=140,
            key=f"low_kw_{ver}",
        )

    s_col4, s_col5 = st.columns(2)
    with s_col4:
        st.markdown("**優先ジャーナル・プレプリント (+3)**")
        preset_categories = ["すべて表示"] + list(JOURNAL_PRESETS.keys())
        selected_cat = st.selectbox(
            "分野プリセットから絞り込み",
            options=preset_categories,
            key=f"journal_preset_cat_{ver}",
        )
        preset_options = (
            get_all_preset_journals()
            if selected_cat == "すべて表示"
            else JOURNAL_PRESETS[selected_cat]
        )
        selected_presets = st.multiselect(
            "代表的な論文誌・プレプリントを選択して追加",
            options=preset_options,
            placeholder="例: Nature, Science, arXiv, NeurIPS ...",
            key=f"journal_preset_multi_{ver}",
        )
        if st.button(
            "➕ 選択した論文誌を下のリストに追加",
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
            "優先ジャーナル・プレプリント一覧（1行に1つ・自由入力可）",
            value=_list_to_lines(scoring.get("priority_journals", [])),
            height=140,
            key=f"journals_{ver}",
        )
    with s_col5:
        st.markdown("**ウォッチ研究者 (+4)**")
        authors_text = st.text_area(
            "注目する研究者名（1行に1つ・英語表記推奨）",
            value=_list_to_lines(scoring.get("watched_authors", [])),
            height=260,
            key=f"authors_{ver}",
        )

    st.divider()
    st.subheader("⏱️ 取得設定")
    fetch = cfg.get("fetch", {})
    f_col1, f_col2, f_col3, f_col4 = st.columns(4)
    with f_col1:
        days_back = st.number_input(
            "対象期間（直近N日間）",
            min_value=1,
            max_value=365,
            value=int(fetch.get("days_back", 7)),
            step=1,
            key=f"days_back_{ver}",
        )
    with f_col2:
        max_display = st.number_input(
            "1回の表示上限件数",
            min_value=1,
            max_value=500,
            value=int(fetch.get("max_results_display", 50)),
            step=5,
            key=f"max_display_{ver}",
        )
    with f_col3:
        max_per_query = st.number_input(
            "1クエリあたり取得件数",
            min_value=1,
            max_value=200,
            value=int(fetch.get("max_results_per_query", 25)),
            step=5,
            key=f"max_per_query_{ver}",
        )
    with f_col4:
        mailto = st.text_input(
            "OpenAlex Polite Pool 用メール（任意）",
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
        st.divider()
        st.subheader("🔔 ローカル自動収集時の通知設定（任意）")
        st.caption(
            "`auto_collect.py` を定期実行した際に、上位論文を Discord / Slack へ通知できます（`config.local.yaml` に保存され Git には含まれません）。"
        )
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

    st.divider()
    btn_col1, btn_col2 = st.columns([3, 1])
    save_label = (
        "✅ 設定をこのセッションに適用"
        if web_mode
        else "💾 設定を config.local.yaml に保存"
    )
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
                }
            )
            st.session_state.config = new_config
            if web_mode:
                st.success(
                    "設定をこのセッションに適用しました。次回以降も使いたい場合は上の「YAMLエクスポート」から手元に保存してください。"
                )
            else:
                save_config(new_config, DEFAULT_LOCAL_PATH)
                st.session_state.config_source = "local"
                st.success("`config.local.yaml` に設定を保存しました（Git管理対象外）。")

    with btn_col2:
        if st.button("🔄 サンプル設定に戻す", use_container_width=True):
            example_cfg, _ = load_config(
                local_path=DEFAULT_EXAMPLE_PATH,
                example_path=DEFAULT_EXAMPLE_PATH,
            )
            st.session_state.config = example_cfg
            st.session_state.config_version += 1
            st.info("`config.example.yaml` の内容を読み込みました。")
            st.rerun()


def main() -> None:
    web_mode = is_web_mode()
    _init_session_state(web_mode)

    st.title("📚 汎用・新着論文収集アプリ")
    st.caption(
        "OpenAlex API から最新論文を収集し、独自のキーワード・優先誌・研究者設定で関連度スコアリングします。"
    )

    effective_gemini_key = _render_sidebar(web_mode)

    tab_collect, tab_settings = st.tabs(["📚 収集・一覧", "⚙️ 設定管理"])
    with tab_collect:
        _render_collection_tab(effective_gemini_key, web_mode)
    with tab_settings:
        _render_settings_tab(web_mode)


if __name__ == "__main__":
    main()
