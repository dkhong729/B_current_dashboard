from __future__ import annotations

import math
import logging
import hashlib
import html
from datetime import datetime
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import db
import market_data
from csv_ingest import ParsedCSV, parse_upload_bytes, preview_frame
from i18n import metric_label, t
from market_sources import mops, tpex, twse


st.set_page_config(page_title="B Current Portfolio Intelligence", page_icon="B", layout="wide", initial_sidebar_state="expanded")
logger = logging.getLogger(__name__)

PALETTE = {
    "paper": "#F7FCFD",
    "white": "#FFFFFF",
    "aqua": "#00BFD6",
    "aqua_hover": "#00AFC7",
    "cyan": "#4FD8E4",
    "cyan_light": "#BDEFF3",
    "aqua_soft": "#EAFBFC",
    "aqua_pale": "#F7FCFD",
    "navy": "#123F48",
    "ink": "#173D45",
    "muted": "#648087",
    "line": "#D7EEF1",
    "green": "#2B8C73",
    "amber": "#B6862D",
    "red": "#B8525F",
}

DETAIL_METRICS = [
    "revenue",
    "gross_profit",
    "gross_margin",
    "operating_expenses",
    "pretax_income",
    "pretax_margin",
    "cash_and_cash_equivalents",
    "paid_in_capital",
    "retained_earnings",
]
PRIMARY_METRICS = ["revenue", "gross_margin", "pretax_income", "cash_and_cash_equivalents"]
RATIO_METRICS = {"gross_margin", "pretax_margin"}


def css() -> None:
    st.markdown(
        f"""
        <style>
        .stApp {{ background:{PALETTE['paper']}; color:{PALETTE['ink']}; }}
        .block-container {{ max-width:1240px; padding-top:1.15rem; padding-bottom:3rem; }}
        section[data-testid="stSidebar"] {{ background:{PALETTE['white']}; border-right:1px solid {PALETTE['line']}; }}
        section[data-testid="stSidebar"] > div {{ width:232px; }}
        h1 {{ color:{PALETTE['ink']}; font-size:2rem; line-height:1.12; font-weight:760; letter-spacing:0; margin-bottom:.3rem; }}
        h2 {{ color:{PALETTE['ink']}; font-size:1.25rem; line-height:1.25; font-weight:730; letter-spacing:0; margin:2.7rem 0 .9rem; }}
        h3 {{ color:{PALETTE['ink']}; font-size:1.08rem; line-height:1.3; font-weight:710; letter-spacing:0; }}
        p, div, label, span {{ font-size:15px; letter-spacing:0; }}
        .brand {{ color:{PALETTE['ink']}; font-size:1.45rem; font-weight:820; letter-spacing:.03em; }}
        .brand-small {{ color:{PALETTE['muted']}; font-size:.86rem; margin-top:.2rem; }}
        .login-wrap {{ min-height:calc(100vh - 4rem); display:grid; align-items:center; }}
        .login-inner {{ width:min(1080px,94vw); margin:auto; display:grid; grid-template-columns:56fr 44fr; gap:4.2rem; align-items:center; }}
        .login-line {{ font-size:3.75rem; line-height:1.08; color:{PALETTE['navy']}; font-weight:760; letter-spacing:0; margin:2.8rem 0 1.1rem; max-width:34rem; }}
        .login-support {{ color:{PALETTE['muted']}; font-size:1.1rem; line-height:1.75; max-width:27rem; }}
        .login-accent {{ width:7.4rem; height:.34rem; background:{PALETTE['aqua']}; border-radius:999px; margin-top:2.2rem; box-shadow:3.2rem 0 0 {PALETTE['cyan_light']}; }}
        .login-form {{ background:{PALETTE['white']}; border:1px solid {PALETTE['line']}; padding:2.2rem 2.1rem; box-shadow:0 22px 55px rgba(24,191,208,.11); }}
        .login-form-title {{ font-size:1.55rem; font-weight:730; color:{PALETTE['navy']}; margin-bottom:1.35rem; }}
        .subtle {{ color:{PALETTE['muted']}; }}
        .eyebrow {{ color:{PALETTE['aqua']}; font-weight:760; font-size:.8rem; text-transform:uppercase; letter-spacing:.06em; }}
        .rule {{ border-top:1px solid {PALETTE['line']}; margin:1.25rem 0 1.6rem; }}
        .numbers {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:1.4rem; align-items:end; margin:1.3rem 0 1.7rem; }}
        .number-block {{ border-top:1px solid {PALETTE['line']}; padding-top:.95rem; min-height:5.9rem; }}
        .number-block .value {{ color:{PALETTE['ink']}; font-size:2.35rem; line-height:1; font-weight:780; }}
        .number-block .label {{ color:{PALETTE['muted']}; margin-top:.4rem; }}
        .metric-grid {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:1.4rem; align-items:end; margin:1.3rem 0 1.7rem; }}
        .metric-block {{ border-top:1px solid {PALETTE['line']}; padding-top:.95rem; min-height:6.8rem; }}
        .metric-block .value {{ color:{PALETTE['ink']}; font-size:2rem; line-height:1.08; font-weight:780; overflow-wrap:anywhere; }}
        .metric-block .label {{ color:{PALETTE['muted']}; margin-top:.42rem; }}
        .metric-block .delta {{ color:{PALETTE['green']}; font-size:.86rem; margin-top:.35rem; line-height:1.45; }}
        .empty-state {{ border-top:2px solid {PALETTE['aqua']}; border-bottom:1px solid {PALETTE['line']}; padding:2.2rem 0; margin-top:1.2rem; background:linear-gradient(90deg,{PALETTE['aqua_pale']},#FFFFFF); }}
        .empty-state h2 {{ margin-top:0; font-size:1.75rem; }}
        .stepper {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:1rem; margin:1.1rem 0 1.8rem; }}
        .step {{ border-top:2px solid {PALETTE['cyan_light']}; padding-top:.65rem; color:{PALETTE['ink']}; }}
        .step.done {{ border-top-color:{PALETTE['aqua']}; }}
        .step .num {{ color:{PALETTE['aqua']}; font-weight:780; font-size:.78rem; }}
        .success-state {{ border-top:3px solid {PALETTE['aqua']}; background:#FFFFFF; padding:1.6rem 0 1rem; margin-top:1rem; }}
        .success-mark {{ color:{PALETTE['aqua']}; font-size:2.2rem; font-weight:800; line-height:1; }}
        .directory-header, .directory-row {{ display:grid; grid-template-columns:1.15fr .8fr .85fr .75fr .75fr .55fr .45fr .95fr; gap:.75rem; align-items:center; }}
        .directory-header {{ background:{PALETTE['aqua_soft']}; color:{PALETTE['navy']}; font-weight:730; padding:.74rem .85rem; border-top:1px solid {PALETTE['line']}; border-bottom:1px solid {PALETTE['line']}; }}
        .directory-row {{ background:#FFFFFF; padding:.76rem .85rem; border-bottom:1px solid {PALETTE['line']}; }}
        .directory-name {{ font-weight:760; color:{PALETTE['navy']}; }}
        .insight-list {{ border-top:1px solid {PALETTE['line']}; border-bottom:1px solid {PALETTE['line']}; padding:.8rem 0; }}
        .insight-item {{ padding:.45rem 0; color:{PALETTE['ink']}; }}
        .upload-panel {{ background:{PALETTE['white']}; border:1px dashed {PALETTE['aqua']}; padding:1.2rem; margin:1rem 0 1.2rem; }}
        .upload-panel h3 {{ margin:.1rem 0 .35rem; }}
        .status-header, .status-row {{ display:grid; grid-template-columns:1.35fr 1fr 1fr .8fr .78fr .78fr; gap:.8rem; align-items:center; }}
        .status-header {{ background:{PALETTE['aqua_soft']}; color:{PALETTE['navy']}; font-weight:720; padding:.72rem .85rem; border-top:1px solid {PALETTE['line']}; border-bottom:1px solid {PALETTE['line']}; }}
        .status-row {{ background:{PALETTE['white']}; padding:.72rem .85rem; border-bottom:1px solid {PALETTE['line']}; min-height:3.15rem; }}
        .status-company {{ font-weight:730; color:{PALETTE['navy']}; }}
        .badge {{ display:inline-flex; width:max-content; align-items:center; border-radius:999px; padding:.22rem .55rem; background:{PALETTE['aqua_soft']}; color:{PALETTE['navy']}; font-size:.82rem; font-weight:690; }}
        .badge.new {{ background:{PALETTE['aqua']}; color:#FFFFFF; }}
        .badge.warn {{ background:#FFF6DE; color:{PALETTE['amber']}; }}
        .soft-band {{ background:{PALETTE['aqua_pale']}; border-top:1px solid {PALETTE['line']}; border-bottom:1px solid {PALETTE['line']}; padding:1rem 0; margin:1.1rem 0 1.4rem; }}
        .nav-section {{ color:{PALETTE['muted']}; font-size:.78rem; font-weight:760; letter-spacing:.06em; text-transform:uppercase; margin:.75rem 0 .35rem; }}
        .radar-hero {{ display:grid; grid-template-columns:minmax(0,1fr) 20rem; gap:2rem; align-items:end; margin-bottom:1.3rem; }}
        .radar-actions {{ border-left:2px solid {PALETTE['line']}; padding-left:1rem; }}
        .change-item {{ border-top:1px solid {PALETTE['line']}; padding:1rem 0; display:grid; grid-template-columns:7rem minmax(0,1fr) auto; gap:1rem; align-items:center; }}
        .change-company {{ font-weight:760; color:{PALETTE['navy']}; }}
        .pipeline {{ display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:.75rem; margin:1rem 0 1.4rem; }}
        .pipeline-step {{ border-top:2px solid {PALETTE['aqua']}; padding-top:.7rem; min-height:4.5rem; }}
        .pipeline-step .count {{ font-size:1.75rem; font-weight:780; color:{PALETTE['ink']}; }}
        .stButton button {{ border-radius:999px; border:1px solid {PALETTE['line']}; color:{PALETTE['ink']}; background:{PALETTE['white']}; min-height:2.4rem; padding:.25rem 1rem; }}
        .stButton button:hover {{ border-color:{PALETTE['aqua']}; color:{PALETTE['ink']}; background:{PALETTE['aqua_soft']}; }}
        .primary-action button {{ background:{PALETTE['aqua']} !important; border-color:{PALETTE['aqua']} !important; color:white !important; }}
        .stButton button:focus, .stTextInput input:focus, .stTextArea textarea:focus, .stSelectbox div[data-baseweb="select"] > div:focus-within {{ border-color:{PALETTE['aqua']} !important; box-shadow:0 0 0 1px {PALETTE['aqua']} !important; }}
        div[data-testid="stDataFrame"] {{ border:1px solid {PALETTE['line']}; border-radius:4px; overflow:hidden; }}
        div[data-testid="stDataFrame"] [role="columnheader"] {{ background:{PALETTE['aqua_soft']} !important; }}
        div[data-baseweb="radio"] div[aria-checked="true"] {{ border-color:{PALETTE['aqua']} !important; }}
        div[data-baseweb="radio"] div[aria-checked="true"] div {{ background-color:{PALETTE['aqua']} !important; }}
        .stCheckbox [data-baseweb="checkbox"] div[aria-checked="true"] {{ background:{PALETTE['aqua']} !important; border-color:{PALETTE['aqua']} !important; }}
        .stTabs [data-baseweb="tab"][aria-selected="true"] {{ color:{PALETTE['navy']} !important; }}
        .stTabs [data-baseweb="tab-highlight"] {{ background-color:{PALETTE['aqua']} !important; }}
        a {{ color:{PALETTE['aqua_hover']} !important; }}
        section[data-testid="stSidebar"] div[role="radiogroup"] label {{ border-radius:999px; padding:.4rem .6rem; margin:.08rem 0; }}
        section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{ background:{PALETTE['aqua_soft']}; border-left:3px solid {PALETTE['aqua']}; color:{PALETTE['ink']}; font-weight:720; }}
        @media (max-width:900px) {{ .login-inner, .radar-hero {{ grid-template-columns:1fr; gap:2rem; }} .numbers, .metric-grid, .stepper, .pipeline {{ grid-template-columns:1fr 1fr; }} h1 {{ font-size:2rem; }} .login-line {{ font-size:2.45rem; }} }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def init_state() -> None:
    db.init_app_db()
    st.session_state.setdefault("lang", "zh")
    st.session_state.setdefault("current_page", "overview")
    st.session_state.setdefault("selected_company_id", None)
    st.session_state.setdefault("selected_quarter", default_quarter())
    st.session_state.setdefault("parsed_csv", None)
    st.session_state.setdefault("upload_company_id", None)
    st.session_state.setdefault("upload_mode", "existing")


def default_quarter() -> str:
    latest = db.get_latest_reporting_periods()
    if not latest.empty:
        periods = sorted(latest["latest_period"].dropna().unique().tolist(), key=db.period_sort_key)
        if periods:
            return periods[-1]
    return db.PERIODS[-1]


def lang() -> str:
    return st.session_state.get("lang", "zh")


def tr(key: str, **kwargs: object) -> str:
    return t(key, lang(), **kwargs)


def current_user_id() -> int | None:
    user = st.session_state.get("user") or {}
    try:
        user_id = int(user.get("id"))
    except (TypeError, ValueError):
        return None
    existing = db.query_df("SELECT id FROM users WHERE id = ?", (user_id,))
    return user_id if not existing.empty else None


def navigate_to(page: str, company_id: int | None = None) -> None:
    st.session_state.current_page = page
    if company_id is not None:
        st.session_state.selected_company_id = int(company_id)
        st.session_state.upload_company_id = int(company_id)
    st.rerun()


def reset_upload_flow(keep_company: bool = True) -> None:
    company_id = st.session_state.get("upload_company_id") if keep_company else None
    for key in ["last_import_result", "parsed_csv", "uploaded_csv_key", "uploaded_csv_name", "uploaded_csv_bytes"]:
        st.session_state.pop(key, None)
    if keep_company and company_id is not None:
        st.session_state.upload_company_id = company_id


def company_name(row: pd.Series | dict[str, Any]) -> str:
    key = "display_name_zh" if lang() == "zh" else "display_name_en"
    fallback = "display_name_en" if key == "display_name_zh" else "display_name_zh"
    return str(row.get(key) or row.get(fallback) or "")


def money(value: object) -> str:
    if value is None or pd.isna(value):
        return "-"
    return f"{float(value):,.0f}"


def pct_fmt(value: object, signed: bool = False) -> str:
    if value is None or pd.isna(value):
        return "-"
    prefix = "+" if signed and float(value) > 0 else ""
    return f"{prefix}{float(value) * 100:.1f}%"


def parse_dt(value: object) -> datetime | None:
    if value is None or pd.isna(value):
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", ""))
    except ValueError:
        return None


def date_fmt(value: object) -> str:
    dt = parse_dt(value)
    if dt is None:
        return tr("never")
    if lang() == "zh":
        return dt.strftime("%Y/%m/%d")
    return dt.strftime("%b %d, %Y").replace(" 0", " ")


def datetime_fmt(value: object) -> str:
    dt = parse_dt(value)
    if dt is None:
        return tr("never")
    if lang() == "zh":
        return dt.strftime("%Y/%m/%d %H:%M")
    return dt.strftime("%b %d, %Y %H:%M").replace(" 0", " ")


def days_since(value: object) -> str:
    dt = parse_dt(value)
    if dt is None:
        return tr("never")
    days = max((datetime.now() - dt).days, 0)
    return tr("today") if days == 0 else tr("days_ago", days=days)


def login_screen() -> None:
    st.markdown(
        f"""
        <div class="login-wrap">
          <div class="login-inner">
            <div>
              <div class="brand">{tr('app_name')}</div>
              <div class="brand-small">{tr('app_subtitle')}</div>
              <div class="login-line">{tr('login_line')}</div>
              <div class="login-support">{tr('login_support')}</div>
              <div class="login-accent"></div>
            </div>
            <div class="login-form">
              <div class="login-form-title">{tr('welcome_back')}</div>
        """,
        unsafe_allow_html=True,
    )
    username = st.text_input(tr("username"))
    password = st.text_input(tr("password"), type="password")
    st.markdown("<div class='primary-action'>", unsafe_allow_html=True)
    if st.button(tr("sign_in"), width="stretch"):
        if username.strip() and password.strip():
            st.session_state.user = {"id": 1, "username": username.strip(), "display_name": username.strip(), "role": "internal"}
            st.rerun()
        st.warning(tr("login_required"))
    st.markdown(f"</div><p class='subtle' style='margin-top:1.2rem'>{tr('internal_prototype')}</p></div></div></div>", unsafe_allow_html=True)


def sidebar() -> None:
    labels = {"overview": tr("portfolio_overview"), "portfolio": tr("portfolio"), "upload": tr("upload_financial_data")}
    visible = list(labels)
    with st.sidebar:
        st.markdown(f"<div class='brand'>{tr('app_name')}</div><div class='brand-small'>{tr('app_subtitle')}</div>", unsafe_allow_html=True)
        st.write("")
        st.markdown(f"<div class='nav-section'>{tr('portfolio_management')}</div>", unsafe_allow_html=True)
        current = st.session_state.current_page if st.session_state.current_page in visible else "portfolio"
        selected = st.radio(tr("portfolio"), visible, index=visible.index(current), format_func=lambda key: labels[key], label_visibility="collapsed")
        if selected != current:
            if selected == "upload":
                reset_upload_flow()
            st.session_state.current_page = selected
            st.rerun()
        st.write("")
        st.markdown(f"<div class='nav-section'>{tr('market_intelligence')}</div>", unsafe_allow_html=True)
        if st.button(tr("capital_market_radar"), width="stretch"):
            st.session_state.current_page = "market_radar"
            st.rerun()
        st.write("")
        st.caption(tr("current_user"))
        user = st.session_state.get("user", {})
        st.write(user.get("display_name", ""))
        choice = st.radio(tr("language"), ["zh", "en"], horizontal=True, index=0 if lang() == "zh" else 1, format_func=lambda key: tr("language_zh") if key == "zh" else tr("language_en"))
        if choice != lang():
            st.session_state.lang = choice
            st.rerun()
        if st.button(tr("logout"), width="stretch"):
            st.session_state.pop("user", None)
            st.rerun()


def global_header() -> None:
    titles = {
        "overview": tr("portfolio_overview"),
        "portfolio": tr("portfolio"),
        "upload": tr("upload_financial_data"),
        "company_detail": tr("company_dashboard"),
        "market_radar": tr("capital_market_radar"),
    }
    periods = list(reversed(db.PERIODS))
    left, right = st.columns([5, 1.35])
    with left:
        eyebrow = tr("company") if st.session_state.current_page == "company_detail" else tr("market_intelligence") if st.session_state.current_page == "market_radar" else st.session_state.selected_quarter
        st.markdown(f"<div class='eyebrow'>{eyebrow}</div><h1>{titles.get(st.session_state.current_page, tr('portfolio_overview'))}</h1>", unsafe_allow_html=True)
    with right:
        if st.session_state.current_page not in {"company_detail", "market_radar"}:
            selected = st.selectbox(tr("quarter"), periods, index=periods.index(st.session_state.selected_quarter) if st.session_state.selected_quarter in periods else 0)
            if selected != st.session_state.selected_quarter:
                st.session_state.selected_quarter = selected
                st.rerun()
    st.markdown("<div class='rule'></div>", unsafe_allow_html=True)


def number_row(items: list[tuple[str, str]]) -> None:
    html = "<div class='numbers'>"
    for value, label in items:
        html += f"<div class='number-block'><div class='value'>{value}</div><div class='label'>{label}</div></div>"
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def stepper(completed: int = 0) -> None:
    steps = ""
    for idx in range(1, 5):
        cls = "step done" if idx <= completed else "step"
        steps += f"<div class='{cls}'><div class='num'>0{idx}</div><div>{tr(f'upload_step_{idx}')}</div></div>"
    st.markdown(f"<div class='stepper'>{steps}</div>", unsafe_allow_html=True)


def empty_state(title: str, body: str, action: str | None = None, page: str = "upload") -> None:
    st.markdown(f"<div class='empty-state'><h2>{title}</h2><p class='subtle'>{body}</p></div>", unsafe_allow_html=True)
    if action:
        st.markdown("<div class='primary-action'>", unsafe_allow_html=True)
        if st.button(action):
            navigate_to(page)
        st.markdown("</div>", unsafe_allow_html=True)


def chart_style(fig: go.Figure, height: int = 310) -> go.Figure:
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=42, b=10),
        font=dict(color=PALETTE["ink"], family="Arial"),
        legend=dict(orientation="h", y=1.08, x=0),
        xaxis=dict(showgrid=False, linecolor=PALETTE["line"], title=tr("period")),
        yaxis=dict(gridcolor=PALETTE["line"]),
    )
    return fig


def update_status_frame(period: str) -> pd.DataFrame:
    companies = db.get_companies()
    if companies.empty:
        return pd.DataFrame()
    latest_periods = db.get_latest_reporting_periods()
    latest_uploads = db.get_latest_uploads()
    current = db.get_portfolio_metrics(period, "quarterly")
    current_ids = set(current["company_id"].tolist()) if not current.empty else set()
    rows: list[dict[str, Any]] = []
    for _, row in companies.iterrows():
        cid = int(row["id"])
        latest_period = None
        latest_row = latest_periods[latest_periods["company_id"] == cid]
        if not latest_row.empty:
            latest_period = latest_row.iloc[0]["latest_period"]
        upload_at = None
        upload_row = latest_uploads[latest_uploads["company_id"] == cid]
        if not upload_row.empty:
            upload_at = upload_row.iloc[0]["last_upload"]
        dt = parse_dt(upload_at)
        days = math.nan if dt is None else max((datetime.now() - dt).days, 0)
        has_current = cid in current_ids
        if latest_period is None:
            status = tr("no_data")
        elif not has_current:
            status = tr("missing")
        elif not math.isnan(days) and days > 90:
            status = tr("stale")
        else:
            status = tr("current")
        rows.append(
            {
                "company_id": cid,
                tr("company"): company_name(row),
                tr("latest_period"): latest_period or "-",
                tr("last_csv_upload"): date_fmt(upload_at),
                tr("days_since_update"): days_since(upload_at),
                tr("current_quarter_has_data"): tr("yes") if has_current else tr("no"),
                tr("status"): status,
            }
        )
    return pd.DataFrame(rows)


def render_status_rows(status: pd.DataFrame) -> None:
    headers = [tr("company"), tr("latest_period"), tr("last_csv_upload"), tr("days_since_update"), tr("status"), ""]
    st.markdown("<div class='status-header'>" + "".join(f"<div>{h}</div>" for h in headers) + "</div>", unsafe_allow_html=True)
    for _, row in status.iterrows():
        cols = st.columns([1.35, 1, 1, .8, .78, .78])
        with cols[0]:
            st.markdown(f"<div class='status-company'>{row[tr('company')]}</div>", unsafe_allow_html=True)
        with cols[1]:
            st.write(row[tr("latest_period")])
        with cols[2]:
            st.write(row[tr("last_csv_upload")])
        with cols[3]:
            st.write(row[tr("days_since_update")])
        with cols[4]:
            st.markdown(f"<span class='badge'>{row[tr('status')]}</span>", unsafe_allow_html=True)
        with cols[5]:
            if st.button(tr("view_short"), key=f"status-open-{row['company_id']}"):
                navigate_to("company_detail", int(row["company_id"]))


def overview_page() -> None:
    period = st.session_state.selected_quarter
    companies = db.get_companies()
    summary = db.portfolio_summary(period)
    st.markdown(f"<p class='subtle'>{tr('overview_intro')}</p>", unsafe_allow_html=True)
    if companies.empty:
        number_row([("0", tr("portfolio_companies")), ("0", tr("companies_with_current_data")), ("0", tr("companies_missing_current_data")), ("-", tr("latest_update"))])
        empty_state(tr("no_portfolio_data_title"), tr("no_portfolio_data_body"), tr("upload_first_financial_data"))
        return

    latest_uploads = db.get_latest_uploads()
    latest_update = "-" if latest_uploads.empty else date_fmt(latest_uploads["last_upload"].max())
    number_row(
        [
            (str(summary["company_count"]), tr("portfolio_companies")),
            (f"{summary['with_data']} / {summary['company_count']}", tr("companies_with_current_data")),
            (str(summary["missing"]), tr("companies_missing_current_data")),
            (latest_update, tr("latest_update")),
        ]
    )
    st.markdown(f"## {tr('data_update_status')}")
    status = update_status_frame(period)
    if status.empty:
        st.info(tr("empty_table_hint"))
    else:
        render_status_rows(status)

    st.markdown(f"## {tr('financial_performance')}")
    wide = db.get_portfolio_metrics(period, "quarterly")
    if wide.empty:
        st.info(tr("no_financial_data_title"))
        return
    wide = db.add_growth_columns(wide)
    number_row(
        [
            (pct_fmt(summary["median_qoq"], True), tr("median_revenue_qoq")),
            (pct_fmt(summary["median_yoy"], True), tr("median_revenue_yoy")),
            (pct_fmt(summary["median_gross_margin"]), tr("median_gross_margin")),
            (pct_fmt(summary["profitable_ratio"]), tr("profitable_ratio")),
        ]
    )
    if wide["company_id"].nunique() < 2:
        st.info(tr("single_company_note"))
        return
    hist_rows = []
    for q in db.PERIODS:
        s = db.portfolio_summary(q)
        hist_rows.append({"period": q, tr("median_revenue_qoq"): s["median_qoq"], tr("median_gross_margin"): s["median_gross_margin"], tr("profitable_ratio"): s["profitable_ratio"]})
    hist = pd.DataFrame(hist_rows)
    c1, c2 = st.columns(2)
    with c1:
        fig = px.line(hist, x="period", y=[tr("median_revenue_qoq"), tr("median_gross_margin")], markers=True, color_discrete_sequence=[PALETTE["aqua"], PALETTE["green"]])
        fig.update_yaxes(title=tr("ratio"), tickformat=".0%")
        st.plotly_chart(chart_style(fig), width="stretch", config={"displayModeBar": False})
    with c2:
        fig = px.line(hist, x="period", y=tr("profitable_ratio"), markers=True, color_discrete_sequence=[PALETTE["green"]])
        fig.update_yaxes(title=tr("ratio"), tickformat=".0%")
        st.plotly_chart(chart_style(fig), width="stretch", config={"displayModeBar": False})


def render_company_form(form_key: str) -> int | None:
    with st.form(form_key):
        name = st.text_input(tr("company_name_required"))
        industry = st.text_input(tr("industry"))
        impact_theme = st.text_input(tr("impact_theme"))
        notes = st.text_area(tr("notes"))
        submitted = st.form_submit_button(tr("save_company"))
    if not submitted:
        return None
    if not name.strip():
        st.warning(tr("company_name_required"))
        return None
    company_id = db.create_company({"name": name, "industry": industry, "impact_theme": impact_theme, "notes": notes})
    st.session_state.upload_company_id = company_id
    st.session_state.selected_company_id = company_id
    st.success(tr("company_created_named", name=name.strip()))
    return company_id


def render_company_edit_form(company: pd.Series | dict[str, Any], form_key: str) -> bool:
    with st.form(form_key):
        name = st.text_input(tr("company_name_required"), value=company_name(company))
        industry = st.text_input(tr("industry"), value=str(company.get("industry") or ""))
        impact_theme = st.text_input(tr("impact_theme"), value=str(company.get("impact_theme") or ""))
        status = st.text_input(tr("status"), value=str(company.get("status") or "Active"))
        notes = st.text_area(tr("notes"), value=str(company.get("notes") or ""))
        submitted = st.form_submit_button(tr("update_company"))
    if not submitted:
        return False
    if not name.strip():
        st.warning(tr("company_name_required"))
        return False
    db.update_company(
        int(company["id"]),
        {"name": name, "industry": industry, "impact_theme": impact_theme, "status": status, "notes": notes},
        current_user_id(),
    )
    st.success(tr("company_updated"))
    return True


def portfolio_page() -> None:
    companies = db.get_companies()
    if companies.empty:
        empty_state(tr("no_companies_created"), tr("no_portfolio_data_body"), tr("add_first_company"), "upload")
        return
    left, right = st.columns([4, 1.1])
    with left:
        search = st.text_input(tr("search"))
    with right:
        with st.popover(tr("add_company"), use_container_width=True):
            new_id = render_company_form("portfolio-create-company")
            if new_id:
                st.rerun()
    rows = companies.copy()
    rows["name"] = rows.apply(company_name, axis=1)
    if search:
        rows = rows[rows["name"].str.contains(search, case=False, na=False)]
    status = update_status_frame(st.session_state.selected_quarter)
    if not status.empty:
        rows = rows.merge(status[["company_id", tr("latest_period"), tr("last_csv_upload"), tr("status")]], left_on="id", right_on="company_id", how="left")
    headers = [tr("company"), tr("industry"), tr("impact_theme"), tr("latest_period"), tr("last_updated"), tr("status"), tr("view_short"), tr("actions")]
    st.markdown("<div class='directory-header'>" + "".join(f"<div>{h}</div>" for h in headers) + "</div>", unsafe_allow_html=True)
    for _, row in rows.iterrows():
        cols = st.columns([1.15, .8, .85, .75, .75, .55, .45, .95])
        with cols[0]:
            st.markdown(f"<div class='directory-name'>{row['name']}</div>", unsafe_allow_html=True)
        with cols[1]:
            st.write(row.get("industry") or "-")
        with cols[2]:
            st.write(row.get("impact_theme") or "-")
        with cols[3]:
            st.write(row.get(tr("latest_period"), "-"))
        with cols[4]:
            st.write(row.get(tr("last_csv_upload"), "-"))
        with cols[5]:
            st.markdown(f"<span class='badge'>{row.get(tr('status'), tr('no_data'))}</span>", unsafe_allow_html=True)
        with cols[6]:
            if st.button(tr("view_short"), key=f"portfolio-open-{row['id']}"):
                navigate_to("company_detail", int(row["id"]))
        with cols[7]:
            edit_col, delete_col = st.columns(2)
            with edit_col:
                with st.popover(tr("edit"), use_container_width=True):
                    if render_company_edit_form(row, f"portfolio-edit-company-{row['id']}"):
                        st.rerun()
            with delete_col:
                with st.popover(tr("delete"), use_container_width=True):
                    st.warning(tr("cannot_undo"))
                    confirm = st.checkbox(tr("confirm_delete_company"), key=f"portfolio-delete-confirm-{row['id']}")
                    if st.button(tr("delete_company"), key=f"portfolio-delete-company-{row['id']}", disabled=not confirm):
                        db.delete_company(int(row["id"]), current_user_id())
                        if st.session_state.get("selected_company_id") == int(row["id"]):
                            st.session_state.selected_company_id = None
                        st.success(tr("company_deleted"))
                        st.rerun()


def upload_page() -> None:
    st.markdown(f"<p class='subtle'>{tr('upload_intro')}</p>", unsafe_allow_html=True)
    if st.session_state.get("last_import_result"):
        stepper(4)
    else:
        stepper(0)
    companies = db.get_companies()
    selected_company_id: int | None = st.session_state.get("upload_company_id")
    if companies.empty:
        st.info(tr("no_companies_created"))
        st.session_state.upload_mode = "new"
        st.markdown(f"## {tr('create_first_company')}")
        selected_company_id = render_company_form("upload-first-company") or selected_company_id
    else:
        mode = st.radio(tr("choose_portfolio_company"), ["existing", "new"], horizontal=True, index=0 if st.session_state.upload_mode == "existing" else 1, format_func=lambda key: tr("choose_existing_company") if key == "existing" else tr("create_new_company"))
        st.session_state.upload_mode = mode
        if mode == "existing":
            ids = companies["id"].tolist()
            current = selected_company_id if selected_company_id in ids else ids[0]
            selected_company_id = st.selectbox(tr("choose_existing_company"), ids, index=ids.index(current), format_func=lambda cid: company_name(companies[companies["id"] == cid].iloc[0]))
            st.session_state.upload_company_id = int(selected_company_id)
        else:
            new_id = render_company_form("upload-create-company")
            if new_id:
                selected_company_id = new_id
                st.session_state.upload_mode = "existing"
                st.rerun()

    if not selected_company_id:
        return
    if st.session_state.get("last_import_result"):
        render_import_success()
        return
    st.markdown(f"<div class='upload-panel'><h3>{tr('upload_standardized_csv')}</h3><p class='subtle'>{tr('upload_drop_text')}</p><p class='subtle'>{tr('upload_supported_text')}</p></div>", unsafe_allow_html=True)
    uploaded = st.file_uploader(tr("upload_standardized_csv"), type=["csv"], label_visibility="collapsed")
    parsed: ParsedCSV | None = None
    if uploaded:
        try:
            raw_bytes = uploaded.getvalue()
        except Exception:
            logger.exception("Upload transport error")
            st.error(tr("upload_transport_error"))
            return
        digest_key = f"{uploaded.name}:{hashlib.sha256(raw_bytes).hexdigest()}"
        if st.session_state.get("uploaded_csv_key") != digest_key:
            st.session_state.uploaded_csv_key = digest_key
            st.session_state.uploaded_csv_name = uploaded.name
            st.session_state.uploaded_csv_bytes = raw_bytes
            st.session_state.parsed_csv = None
        try:
            parsed = parse_upload_bytes(st.session_state.uploaded_csv_bytes, st.session_state.uploaded_csv_name)
            st.session_state.parsed_csv = parsed
        except UnicodeDecodeError:
            logger.exception("CSV encoding error")
            st.error(tr("schema_invalid"))
            return
        except Exception:
            logger.exception("Unexpected CSV processing error")
            st.error(tr("unexpected_file_error"))
            return
    elif isinstance(st.session_state.get("parsed_csv"), ParsedCSV):
        parsed = st.session_state.parsed_csv
    if parsed is None:
        return

    st.markdown(f"## {tr('validate_csv')}")
    number_row(
        [
            (f"{parsed.periods[0]} - {parsed.periods[-1]}" if parsed.periods else "-", tr("header_period_range")),
            (f"{parsed.earliest_available_period} - {parsed.latest_available_period}" if parsed.available_periods else "-", tr("available_period_range")),
            (str(parsed.valid_value_count), tr("valid_values")),
            (str(parsed.missing_value_count), tr("missing_values")),
        ]
    )
    for warning in parsed.warnings:
        st.warning(tr("csv_warning", message=warning) if lang() == "zh" else tr("csv_warning"))
    if parsed.is_valid:
        st.success(tr("schema_valid"))
    else:
        st.error(tr("schema_invalid"))

    st.markdown(f"## {tr('preview')}")
    tab_q, tab_c = st.tabs([tr("quarterly"), tr("cumulative")])
    with tab_q:
        st.dataframe(humanize_preview(preview_frame(parsed, "quarterly")), hide_index=True, width="stretch")
    with tab_c:
        st.dataframe(humanize_preview(preview_frame(parsed, "cumulative")), hide_index=True, width="stretch")

    st.markdown("<div class='primary-action'>", unsafe_allow_html=True)
    if st.button(tr("import_data"), disabled=not parsed.is_valid, width="stretch"):
        try:
            result = db.import_financial_csv(int(selected_company_id), parsed)
            latest_period = db.get_latest_reporting_period(int(selected_company_id))
            if latest_period:
                st.session_state.selected_quarter = latest_period
            st.session_state.selected_company_id = int(selected_company_id)
            st.session_state.last_import_result = {
                **result,
                "company_id": int(selected_company_id),
                "company_name": company_name(db.get_company(int(selected_company_id))),
                "period_start": parsed.earliest_available_period or parsed.periods[0],
                "period_end": parsed.latest_available_period or parsed.periods[-1],
                "updated_at": db.now(),
            }
            st.session_state.parsed_csv = None
            st.session_state.uploaded_csv_key = None
            st.rerun()
        except Exception:
            logger.exception("Database import failed")
            st.error(tr("database_error"))
    st.markdown("</div>", unsafe_allow_html=True)


def render_import_success() -> None:
    result = st.session_state.get("last_import_result") or {}
    st.markdown(
        f"""
        <div class="success-state">
          <div class="success-mark">✓</div>
          <h2>{tr('import_complete_title')}</h2>
        </div>
        """,
        unsafe_allow_html=True,
    )
    number_row(
        [
            (str(result.get("company_name", "-")), tr("imported_company")),
            (f"{result.get('period_start', '-')} – {result.get('period_end', '-')}", tr("imported_period_range")),
            (str(result.get("inserted", 0)), tr("inserted_rows")),
            (str(result.get("updated", 0)), tr("updated_rows")),
        ]
    )
    number_row([(str(result.get("skipped", 0)), tr("skipped_rows")), (datetime_fmt(result.get("updated_at")), tr("last_updated"))])
    c1, c2 = st.columns([1, 1])
    with c1:
        st.markdown("<div class='primary-action'>", unsafe_allow_html=True)
        if st.button(tr("view_imported_company"), width="stretch"):
            company_id = int(result.get("company_id"))
            reset_upload_flow()
            navigate_to("company_detail", company_id)
        st.markdown("</div>", unsafe_allow_html=True)
    with c2:
        if st.button(tr("return_to_overview"), width="stretch"):
            reset_upload_flow()
            navigate_to("overview")
    if st.button(tr("upload_next_file"), width="stretch"):
        reset_upload_flow()
        st.rerun()


def humanize_preview(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    out = frame.copy()
    if "metric_code" in out.columns:
        out["metric_code"] = out["metric_code"].apply(lambda code: metric_label(str(code), lang()))
    return out.rename(columns={"metric_code": tr("metric"), "period": tr("period"), "value": tr("value")})


def company_detail_page() -> None:
    company_id = st.session_state.selected_company_id
    if not company_id:
        navigate_to("portfolio")
        return
    company = db.get_company(int(company_id))
    if st.button(tr("back_to_portfolio")):
        navigate_to("portfolio")
    latest_upload = db.get_latest_upload(int(company_id))
    title_col, control_col = st.columns([3.2, 1.35])
    with title_col:
        st.markdown(f"<div class='eyebrow'>{tr('company')}</div><h1>{company_name(company)}</h1>", unsafe_allow_html=True)
    with control_col:
        scope = st.radio(tr("quarter"), ["quarterly", "cumulative"], horizontal=True, index=0, format_func=lambda key: tr(key), label_visibility="collapsed", key=f"company-scope-{company_id}")
    periods = db.get_company_available_periods(int(company_id), scope)
    latest_period = periods[-1] if periods else None
    if periods:
        period_key = f"company-period-{company_id}-{scope}"
        selected_period = st.session_state.get(period_key)
        if selected_period not in periods:
            selected_period = latest_period
        period = st.selectbox(tr("period_selector"), periods, index=periods.index(selected_period), key=period_key)
    else:
        period = None
    meta = [
        f"{tr('industry')}: {company.get('industry') or '-'}",
        f"{tr('impact_theme')}: {company.get('impact_theme') or '-'}",
        f"{tr('latest_reporting_period')}: {latest_period or '-'}",
        f"{tr('last_updated')}: {date_fmt(latest_upload['uploaded_at'] if latest_upload else None)}",
        f"{tr('data_status')}: {tr('current') if latest_period else tr('no_data')}",
    ]
    st.markdown(f"<p class='subtle'>{' | '.join(meta)}</p>", unsafe_allow_html=True)
    hist = db.get_company_metrics_wide(int(company_id), scope)
    if hist.empty or not periods or period is None:
        st.markdown(f"<div class='empty-state'><h2>{tr('no_financial_data_title')}</h2><p class='subtle'>{tr('no_financial_data_body')}</p></div>", unsafe_allow_html=True)
        st.markdown("<div class='primary-action'>", unsafe_allow_html=True)
        if st.button(tr("upload_first_for_company")):
            navigate_to("upload", int(company_id))
        st.markdown("</div>", unsafe_allow_html=True)
        return
    available = hist.dropna(how="all", subset=db.METRIC_CODES).sort_values("period", key=lambda s: s.map(db.period_sort_key)).reset_index(drop=True)
    current = available[available["period"] == period].iloc[0]
    st.markdown(f"## {tr('main_financial_metrics')}")
    metric_summary_row(summary_items(available, period, scope, PRIMARY_METRICS))
    metric_summary_row(summary_items(available, period, scope, [code for code in DETAIL_METRICS if code not in PRIMARY_METRICS]))

    st.markdown(f"## {tr('company_financial_trends')}")
    c1, c2 = st.columns(2)
    with c1:
        render_line_chart(available, ["revenue"], tr("revenue_trend"), is_ratio=False)
    with c2:
        render_line_chart(available, ["gross_margin"], tr("gross_margin_trend"), is_ratio=True)
    c3, c4 = st.columns(2)
    with c3:
        render_line_chart(available, ["pretax_income"], tr("pretax_income_trend"), is_ratio=False)
    with c4:
        render_line_chart(available, ["cash_and_cash_equivalents"], tr("cash_level"), is_ratio=False)

    st.markdown(f"## {tr('performance_summary')}")
    render_performance_summary(available, period, scope)

    st.markdown(f"## {tr('financial_data')}")
    st.dataframe(financial_detail_table(available, period, scope), hide_index=True, width="stretch")
    render_financial_data_management(int(company_id), period, scope, current)

    st.markdown(f"## {tr('data_update_history')}")
    uploads = db.get_company_upload_history(int(company_id))
    if uploads.empty:
        st.info(tr("empty_table_hint"))
    else:
        display = uploads[["filename", "uploaded_at", "row_count", "period_start", "period_end", "status"]].copy()
        display["uploaded_at"] = display["uploaded_at"].apply(date_fmt)
        display["status"] = display["status"].apply(lambda value: tr(str(value)) if str(value) in {"imported"} else str(value))
        display["period_range"] = display["period_start"].fillna("-") + " – " + display["period_end"].fillna("-")
        display = display[["filename", "uploaded_at", "period_range", "status"]]
        display = display.rename(columns={"filename": tr("filename"), "uploaded_at": tr("uploaded_at"), "period_range": tr("available_period_range"), "status": tr("status")})
        st.dataframe(display, hide_index=True, width="stretch")


def format_metric_value(code: str, value: object) -> str:
    if code in {"gross_margin", "pretax_margin"}:
        return pct_fmt(value)
    return money(value)


def display_metric_value(code: str, value: object) -> str:
    text = format_metric_value(code, value)
    return "—" if text == "-" else text


def selected_period_row(hist: pd.DataFrame, period: str) -> pd.Series | None:
    row = hist[hist["period"] == period]
    return None if row.empty else row.iloc[0]


def previous_available_row(hist: pd.DataFrame, period: str) -> pd.Series | None:
    ordered = hist.sort_values("period", key=lambda s: s.map(db.period_sort_key)).reset_index(drop=True)
    matches = ordered.index[ordered["period"] == period].tolist()
    if not matches or matches[0] == 0:
        return None
    return ordered.iloc[matches[0] - 1]


def same_quarter_last_year_row(hist: pd.DataFrame, period: str) -> pd.Series | None:
    compact = str(period).replace(" ", "")
    if "Q" not in compact:
        return None
    year, quarter = compact.split("Q", 1)
    if not year.isdigit() or not quarter[:1].isdigit():
        return None
    candidates = [f"{int(year) - 1} Q{quarter[:1]}", f"{int(year) - 1}Q{quarter[:1]}"]
    for prior_period in candidates:
        row = selected_period_row(hist, prior_period)
        if row is not None:
            return row
    return None


def change_value(code: str, current_value: object, previous_value: object) -> str:
    if current_value is None or previous_value is None or pd.isna(current_value) or pd.isna(previous_value):
        return "—"
    if code in RATIO_METRICS:
        diff = float(current_value) - float(previous_value)
        prefix = "+" if diff > 0 else ""
        return f"{prefix}{diff * 100:.1f}pp"
    growth = db.calc_growth(current_value, previous_value)
    return "—" if pd.isna(growth) else pct_fmt(growth, signed=True)


def comparison_text(code: str, current: pd.Series, previous: pd.Series | None, yoy: pd.Series | None, scope: str) -> str:
    if scope != "quarterly":
        return f"{tr('qoq')} — · {tr('yoy')} —"
    qoq = change_value(code, current.get(code), previous.get(code) if previous is not None else None)
    yoy_value = change_value(code, current.get(code), yoy.get(code) if yoy is not None else None)
    return f"{tr('qoq')} {qoq} · {tr('yoy')} {yoy_value}"


def summary_items(hist: pd.DataFrame, period: str, scope: str, metrics: list[str]) -> list[tuple[str, str, str]]:
    current = selected_period_row(hist, period)
    if current is None:
        return []
    previous = previous_available_row(hist, period)
    yoy = same_quarter_last_year_row(hist, period)
    return [
        (
            display_metric_value(code, current.get(code)),
            metric_label(code, lang()),
            comparison_text(code, current, previous, yoy, scope),
        )
        for code in metrics
    ]


def metric_summary_row(items: list[tuple[str, str, str]]) -> None:
    html_parts = ["<div class='metric-grid'>"]
    for value, label, delta in items:
        html_parts.append(
            "<div class='metric-block'>"
            f"<div class='value'>{html.escape(value)}</div>"
            f"<div class='label'>{html.escape(label)}</div>"
            f"<div class='delta'>{html.escape(delta)}</div>"
            "</div>"
        )
    html_parts.append("</div>")
    st.markdown("".join(html_parts), unsafe_allow_html=True)


def financial_detail_table(hist: pd.DataFrame, period: str, scope: str) -> pd.DataFrame:
    current = selected_period_row(hist, period)
    previous = previous_available_row(hist, period) if scope == "quarterly" else None
    yoy = same_quarter_last_year_row(hist, period) if scope == "quarterly" else None
    rows: list[dict[str, str]] = []
    for code in DETAIL_METRICS:
        rows.append(
            {
                tr("metric"): metric_label(code, lang()),
                tr("current_period"): display_metric_value(code, current.get(code) if current is not None else None),
                tr("previous_quarter"): display_metric_value(code, previous.get(code) if previous is not None else None) if scope == "quarterly" else "—",
                tr("same_period_last_year"): display_metric_value(code, yoy.get(code) if yoy is not None else None) if scope == "quarterly" else "—",
                tr("qoq"): change_value(code, current.get(code) if current is not None else None, previous.get(code) if previous is not None else None) if scope == "quarterly" else "—",
                tr("yoy"): change_value(code, current.get(code) if current is not None else None, yoy.get(code) if yoy is not None else None) if scope == "quarterly" else "—",
            }
        )
    return pd.DataFrame(rows)


def metric_editor_value(code: str, value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    numeric = float(value)
    if code in RATIO_METRICS:
        return f"{numeric * 100:.2f}%"
    return f"{numeric:.6g}"


def parse_metric_input(code: str, raw_value: str) -> float | None:
    text = raw_value.strip()
    if not text:
        return None
    is_percent = text.endswith("%")
    clean = text[:-1] if is_percent else text
    clean = clean.replace(",", "")
    value = float(clean)
    if code in RATIO_METRICS and (is_percent or abs(value) > 1):
        value = value / 100
    return value


def render_financial_data_management(company_id: int, period: str, scope: str, current: pd.Series) -> None:
    with st.expander(tr("manage_financial_data")):
        st.markdown(f"### {tr('edit_current_period_data')}")
        st.caption(tr("blank_deletes_metric"))
        edited_values: dict[str, str] = {}
        with st.form(f"financial-edit-{company_id}-{period}-{scope}"):
            columns = st.columns(3)
            for idx, code in enumerate(DETAIL_METRICS):
                with columns[idx % 3]:
                    edited_values[code] = st.text_input(metric_label(code, lang()), value=metric_editor_value(code, current.get(code)), key=f"financial-input-{company_id}-{period}-{scope}-{code}")
            submitted = st.form_submit_button(tr("save_financial_data"))
        if submitted:
            parsed_values: dict[str, float | None] = {}
            errors: list[str] = []
            for code, raw_value in edited_values.items():
                try:
                    parsed_values[code] = parse_metric_input(code, raw_value)
                except ValueError:
                    errors.append(metric_label(code, lang()))
            if errors:
                st.error(", ".join(errors))
            else:
                for code, value in parsed_values.items():
                    if value is None:
                        db.delete_financial_metric_by_key(company_id, period, scope, code, current_user_id())
                    else:
                        db.upsert_manual_financial_metric(company_id, period, scope, code, value, current_user_id())
                st.success(tr("financial_data_updated"))
                st.rerun()

        st.markdown(f"### {tr('delete_current_period_data')}")
        st.warning(tr("cannot_undo"))
        confirm_key = f"financial-period-delete-confirm-{company_id}-{period}-{scope}"
        confirm = st.checkbox(tr("confirm_delete_period_data"), key=confirm_key)
        if st.button(tr("delete_current_period_data"), key=f"financial-period-delete-{company_id}-{period}-{scope}", disabled=not confirm):
            deleted_count = db.delete_financial_period(company_id, period, scope, current_user_id())
            st.success(tr("period_data_deleted", count=deleted_count))
            st.rerun()


def radar_date(value: object) -> str:
    dt = parse_dt(value)
    if dt is None:
        return "—"
    return dt.strftime("%Y/%m/%d")


def radar_datetime(value: object) -> str:
    dt = parse_dt(value)
    if dt is None:
        return "尚未同步" if lang() == "zh" else "Not synced"
    return dt.strftime("%Y/%m/%d %H:%M") if lang() == "zh" else dt.strftime("%b %d, %Y %H:%M").replace(" 0", " ")


def radar_money(value: object, digits: int = 0) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):,.{digits}f}"


def radar_pct(value: object) -> str:
    return "—" if value is None or pd.isna(value) else f"{float(value) * 100:+.1f}%"


def source_column_config() -> dict[str, Any]:
    return {"來源": st.column_config.LinkColumn("來源", display_text="官方來源 ↗")}


def render_source_panel(status: pd.DataFrame, links: list[tuple[str, str, str]]) -> None:
    st.markdown(f"## {tr('data_sources')}")
    if not status.empty:
        display = status[["source_code", "dataset_code", "status", "record_count", "finished_at", "source_date", "error_message"]].copy()
        display["finished_at"] = display["finished_at"].apply(radar_datetime)
        display = display.rename(columns={"source_code": tr("institution"), "dataset_code": tr("dataset"), "status": tr("status"), "record_count": tr("row_count"), "finished_at": tr("last_synced"), "source_date": tr("source_date"), "error_message": tr("error_message")})
        st.dataframe(display, hide_index=True, width="stretch")
    cols = st.columns(min(len(links), 4) or 1)
    for idx, (label, _, url) in enumerate(links):
        with cols[idx % len(cols)]:
            st.link_button(label, url, width="stretch")


def render_watchlist_controls(frame: pd.DataFrame, code_col: str = "company_code") -> None:
    if frame.empty or code_col not in frame.columns:
        return
    options = frame[code_col].dropna().astype(str).drop_duplicates().tolist()
    if not options:
        return
    with st.expander(tr("watchlist_settings")):
        selected = st.selectbox(tr("choose_company"), options, format_func=lambda code: f"{code} {frame[frame[code_col].astype(str) == code]['company_name'].iloc[0]}")
        current = frame[frame[code_col].astype(str) == selected].iloc[0]
        watched = bool(current.get("watched", 0))
        note = st.text_input(tr("watch_note"), value=str(current.get("watch_note") or ""), key=f"watch-note-{code_col}-{selected}")
        label = "★ " + tr("remove_watch") if watched else "☆ " + tr("add_watch")
        if st.button(label, key=f"watch-toggle-{code_col}-{selected}"):
            market_data.set_watchlist(selected, not watched, note)
            st.rerun()


def radar_table(frame: pd.DataFrame, columns: list[str], rename: dict[str, str], code_col: str = "company_code") -> None:
    if frame.empty:
        st.info(tr("empty_table_hint"))
        return
    display = frame.copy()
    if "watched" in display.columns:
        display["watch"] = display["watched"].apply(lambda value: "★" if int(value or 0) else "☆")
    if "monthly_yoy" in display.columns:
        display["monthly_yoy"] = display["monthly_yoy"].apply(radar_pct)
    if "ytd_yoy" in display.columns:
        display["ytd_yoy"] = display["ytd_yoy"].apply(radar_pct)
    for money_col in ["capital_thousand", "auction_shares", "minimum_bid_price", "minimum_winning_price", "maximum_winning_price", "weighted_average_bid_price", "actual_underwriting_price", "reference_price"]:
        if money_col in display.columns:
            display[money_col] = display[money_col].apply(lambda value: radar_money(value, 2 if money_col.endswith("price") or money_col == "reference_price" else 0))
    for date_col in ["first_seen_at", "application_date", "review_committee_date", "board_approval_date", "regulator_record_date", "listing_date", "registration_date", "auction_start_date", "auction_end_date", "opening_date", "listing_or_delivery_date"]:
        if date_col in display.columns:
            display[date_col] = display[date_col].apply(radar_date)
    if "source_url" in display.columns:
        display["source_url"] = display["source_url"].fillna("")
    selected = [col for col in columns if col in display.columns]
    output = display[selected].rename(columns=rename)
    st.dataframe(output, hide_index=True, width="stretch", column_config=source_column_config())
    render_watchlist_controls(frame, code_col)


def capital_market_radar_page() -> None:
    db.init_app_db()
    if not st.session_state.get("market_radar_auto_refreshed"):
        with st.spinner(tr("refreshing_market_data")):
            st.session_state.market_radar_last_refresh_result = market_data.maybe_refresh_market_data()
        st.session_state.market_radar_auto_refreshed = True

    status = market_data.market_source_status()
    last_sync = market_data.last_successful_refresh()
    st.markdown(
        f"""
        <div class="radar-hero">
          <div>
            <div class="eyebrow">{tr('official_public_data')}</div>
            <h1>{tr('capital_market_radar')}</h1>
            <p class="subtle">{tr('capital_market_subtitle')}</p>
            <p class="subtle">{tr('capital_market_support')}</p>
          </div>
          <div class="radar-actions">
            <div class="subtle">{tr('last_synced')}</div>
            <h3>{radar_datetime(last_sync.isoformat() if last_sync else None)}</h3>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    action_col, link_col = st.columns([1, 1])
    with action_col:
        if st.button(tr("refresh_now"), width="stretch"):
            with st.spinner(tr("refreshing_market_data")):
                st.session_state.market_radar_last_refresh_result = market_data.refresh_market_data()
            st.rerun()
    with link_col:
        st.link_button(tr("official_ipo_hub"), twse.IPO_HUB_URL, width="stretch")

    filter_cols = st.columns([2.2, 1.4, 1, 1])
    with filter_cols[0]:
        search = st.text_input(tr("radar_search"))
    with filter_cols[1]:
        range_label = st.radio(tr("time_range"), ["7D", "30D", "90D", "All"], horizontal=True, index=1)
    with filter_cols[2]:
        watch_only = st.checkbox(tr("watchlist_only"))
    with filter_cols[3]:
        high_growth_only = st.checkbox(tr("high_growth_only"))
    days = None if range_label == "All" else int(range_label.rstrip("D"))

    tabs = st.tabs([tr("overview"), tr("recent_public_companies"), tr("ipo_progress"), tr("emerging_activity"), tr("auction_events")])
    with tabs[0]:
        radar_overview_tab(days or market_data.RECENT_DAYS_DEFAULT, search, watch_only, high_growth_only, status)
    with tabs[1]:
        radar_public_companies_tab(days, search, watch_only, high_growth_only, status)
    with tabs[2]:
        radar_ipo_tab(search, watch_only, status)
    with tabs[3]:
        radar_emerging_tab(days, search, watch_only, status)
    with tabs[4]:
        radar_auction_tab(search, watch_only, status)


def radar_overview_tab(days: int, search: str, watch_only: bool, high_growth_only: bool, status: pd.DataFrame) -> None:
    summary = market_data.radar_summary(days)
    number_row(
        [
            (str(summary["recent_public"]), tr("recent_public_metric")),
            (str(summary["active_ipo"]), tr("active_ipo_metric")),
            (str(summary["recent_emerging"]), tr("recent_emerging_metric")),
            (str(summary["upcoming_auction"]), tr("upcoming_auction_metric")),
        ]
    )
    st.markdown(f"## {tr('latest_changes')}")
    changes = market_data.market_changes(days)
    if changes.empty:
        st.info(tr("no_recent_changes"))
    else:
        for _, row in changes.head(12).iterrows():
            badge = tr(str(row["event_type"]).lower()) if str(row["event_type"]).lower() in {"new_public_company", "new_ipo_application", "ipo_stage_changed", "new_emerging_registration", "new_auction", "auction_started", "auction_result_updated", "listing_date_updated", "revenue_data_updated"} else row["event_type"]
            st.markdown(
                f"""
                <div class="change-item">
                  <div><span class="badge new">{html.escape(str(badge))}</span></div>
                  <div>
                    <div class="change-company">{html.escape(str(row.get('company_name') or row.get('company_code') or '-'))}</div>
                    <div class="subtle">{html.escape(str(row.get('old_value') or ''))} → {html.escape(str(row.get('new_value') or ''))}</div>
                  </div>
                  <a href="{html.escape(str(row.get('source_url') or '#'))}" target="_blank">官方來源 ↗</a>
                </div>
                """,
                unsafe_allow_html=True,
            )
    st.markdown(f"## {tr('market_pipeline')}")
    counts = market_data.pipeline_counts()
    html_steps = "".join(f"<div class='pipeline-step'><div class='count'>{count}</div><div>{html.escape(stage)}</div></div>" for stage, count in counts.items())
    st.markdown(f"<div class='pipeline'>{html_steps}</div>", unsafe_allow_html=True)
    if search:
        st.markdown(f"## {tr('company_search_results')}")
        lookup = market_data.company_lookup(search)
        for label, frame in [(tr("recent_public_companies"), lookup["public_companies"]), (tr("ipo_progress"), lookup["ipo_applications"]), (tr("emerging_activity"), lookup["emerging_registrations"]), (tr("auction_events"), lookup["auction_events"])]:
            st.markdown(f"### {label}")
            radar_table(frame.head(20), ["watch", "company_code", "company_name", "normalized_stage", "revenue_month", "monthly_yoy", "status", "source_url"], {"watch": tr("watch"), "company_code": tr("code"), "company_name": tr("company_name"), "normalized_stage": tr("current_stage"), "revenue_month": tr("latest_revenue_month"), "monthly_yoy": tr("monthly_revenue_yoy"), "status": tr("status"), "source_url": tr("source")})
    upcoming = market_data.upcoming_auctions()
    if not upcoming.empty:
        st.markdown(f"## {tr('upcoming_auctions')}")
        radar_table(upcoming, ["watch", "company_name", "security_code", "auction_start_date", "auction_end_date", "minimum_bid_price", "auction_shares", "lead_underwriter", "source_url"], {"watch": tr("watch"), "company_name": tr("company"), "security_code": tr("code"), "auction_start_date": tr("auction_start"), "auction_end_date": tr("auction_end"), "minimum_bid_price": tr("minimum_bid_price"), "auction_shares": tr("auction_shares"), "lead_underwriter": tr("lead_underwriter"), "source_url": tr("source")}, "security_code")
    render_source_panel(status, [(tr("official_ipo_hub"), "TWSE/MOPS", twse.IPO_HUB_URL)])


def radar_public_companies_tab(days: int | None, search: str, watch_only: bool, high_growth_only: bool, status: pd.DataFrame) -> None:
    frame = market_data.public_companies(days, search, watch_only, high_growth_only)
    if not frame.empty:
        frame["growth_tag"] = frame.apply(lambda row: tr("high_growth") if (pd.notna(row.get("monthly_yoy")) and row.get("monthly_yoy") > market_data.HIGH_GROWTH_THRESHOLD) or (pd.notna(row.get("ytd_yoy")) and row.get("ytd_yoy") > market_data.HIGH_GROWTH_THRESHOLD) else "", axis=1)
    radar_table(frame, ["watch", "growth_tag", "company_code", "company_name", "capital_thousand", "business_description", "revenue_month", "monthly_yoy", "ytd_yoy", "first_seen_at", "source_url"], {"watch": tr("watch"), "growth_tag": tr("key_observation"), "company_code": tr("code"), "company_name": tr("company_name"), "capital_thousand": tr("capital_thousand"), "business_description": tr("main_business"), "revenue_month": tr("latest_revenue_month"), "monthly_yoy": tr("monthly_revenue_yoy"), "ytd_yoy": tr("ytd_revenue_yoy"), "first_seen_at": tr("first_seen_at"), "source_url": tr("source")})
    render_source_panel(status[status["dataset_code"].isin(["mops_public_company_basic", "mops_public_company_revenue"])] if not status.empty else status, [(tr("mops_public_company_basic"), "MOPS", mops.PUBLIC_COMPANY_URL), (tr("mops_public_company_revenue"), "MOPS", mops.PUBLIC_REVENUE_URL)])


def radar_ipo_tab(search: str, watch_only: bool, status: pd.DataFrame) -> None:
    cols = st.columns([1, 1, 1])
    with cols[0]:
        market = st.selectbox(tr("market"), ["all", "上市", "上櫃"], format_func=lambda value: tr("all") if value == "all" else value)
    with cols[1]:
        stage = st.selectbox(tr("stage"), ["all", "已申請", "審議會", "董事會通過", "備查 / 核准", "已掛牌"], format_func=lambda value: tr("all") if value == "all" else value)
    with cols[2]:
        underwriter = st.text_input(tr("lead_underwriter"))
    frame = market_data.ipo_applications(search, market, stage, underwriter, watch_only)
    radar_table(frame, ["watch", "market", "company_code", "company_name", "application_date", "chairman", "capital_thousand", "normalized_stage", "review_committee_date", "board_approval_date", "listing_date", "lead_underwriter", "note", "source_url"], {"watch": tr("watch"), "market": tr("market"), "company_code": tr("code"), "company_name": tr("company_name"), "application_date": tr("application_date"), "chairman": tr("chairman"), "capital_thousand": tr("application_capital_thousand"), "normalized_stage": tr("current_stage"), "review_committee_date": tr("review_committee_date"), "board_approval_date": tr("board_approval_date"), "listing_date": tr("listing_date"), "lead_underwriter": tr("lead_underwriter"), "note": tr("notes"), "source_url": tr("source")})
    render_source_panel(status[status["dataset_code"].isin(["twse_applylisting_local", "tpex_esb_applicant_companies"])] if not status.empty else status, [(tr("twse_applylisting_local"), "TWSE", twse.APPLY_LISTING_LOCAL_URL), (tr("tpex_esb_applicant_companies"), "TPEx", tpex.APPLY_LISTING_URL)])


def radar_emerging_tab(days: int | None, search: str, watch_only: bool, status: pd.DataFrame) -> None:
    frame = market_data.emerging_registrations(days, search, watch_only)
    radar_table(frame, ["watch", "company_code", "company_name", "registration_date", "chairman", "capital_thousand", "reference_price", "main_business", "lead_recommending_broker", "source_url"], {"watch": tr("watch"), "company_code": tr("code"), "company_name": tr("company_name"), "registration_date": tr("registration_date"), "chairman": tr("chairman"), "capital_thousand": tr("capital_thousand"), "reference_price": tr("registration_reference_price"), "main_business": tr("main_business"), "lead_recommending_broker": tr("lead_recommending_broker"), "source_url": tr("source")})
    st.caption(tr("emerging_price_note"))
    render_source_panel(status[status["dataset_code"].isin(["tpex_esb_recommended_dealer"])] if not status.empty else status, [(tr("tpex_esb_recommended_dealer"), "TPEx", tpex.EMERGING_RECOMMENDED_DEALER_URL)])


def radar_auction_tab(search: str, watch_only: bool, status: pd.DataFrame) -> None:
    show_all = st.checkbox(tr("show_all_securities"))
    frame = market_data.auction_events(search, show_all, watch_only)
    radar_table(frame, ["watch", "company_name", "security_code", "market", "auction_start_date", "auction_end_date", "opening_date", "auction_shares", "minimum_bid_price", "minimum_winning_price", "maximum_winning_price", "weighted_average_bid_price", "actual_underwriting_price", "lead_underwriter", "listing_or_delivery_date", "status", "source_url"], {"watch": tr("watch"), "company_name": tr("company"), "security_code": tr("code"), "market": tr("market"), "auction_start_date": tr("auction_start"), "auction_end_date": tr("auction_end"), "opening_date": tr("opening_date"), "auction_shares": tr("auction_shares"), "minimum_bid_price": tr("minimum_bid_price"), "minimum_winning_price": tr("minimum_winning_price"), "maximum_winning_price": tr("maximum_winning_price"), "weighted_average_bid_price": tr("weighted_average_bid_price"), "actual_underwriting_price": tr("actual_underwriting_price"), "lead_underwriter": tr("lead_underwriter"), "listing_or_delivery_date": tr("listing_or_delivery_date"), "status": tr("status"), "source_url": tr("source")}, "security_code")
    render_source_panel(status[status["dataset_code"].isin(["twse_auction"])] if not status.empty else status, [(tr("twse_auction"), "TWSE", twse.AUCTION_URL)])


def render_performance_summary(hist: pd.DataFrame, period: str, scope: str) -> None:
    insights = company_insights(hist, period, scope)
    if not insights:
        st.info(tr("no_supported_insights"))
        return
    html = "<div class='insight-list'>" + "".join(f"<div class='insight-item'>{item}</div>" for item in insights) + "</div>"
    st.markdown(html, unsafe_allow_html=True)


def company_insights(hist: pd.DataFrame, period: str, scope: str) -> list[str]:
    if hist.empty or scope != "quarterly":
        return []
    current = selected_period_row(hist, period)
    if current is None:
        return []
    previous = previous_available_row(hist, period)
    yoy = same_quarter_last_year_row(hist, period)
    insights: list[str] = []
    if previous is not None:
        qoq = db.calc_growth(current.get("revenue"), previous.get("revenue"))
        if not pd.isna(qoq):
            insights.append(tr("revenue_qoq_sentence", direction=tr("increased" if qoq >= 0 else "declined"), value=pct_fmt(abs(qoq))))
        gm_prev = previous.get("gross_margin")
        gm_cur = current.get("gross_margin")
        if pd.notna(gm_prev) and pd.notna(gm_cur):
            insights.append(tr("gross_margin_change_sentence", previous=pct_fmt(gm_prev), current=pct_fmt(gm_cur), direction=tr("improved" if gm_cur >= gm_prev else "decreased")))
        pretax_prev = previous.get("pretax_income")
        pretax_cur = current.get("pretax_income")
        if pd.notna(pretax_prev) and pd.notna(pretax_cur):
            if float(pretax_prev) < 0 <= float(pretax_cur):
                insights.append(f"{metric_label('pretax_income', lang())}{tr('negative_to_positive')}。")
            elif float(pretax_prev) >= 0 > float(pretax_cur):
                insights.append(f"{metric_label('pretax_income', lang())}{tr('positive_to_negative')}。")
        cash_change = db.calc_growth(current.get("cash_and_cash_equivalents"), previous.get("cash_and_cash_equivalents"))
        if not pd.isna(cash_change):
            insights.append(tr("cash_change_sentence", direction=tr("increased" if cash_change >= 0 else "declined"), value=pct_fmt(abs(cash_change))))
    if yoy is not None:
        yoy_growth = db.calc_growth(current.get("revenue"), yoy.get("revenue"))
        if not pd.isna(yoy_growth):
            insights.append(tr("revenue_yoy_sentence", direction=tr("increased" if yoy_growth >= 0 else "declined"), value=pct_fmt(abs(yoy_growth))))
    pretax = current.get("pretax_income")
    if pd.notna(pretax):
        insights.append(tr("pretax_positive_sentence") if float(pretax) >= 0 else tr("pretax_negative_sentence"))
    return insights


def render_line_chart(hist: pd.DataFrame, metrics: list[str], title: str, is_ratio: bool) -> None:
    cols = ["period", *metrics]
    chart_df = hist[cols].dropna(how="all", subset=metrics).copy()
    if len(chart_df) < 2:
        latest_value = "-"
        if not chart_df.empty:
            first_metric = metrics[0]
            latest_value = pct_fmt(chart_df.iloc[-1][first_metric]) if is_ratio else money(chart_df.iloc[-1][first_metric])
        st.markdown(f"### {title}")
        st.markdown(f"<div class='number-block'><div class='value'>{latest_value}</div><div class='label'>{tr('need_two_quarters')}</div></div>", unsafe_allow_html=True)
        return
    renamed = {metric: metric_label(metric, lang()) for metric in metrics}
    chart_df = chart_df.rename(columns=renamed)
    y_cols = list(renamed.values())
    fig = px.line(chart_df, x="period", y=y_cols, markers=True, color_discrete_sequence=[PALETTE["aqua"], PALETTE["green"], PALETTE["ink"]])
    fig.update_layout(title=title)
    fig.update_yaxes(title=tr("ratio") if is_ratio else tr("value"), tickformat=".0%" if is_ratio else None)
    st.plotly_chart(chart_style(fig), width="stretch", config={"displayModeBar": False})


def render_current_page() -> None:
    page = st.session_state.current_page
    if page == "overview":
        overview_page()
    elif page == "portfolio":
        portfolio_page()
    elif page == "upload":
        upload_page()
    elif page == "company_detail":
        company_detail_page()
    elif page == "market_radar":
        capital_market_radar_page()
    else:
        navigate_to("overview")


def main() -> None:
    css()
    init_state()
    if "user" not in st.session_state:
        login_screen()
        return
    sidebar()
    global_header()
    render_current_page()


if __name__ == "__main__":
    main()
