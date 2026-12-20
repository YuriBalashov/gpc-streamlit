from __future__ import annotations

from datetime import datetime, timezone
import html
import os
import secrets
from typing import Any

import streamlit as st

from gpc_core import (
    CANONICAL_COLUMNS,
    SCORE_HEADER,
    build_display_orders,
    default_descriptions,
    display_score_from_output,
    load_records,
    make_output_xlsx,
    make_progress_payload,
    output_score_from_display,
    read_progress_payload,
    score_values,
    validate_points,
    workbook_fingerprint,
)


st.set_page_config(page_title="Graded Pairwise Comparison", page_icon="GPC", layout="wide")


def css() -> None:
    st.markdown(
        """
        <style>
        .source-card { background: #E8F1FB; border-left: 6px solid #1F4E79; padding: 1.1rem 1.3rem; border-radius: .45rem; margin: .3rem 0 1rem 0; }
        .source-label { color: #1F4E79; font-size: .85rem; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; }
        .source-text { color: #17365D; font-size: 1.25rem; line-height: 1.45; margin-top: .35rem; }
        .translation-card { background: #FFF7E6; border-top: 5px solid #C55A11; padding: 1rem 1.1rem; border-radius: .45rem; min-height: 170px; }
        .translation-label { color: #9E480E; font-size: .9rem; font-weight: 700; letter-spacing: .02em; }
        .translation-text { color: #7F3108; font-size: 1.12rem; line-height: 1.45; margin-top: .45rem; white-space: pre-wrap; }
        .score-number { text-align: center; color: #3F3F3F; font-weight: 700; font-size: 1.1rem; }
        .score-description { text-align: center; color: #3F3F3F; font-size: .85rem; line-height: 1.15; }
        .small-note { color: #666; font-size: .88rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def safe_secret(name: str) -> str:
    value = os.getenv(name, "")
    if value:
        return value
    try:
        return str(st.secrets.get(name.lower(), ""))
    except Exception:
        return ""


def initialize_state() -> None:
    defaults: dict[str, Any] = {
        "fingerprint": None,
        "workbook_bytes": None,
        "records": [],
        "scores": {},
        "display_orders": {},
        "current_index": 0,
        "session_seed": secrets.token_hex(16),
        "points": 5,
        "descriptions": default_descriptions(5),
        "last_saved": None,
        "admin_unlocked": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def reset_review() -> None:
    for key in ("fingerprint", "workbook_bytes", "records", "scores", "display_orders"):
        st.session_state[key] = None if key in ("fingerprint", "workbook_bytes") else {}
    st.session_state.records = []
    st.session_state.current_index = 0
    st.session_state.last_saved = None
    st.session_state.pop("segment_picker", None)
    for key in list(st.session_state.keys()):
        if str(key).startswith("score_"):
            del st.session_state[key]


def load_uploaded_workbook(uploaded_file) -> None:
    workbook_bytes = uploaded_file.getvalue()
    fingerprint = workbook_fingerprint(workbook_bytes)
    if fingerprint == st.session_state.fingerprint:
        return
    records, _ = load_records(workbook_bytes)
    st.session_state.fingerprint = fingerprint
    st.session_state.workbook_bytes = workbook_bytes
    st.session_state.records = records
    st.session_state.scores = {record["id"]: record["input_score"] for record in records}
    st.session_state.display_orders = build_display_orders(records, st.session_state.session_seed)
    st.session_state.current_index = 0
    st.session_state.pop("segment_picker", None)
    st.session_state.last_saved = None
    for key in list(st.session_state.keys()):
        if str(key).startswith("score_"):
            del st.session_state[key]


def apply_progress(progress_file) -> None:
    payload = read_progress_payload(progress_file.getvalue())
    if payload.get("fingerprint") != st.session_state.fingerprint:
        st.error("This progress file belongs to a different input workbook. Upload the matching workbook first.")
        return
    st.session_state.scores.update(payload["scores"])
    valid_orders = {record["id"] for record in st.session_state.records}
    st.session_state.display_orders.update(
        {key: value for key, value in payload["display_orders"].items() if key in valid_orders}
    )
    for key in list(st.session_state.keys()):
        if str(key).startswith("score_"):
            del st.session_state[key]
    st.session_state.points = validate_points(payload.get("points", st.session_state.points))
    descriptions = payload.get("descriptions") or {}
    st.session_state.descriptions = {int(key): str(value) for key, value in descriptions.items()} or default_descriptions(st.session_state.points)
    st.success("Progress restored for the uploaded workbook.")


def persist_score(record_id: str, left_is_t1: bool, widget_key: str) -> None:
    display_score = int(st.session_state[widget_key])
    st.session_state.scores[record_id] = output_score_from_display(display_score, left_is_t1)
    st.session_state.last_saved = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def segment_label(record: dict[str, Any], scores: dict[str, int | None]) -> str:
    status = "saved" if scores.get(record["id"]) is not None else "not scored"
    return f"{record['id']} ({status})"


def render_admin() -> None:
    with st.sidebar.expander("Admin settings", expanded=False):
        password = st.text_input("Admin password", type="password", key="admin_password")
        expected = safe_secret("GPC_ADMIN_PASSWORD")
        if password and expected and secrets.compare_digest(password, expected):
            st.session_state.admin_unlocked = True
        if not st.session_state.admin_unlocked:
            if not expected:
                st.caption("Set the GPC_ADMIN_PASSWORD secret before using admin settings.")
            else:
                st.caption("Enter the configured admin password to unlock these controls.")
            return
        st.success("Admin settings unlocked for this session.")
        points = st.selectbox("Fixed points on the slider", [3, 5, 7, 9], index=[3, 5, 7, 9].index(st.session_state.points))
        if points != st.session_state.points:
            old = st.session_state.descriptions
            st.session_state.points = points
            st.session_state.descriptions = {
                value: old.get(value, default_descriptions(points)[value]) for value in score_values(points)
            }
            for key in list(st.session_state.keys()):
                if str(key).startswith("score_"):
                    del st.session_state[key]
        st.caption("Descriptions are shown below the slider and can be customized for the current review session.")
        for value in score_values(st.session_state.points):
            st.session_state.descriptions[value] = st.text_input(
                f"Description for {value}", value=st.session_state.descriptions.get(value, ""), key=f"desc_{value}"
            )
        st.info("Admin settings apply to the current review session. Put GPC_ADMIN_PASSWORD in Streamlit secrets for deployed use.")


def render_sidebar() -> None:
    st.sidebar.title("GPC review")
    uploaded_file = st.sidebar.file_uploader("Upload input.xlsx", type=["xlsx"], help="Use columns ID, Source, Translation 1, Translation 2, and T2–T1.")
    if uploaded_file is not None:
        try:
            load_uploaded_workbook(uploaded_file)
        except ValueError as exc:
            st.sidebar.error(str(exc))
    progress_file = st.sidebar.file_uploader("Resume from progress JSON", type=["json"], help="Upload a progress file created by this app after the matching workbook is loaded.")
    if progress_file is not None and st.session_state.fingerprint:
        progress_key = f"progress_{progress_file.name}_{progress_file.size}"
        if st.session_state.get("last_progress_key") != progress_key:
            try:
                apply_progress(progress_file)
                st.session_state.last_progress_key = progress_key
            except ValueError as exc:
                st.sidebar.error(str(exc))
    render_admin()
    if not st.session_state.records:
        return
    total = len(st.session_state.records)
    scored = sum(value is not None for value in st.session_state.scores.values())
    st.sidebar.metric("Segments scored", f"{scored} / {total}")
    labels = [segment_label(record, st.session_state.scores) for record in st.session_state.records]
    selected = st.sidebar.selectbox("Open segment", range(total), index=st.session_state.current_index, format_func=lambda index: labels[index], key="segment_picker")
    if selected != st.session_state.current_index:
        st.session_state.current_index = selected
    c1, c2 = st.sidebar.columns(2)
    with c1:
        if st.button("Previous", use_container_width=True, disabled=st.session_state.current_index <= 0):
            st.session_state.current_index -= 1
            st.session_state.segment_picker = st.session_state.current_index
            st.rerun()
    with c2:
        if st.button("Next", use_container_width=True, disabled=st.session_state.current_index >= total - 1):
            st.session_state.current_index += 1
            st.session_state.segment_picker = st.session_state.current_index
            st.rerun()
    if st.sidebar.button("Open next unscored", use_container_width=True):
        for offset in range(1, total + 1):
            candidate = (st.session_state.current_index + offset) % total
            if st.session_state.scores.get(st.session_state.records[candidate]["id"]) is None:
                st.session_state.current_index = candidate
                st.session_state.segment_picker = candidate
                st.rerun()
        st.sidebar.info("All segments have a saved score.")
    if st.sidebar.button("Start over with this workbook", use_container_width=True):
        st.session_state.scores = {record["id"]: None for record in st.session_state.records}
        st.session_state.current_index = 0
        st.session_state.segment_picker = 0
        for key in list(st.session_state.keys()):
            if str(key).startswith("score_"):
                del st.session_state[key]
        st.rerun()


def render_help() -> None:
    with st.expander("How to use GPC", expanded=False):
        tab1, tab2, tab3 = st.tabs(["Reviewer instructions", "Scoring key", "Admin notes"])
        with tab1:
            st.markdown(
                """
                1. Upload the Excel workbook. The first worksheet must contain one row per segment and the five columns `ID`, `Source`, `Translation 1`, `Translation 2`, and `T2–T1`.
                2. Choose a segment from the sidebar, or use **Previous**, **Next**, and **Open next unscored**. You can revisit any segment in any order.
                3. Read the blue source sentence first. The two orange translation panels are shown in a randomized left/right order for each segment. Their headings are deliberately neutral, so the original system identity is hidden during comparison.
                4. Move the slider to the position that describes the quality difference between the displayed left and right translations. Leaving the slider at zero records a tie.
                5. Move to another segment and continue. The score is stored in the current browser session immediately when the slider changes. Use **Download progress JSON** before closing if you need to resume after a browser reload or later session.
                6. When finished, click **Download completed XLSX**. The downloaded workbook restores genuine Translation 1 and Translation 2 order and fills column `T2–T1`.
                """
            )
        with tab2:
            st.markdown("The slider displayed in the comparison view is neutral: negative values favor the left panel and positive values favor the right panel. The app converts that choice back to the requested `T2–T1` convention using the hidden per-segment randomization.")
            st.markdown("- A negative output score means Translation 1 is better.\n- `0` means same or identical quality.\n- A positive output score means Translation 2 is better.")
        with tab3:
            st.markdown("An admin can unlock the number of fixed points and the descriptions shown under the slider. Configure the password as the `GPC_ADMIN_PASSWORD` secret in Streamlit Community Cloud. Admin settings are session-level controls, so they do not expose or alter the uploaded workbook.")


def render_comparison() -> None:
    records = st.session_state.records
    record = records[st.session_state.current_index]
    record_id = record["id"]
    left_is_t1 = st.session_state.display_orders.get(record_id, True)
    left_text = record["t1"] if left_is_t1 else record["t2"]
    right_text = record["t2"] if left_is_t1 else record["t1"]
    widget_key = f"score_{record_id}"
    values = score_values(st.session_state.points)
    if widget_key not in st.session_state:
        existing_output = st.session_state.scores.get(record_id)
        raw_display_score = display_score_from_output(existing_output, left_is_t1)
        st.session_state[widget_key] = max(values[0], min(values[-1], raw_display_score))
        if existing_output is None:
            st.session_state.scores[record_id] = 0

    st.markdown(f"### Segment {html.escape(str(record['id']))}")
    st.markdown(
        f'<div class="source-card"><div class="source-label">Source sentence</div><div class="source-text">{html.escape(record["source"])}</div></div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns(2, gap="medium")
    with left:
        st.markdown(f'<div class="translation-card"><div class="translation-label">Translation A</div><div class="translation-text">{html.escape(left_text)}</div></div>', unsafe_allow_html=True)
    with right:
        st.markdown(f'<div class="translation-card"><div class="translation-label">Translation B</div><div class="translation-text">{html.escape(right_text)}</div></div>', unsafe_allow_html=True)

    number_columns = st.columns(len(values))
    for column, value in zip(number_columns, values):
        with column:
            st.markdown(f'<div class="score-number">{value}</div>', unsafe_allow_html=True)
    st.slider(
        "Quality difference",
        min_value=values[0],
        max_value=values[-1],
        value=int(st.session_state[widget_key]),
        step=1,
        key=widget_key,
        on_change=persist_score,
        args=(record_id, left_is_t1, widget_key),
        label_visibility="collapsed",
        help="Negative values favor Translation A. Positive values favor Translation B. The app converts the result to T2–T1 in the downloaded workbook.",
    )
    description_columns = st.columns(len(values))
    descriptions = st.session_state.descriptions
    for column, value in zip(description_columns, values):
        with column:
            st.markdown(f'<div class="score-description"><strong>{html.escape(descriptions.get(value, ""))}</strong></div>', unsafe_allow_html=True)
    st.markdown('<div class="small-note">The left/right order is randomized per segment and remains stable while you work. The current score is stored in this session.</div>', unsafe_allow_html=True)
    if st.session_state.last_saved:
        st.caption(f"Last slider save: {st.session_state.last_saved}")


def render_downloads() -> None:
    if not st.session_state.records or not st.session_state.workbook_bytes:
        return
    progress_bytes = make_progress_payload(
        st.session_state.fingerprint,
        st.session_state.scores,
        st.session_state.display_orders,
        st.session_state.points,
        st.session_state.descriptions,
    )
    output_bytes = make_output_xlsx(st.session_state.workbook_bytes, st.session_state.records, st.session_state.scores)
    st.divider()
    st.subheader("Save your work")
    left, right = st.columns(2)
    with left:
        st.download_button("Download progress JSON", progress_bytes, file_name="gpc-progress.json", mime="application/json", use_container_width=True, help="Save this before closing if you may need to resume later.")
    with right:
        st.download_button("Download completed XLSX", output_bytes, file_name="gpc-output.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
    unscored = sum(value is None for value in st.session_state.scores.values())
    if unscored:
        st.warning(f"{unscored} segment(s) still have no saved score. The exported workbook will leave those cells blank.")
    else:
        st.success("All segments have a saved score. The XLSX is ready to download.")


def main() -> None:
    initialize_state()
    css()
    render_sidebar()
    st.title("Graded Pairwise Comparison")
    st.caption("Compare two translation outputs one segment at a time. The output workbook keeps the original Translation 1 / Translation 2 order.")
    render_help()
    if not st.session_state.records:
        st.info("Upload an Excel workbook from the sidebar to begin.")
        st.markdown("Required columns: `ID`, `Source`, `Translation 1`, `Translation 2`, and `T2–T1`. The fifth column may be empty in the input file.")
        return
    render_comparison()
    render_downloads()


if __name__ == "__main__":
    main()
