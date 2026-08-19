from __future__ import annotations

import math
from datetime import datetime
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import db
from csv_ingest import ParsedCSV, parse_upload_bytes, preview_frame
from i18n import metric_label, t


st.set_page_config(page_title="B Current Portfolio Intelligence", page_icon="B", layout="wide", initial_sidebar_state="expanded")

PALETTE = {
    "paper": "#FFFCF6",
    "white": "#FFFFFF",
    "aqua": "#47CBD1",
    "aqua_soft": "#E9FAFA",
    "aqua_pale": "#F5FEFD",
    "ink": "#173D42",
    "muted": "#6F8588",
    "line": "#DCEBE9",
    "green": "#2B8C73",
    "red": "#B8525F",
}


def css() -> None:
    st.markdown(
        f"""
        <style>
        .stApp {{ background:{PALETTE['paper']}; color:{PALETTE['ink']}; }}
        .block-container {{ max-width:1400px; padding-top:1.15rem; padding-bottom:3rem; }}
        section[data-testid="stSidebar"] {{ background:{PALETTE['white']}; border-right:1px solid {PALETTE['line']}; }}
        h1 {{ color:{PALETTE['ink']}; font-size:2.65rem; line-height:1.05; font-weight:740; letter-spacing:0; margin-bottom:.3rem; }}
        h2 {{ color:{PALETTE['ink']}; font-size:1.35rem; line-height:1.25; font-weight:710; letter-spacing:0; margin:2.2rem 0 .75rem; }}
        h3 {{ color:{PALETTE['ink']}; font-size:1.05rem; line-height:1.3; font-weight:690; letter-spacing:0; }}
        p, div, label, span {{ font-size:15px; letter-spacing:0; }}
        .brand {{ color:{PALETTE['ink']}; font-size:1.45rem; font-weight:820; letter-spacing:.03em; }}
        .brand-small {{ color:{PALETTE['muted']}; font-size:.86rem; margin-top:.2rem; }}
        .login-wrap {{ min-height:calc(100vh - 3rem); display:grid; align-items:center; }}
        .login-inner {{ width:min(980px,94vw); margin:auto; display:grid; grid-template-columns:1.15fr .85fr; gap:4rem; align-items:center; }}
        .login-line {{ font-size:3.15rem; line-height:1.04; color:{PALETTE['ink']}; font-weight:730; letter-spacing:0; margin:4.4rem 0 1rem; }}
        .login-support {{ color:{PALETTE['muted']}; font-size:1.05rem; max-width:32rem; }}
        .login-form {{ border-top:1px solid {PALETTE['line']}; padding-top:1.6rem; }}
        .subtle {{ color:{PALETTE['muted']}; }}
        .eyebrow {{ color:{PALETTE['aqua']}; font-weight:760; font-size:.8rem; text-transform:uppercase; letter-spacing:.06em; }}
        .rule {{ border-top:1px solid {PALETTE['line']}; margin:1.25rem 0 1.6rem; }}
        .numbers {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:1.4rem; align-items:end; margin:1.3rem 0 1.7rem; }}
        .number-block {{ border-top:1px solid {PALETTE['line']}; padding-top:.95rem; min-height:5.9rem; }}
        .number-block .value {{ color:{PALETTE['ink']}; font-size:2.2rem; line-height:1; font-weight:760; }}
        .number-block .label {{ color:{PALETTE['muted']}; margin-top:.4rem; }}
        .empty-state {{ background:{PALETTE['aqua_pale']}; border-top:1px solid {PALETTE['line']}; border-bottom:1px solid {PALETTE['line']}; padding:2.5rem 0; margin-top:1.2rem; }}
        .empty-state h2 {{ margin-top:0; font-size:1.75rem; }}
        .workflow {{ display:flex; flex-wrap:wrap; gap:.55rem; margin:1rem 0 1.6rem; }}
        .pill {{ border:1px solid {PALETTE['line']}; background:{PALETTE['white']}; border-radius:999px; padding:.42rem .75rem; color:{PALETTE['ink']}; }}
        .soft-band {{ background:{PALETTE['aqua_pale']}; border-top:1px solid {PALETTE['line']}; border-bottom:1px solid {PALETTE['line']}; padding:1rem 0; margin:1.1rem 0 1.4rem; }}
        .stButton button {{ border-radius:999px; border:1px solid {PALETTE['line']}; color:{PALETTE['ink']}; background:{PALETTE['white']}; min-height:2.4rem; padding:.25rem 1rem; }}
        .stButton button:hover {{ border-color:{PALETTE['aqua']}; color:{PALETTE['ink']}; background:{PALETTE['aqua_soft']}; }}
        .primary-action button {{ background:{PALETTE['aqua']} !important; border-color:{PALETTE['aqua']} !important; color:white !important; }}
        div[data-testid="stDataFrame"] {{ border:1px solid {PALETTE['line']}; border-radius:4px; overflow:hidden; }}
        section[data-testid="stSidebar"] div[role="radiogroup"] label {{ border-radius:999px; padding:.4rem .6rem; margin:.08rem 0; }}
        section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{ background:{PALETTE['aqua_soft']}; border-left:3px solid {PALETTE['aqua']}; color:{PALETTE['ink']}; font-weight:720; }}
        @media (max-width:900px) {{ .login-inner {{ grid-template-columns:1fr; gap:2rem; }} .numbers {{ grid-template-columns:1fr 1fr; }} h1 {{ font-size:2rem; }} .login-line {{ font-size:2.25rem; }} }}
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


def navigate_to(page: str, company_id: int | None = None) -> None:
    st.session_state.current_page = page
    if company_id is not None:
        st.session_state.selected_company_id = int(company_id)
        st.session_state.upload_company_id = int(company_id)
    st.rerun()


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
            </div>
            <div class="login-form">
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
        current = st.session_state.current_page if st.session_state.current_page in visible else "portfolio"
        selected = st.radio(tr("portfolio"), visible, index=visible.index(current), format_func=lambda key: labels[key], label_visibility="collapsed")
        if selected != st.session_state.current_page:
            st.session_state.current_page = selected
            st.rerun()
        st.write("")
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
    }
    periods = list(reversed(db.PERIODS))
    left, right = st.columns([5, 1.35])
    with left:
        st.markdown(f"<div class='eyebrow'>{st.session_state.selected_quarter}</div><h1>{titles.get(st.session_state.current_page, tr('portfolio_overview'))}</h1>", unsafe_allow_html=True)
    with right:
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
        st.dataframe(status.drop(columns=["company_id"]), hide_index=True, width="stretch")
        cols = st.columns(min(len(status), 6))
        for idx, (_, row) in enumerate(status.iterrows()):
            with cols[idx % len(cols)]:
                if st.button(row[tr("company")], key=f"overview-open-{row['company_id']}", width="stretch"):
                    navigate_to("company_detail", int(row["company_id"]))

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
    st.success(tr("company_created"))
    return company_id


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
    display = pd.DataFrame(
        {
            tr("company"): rows["name"],
            tr("industry"): rows["industry"],
            tr("impact_theme"): rows["impact_theme"],
            tr("latest_period"): rows.get(tr("latest_period"), "-"),
            tr("last_csv_upload"): rows.get(tr("last_csv_upload"), "-"),
            tr("status"): rows.get(tr("status"), tr("no_data")),
        }
    )
    st.dataframe(display, hide_index=True, width="stretch")
    st.markdown("<div class='rule'></div>", unsafe_allow_html=True)
    cols = st.columns(min(len(rows), 6))
    for idx, (_, row) in enumerate(rows.iterrows()):
        with cols[idx % len(cols)]:
            if st.button(str(row["name"]), key=f"portfolio-open-{row['id']}", width="stretch"):
                navigate_to("company_detail", int(row["id"]))


def upload_page() -> None:
    st.markdown(f"<p class='subtle'>{tr('upload_intro')}</p>", unsafe_allow_html=True)
    workflow = "".join(f"<span class='pill'>{tr(f'upload_workflow_{idx}')}</span>" for idx in range(1, 6))
    st.markdown(f"<div class='workflow'>{workflow}</div>", unsafe_allow_html=True)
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
    uploaded = st.file_uploader(tr("upload_standardized_csv"), type=["csv"])
    parsed: ParsedCSV | None = None
    if uploaded:
        parsed = parse_upload_bytes(uploaded.getvalue(), uploaded.name)
        st.session_state.parsed_csv = parsed
    elif isinstance(st.session_state.get("parsed_csv"), ParsedCSV):
        parsed = st.session_state.parsed_csv
    if parsed is None:
        return

    st.markdown(f"## {tr('validate_csv')}")
    number_row(
        [
            (f"{parsed.periods[0]} - {parsed.periods[-1]}" if parsed.periods else "-", tr("recognized_periods")),
            (str(parsed.valid_value_count), tr("valid_values")),
            (str(parsed.missing_value_count), tr("missing_values")),
            (parsed.file_hash[:10], tr("file_hash")),
        ]
    )
    for warning in parsed.warnings:
        st.warning(tr("csv_warning", message=warning) if lang() == "zh" else tr("csv_warning"))
    st.success(tr("schema_valid")) if parsed.is_valid else st.error(tr("schema_invalid"))

    st.markdown(f"## {tr('preview')}")
    tab_q, tab_c = st.tabs([tr("quarterly"), tr("cumulative")])
    with tab_q:
        st.dataframe(humanize_preview(preview_frame(parsed, "quarterly")), hide_index=True, width="stretch")
    with tab_c:
        st.dataframe(humanize_preview(preview_frame(parsed, "cumulative")), hide_index=True, width="stretch")

    st.markdown("<div class='primary-action'>", unsafe_allow_html=True)
    if st.button(tr("import_data"), disabled=not parsed.is_valid, width="stretch"):
        result = db.import_financial_csv(int(selected_company_id), parsed)
        latest_period = db.get_latest_reporting_period(int(selected_company_id))
        if latest_period:
            st.session_state.selected_quarter = latest_period
        st.session_state.selected_company_id = int(selected_company_id)
        st.session_state.last_import_result = result
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    result = st.session_state.pop("last_import_result", None)
    if result:
        st.success(tr("import_success", inserted=result["inserted"], updated=result["updated"], skipped=result["skipped"]))
        if st.button(tr("view_imported_company"), width="stretch"):
            navigate_to("company_detail", int(selected_company_id))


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
    latest_period = db.get_latest_reporting_period(int(company_id))
    latest_upload = db.get_latest_upload(int(company_id))
    st.markdown(f"<div class='eyebrow'>{tr('company')}</div><h1>{company_name(company)}</h1>", unsafe_allow_html=True)
    st.markdown(
        f"<p class='subtle'>{company.get('industry') or '-'} | {company.get('impact_theme') or '-'} | {tr('latest_reporting_period')}: {latest_period or '-'} | {tr('last_updated')}: {date_fmt(latest_upload['uploaded_at'] if latest_upload else None)}</p>",
        unsafe_allow_html=True,
    )
    scope = st.radio(tr("quarter"), ["quarterly", "cumulative"], horizontal=True, format_func=lambda key: tr(key), label_visibility="collapsed")
    hist = db.get_company_metrics_wide(int(company_id), scope)
    if hist.empty:
        empty_state(tr("no_financial_data_title"), tr("no_financial_data_body"), tr("upload_first_for_company"), "upload")
        st.session_state.upload_company_id = int(company_id)
        return
    available = hist.dropna(how="all", subset=db.METRIC_CODES)
    latest = available.tail(1).iloc[0]
    number_row(
        [
            (money(latest.get("revenue")), tr("revenue")),
            (pct_fmt(latest.get("gross_margin")), tr("gross_margin")),
            (money(latest.get("pretax_income")), tr("pretax_income")),
            (money(latest.get("cash_and_cash_equivalents")), tr("cash_and_cash_equivalents")),
        ]
    )
    c1, c2 = st.columns(2)
    with c1:
        render_line_chart(hist, ["revenue", "gross_profit"], tr("revenue_and_gross_profit"), is_ratio=False)
    with c2:
        render_line_chart(hist, ["gross_margin", "pretax_margin"], tr("margin_trend"), is_ratio=True)
    c3, c4 = st.columns(2)
    with c3:
        render_line_chart(hist, ["pretax_income"], tr("pretax_income_trend"), is_ratio=False)
    with c4:
        render_line_chart(hist, ["cash_and_cash_equivalents"], tr("cash_trend"), is_ratio=False)

    st.markdown(f"## {tr('sources_data')}")
    uploads = db.get_upload_history(int(company_id))
    if uploads.empty:
        st.info(tr("empty_table_hint"))
    else:
        display = uploads[["filename", "uploaded_at", "row_count", "period_start", "period_end", "status"]].copy()
        display["uploaded_at"] = display["uploaded_at"].apply(date_fmt)
        display["status"] = display["status"].apply(lambda value: tr(str(value)) if str(value) in {"imported"} else str(value))
        display = display.rename(columns={"filename": tr("filename"), "uploaded_at": tr("uploaded_at"), "row_count": tr("row_count"), "period_start": tr("recognized_periods"), "period_end": tr("latest_period"), "status": tr("status")})
        st.dataframe(display, hide_index=True, width="stretch")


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
