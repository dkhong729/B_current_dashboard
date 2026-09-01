from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Callable

import pandas as pd

import db
from market_sources import mops, tpex, twse


RECENT_DAYS_DEFAULT = 30
HIGH_GROWTH_THRESHOLD = 0.50


DATASETS: list[tuple[str, str, Callable[[], list[dict[str, Any]]], str]] = [
    ("TWSE", "twse_applylisting_local", twse.fetch_listing_applications, twse.APPLY_LISTING_LOCAL_URL),
    ("TWSE", "twse_auction", twse.fetch_auction_events, twse.AUCTION_URL),
    ("MOPS", "mops_public_company_basic", mops.fetch_public_companies, mops.PUBLIC_COMPANY_URL),
    ("MOPS", "mops_public_company_revenue", mops.fetch_public_revenue, mops.PUBLIC_REVENUE_URL),
    ("TPEx", "tpex_esb_applicant_companies", tpex.fetch_listing_applications, tpex.APPLY_LISTING_URL),
    ("TPEx", "tpex_esb_recommended_dealer", tpex.fetch_emerging_registrations, tpex.EMERGING_RECOMMENDED_DEALER_URL),
]


def maybe_refresh_market_data(max_age_hours: int = 6) -> dict[str, Any]:
    last = last_successful_refresh()
    if last is not None and datetime.now() - last < timedelta(hours=max_age_hours):
        return {"skipped": True, "reason": "fresh"}
    return refresh_market_data()


def refresh_market_data() -> dict[str, Any]:
    db.init_app_db()
    results: list[dict[str, Any]] = []
    for source_code, dataset_code, fetcher, source_url in DATASETS:
        started_at = db.now()
        try:
            records = fetcher()
            count = upsert_dataset(dataset_code, records)
            finish_source_run(source_code, dataset_code, started_at, "success", count, source_date(records))
            results.append({"dataset_code": dataset_code, "status": "success", "record_count": count})
        except Exception as exc:
            finish_source_run(source_code, dataset_code, started_at, "failed", 0, None, str(exc))
            results.append({"dataset_code": dataset_code, "status": "failed", "record_count": 0, "error": str(exc), "source_url": source_url})
    return {"skipped": False, "results": results}


def finish_source_run(source_code: str, dataset_code: str, started_at: str, status: str, record_count: int, source_date_value: str | None, error_message: str | None = None) -> None:
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO market_source_runs
            (source_code, dataset_code, started_at, finished_at, status, record_count, source_date, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (source_code, dataset_code, started_at, db.now(), status, record_count, source_date_value, error_message),
        )


def source_date(records: list[dict[str, Any]]) -> str | None:
    for record in records:
        if record.get("source_date"):
            return str(record["source_date"])
    return None


def upsert_dataset(dataset_code: str, records: list[dict[str, Any]]) -> int:
    if dataset_code == "mops_public_company_basic":
        return upsert_public_companies(records)
    if dataset_code == "mops_public_company_revenue":
        return upsert_public_revenue(records)
    if dataset_code in {"twse_applylisting_local", "tpex_esb_applicant_companies"}:
        return upsert_ipo_applications(records)
    if dataset_code == "tpex_esb_recommended_dealer":
        return upsert_emerging_registrations(records)
    if dataset_code == "twse_auction":
        return upsert_auction_events(records)
    return 0


def as_json(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False, default=str, sort_keys=True)


def market_change(event_type: str, dataset_code: str, record_key: str, record: dict[str, Any], old_value: Any = None, new_value: Any = None, conn: Any = None) -> None:
    params = (
        event_type,
        dataset_code,
        record_key,
        record.get("company_code") or record.get("security_code"),
        record.get("company_name"),
        None if old_value is None else str(old_value),
        None if new_value is None else str(new_value),
        db.now(),
        record.get("source_code") or "",
        record.get("source_url") or "",
    )
    sql = """
        INSERT OR IGNORE INTO market_changes
        (event_type, dataset_code, record_key, company_code, company_name, old_value, new_value, detected_at, source_code, source_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    if conn is not None:
        conn.execute(sql, params)
        return
    with db.connect() as own_conn:
        own_conn.execute(sql, params)


def upsert_public_companies(records: list[dict[str, Any]]) -> int:
    timestamp = db.now()
    with db.connect() as conn:
        for record in records:
            code = record["company_code"]
            existing = conn.execute("SELECT company_code FROM public_companies WHERE company_code = ?", (code,)).fetchone()
            if not existing:
                market_change("NEW_PUBLIC_COMPANY", record["dataset_code"], code, record, None, "new", conn)
                first_seen = timestamp
            else:
                first_seen = conn.execute("SELECT first_seen_at FROM public_companies WHERE company_code = ?", (code,)).fetchone()["first_seen_at"]
            conn.execute(
                """
                INSERT OR REPLACE INTO public_companies
                (company_code, company_name, company_short_name, industry, business_description, capital_thousand,
                 chairman, general_manager, source_date, source_code, dataset_code, source_url, first_seen_at, last_seen_at, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    record.get("company_name"),
                    record.get("company_short_name"),
                    record.get("industry"),
                    record.get("business_description"),
                    record.get("capital_thousand"),
                    record.get("chairman"),
                    record.get("general_manager"),
                    record.get("source_date"),
                    record.get("source_code"),
                    record.get("dataset_code"),
                    record.get("source_url"),
                    first_seen,
                    timestamp,
                    as_json(record),
                ),
            )
    return len(records)


def upsert_public_revenue(records: list[dict[str, Any]]) -> int:
    timestamp = db.now()
    with db.connect() as conn:
        for record in records:
            code = record["company_code"]
            existing = conn.execute("SELECT revenue_month, monthly_yoy, ytd_yoy, first_seen_at FROM public_company_revenue WHERE company_code = ?", (code,)).fetchone()
            if existing:
                first_seen = existing["first_seen_at"]
                old = f"{existing['revenue_month']}|{existing['monthly_yoy']}|{existing['ytd_yoy']}"
                new = f"{record.get('revenue_month')}|{record.get('monthly_yoy')}|{record.get('ytd_yoy')}"
                if old != new:
                    market_change("REVENUE_DATA_UPDATED", record["dataset_code"], code, record, old, new, conn)
            else:
                first_seen = timestamp
            conn.execute(
                """
                INSERT OR REPLACE INTO public_company_revenue
                (company_code, company_name, industry, revenue_month, monthly_revenue, previous_month_revenue,
                 previous_year_month_revenue, monthly_yoy, ytd_revenue, previous_year_ytd_revenue, ytd_yoy,
                 note, source_date, source_code, dataset_code, source_url, first_seen_at, last_seen_at, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    record.get("company_name"),
                    record.get("industry"),
                    record.get("revenue_month"),
                    record.get("monthly_revenue"),
                    record.get("previous_month_revenue"),
                    record.get("previous_year_month_revenue"),
                    record.get("monthly_yoy"),
                    record.get("ytd_revenue"),
                    record.get("previous_year_ytd_revenue"),
                    record.get("ytd_yoy"),
                    record.get("note"),
                    record.get("source_date"),
                    record.get("source_code"),
                    record.get("dataset_code"),
                    record.get("source_url"),
                    first_seen,
                    timestamp,
                    as_json(record),
                ),
            )
    return len(records)


def upsert_ipo_applications(records: list[dict[str, Any]]) -> int:
    timestamp = db.now()
    with db.connect() as conn:
        for record in records:
            key = (record["market"], record["company_code"], record.get("application_date") or "")
            existing = conn.execute(
                "SELECT id, normalized_stage, first_seen_at FROM ipo_applications WHERE market = ? AND company_code = ? AND IFNULL(application_date, '') = ?",
                key,
            ).fetchone()
            record_key = "|".join(key)
            if existing:
                first_seen = existing["first_seen_at"]
                if existing["normalized_stage"] != record.get("normalized_stage"):
                    market_change("IPO_STAGE_CHANGED", record["dataset_code"], record_key, record, existing["normalized_stage"], record.get("normalized_stage"), conn)
            else:
                first_seen = timestamp
                market_change("NEW_IPO_APPLICATION", record["dataset_code"], record_key, record, None, record.get("normalized_stage"), conn)
            conn.execute(
                """
                INSERT OR REPLACE INTO ipo_applications
                (id, market, company_code, company_name, application_date, chairman, capital_thousand, normalized_stage,
                 review_committee_date, board_approval_date, regulator_record_date, listing_date, lead_underwriter,
                 underwriting_price, note, source_code, dataset_code, source_url, first_seen_at, last_seen_at, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    existing["id"] if existing else None,
                    record.get("market"),
                    record.get("company_code"),
                    record.get("company_name"),
                    record.get("application_date"),
                    record.get("chairman"),
                    record.get("capital_thousand"),
                    record.get("normalized_stage"),
                    record.get("review_committee_date"),
                    record.get("board_approval_date"),
                    record.get("regulator_record_date"),
                    record.get("listing_date"),
                    record.get("lead_underwriter"),
                    record.get("underwriting_price"),
                    record.get("note"),
                    record.get("source_code"),
                    record.get("dataset_code"),
                    record.get("source_url"),
                    first_seen,
                    timestamp,
                    as_json(record),
                ),
            )
    return len(records)


def upsert_emerging_registrations(records: list[dict[str, Any]]) -> int:
    timestamp = db.now()
    with db.connect() as conn:
        for record in records:
            key = (record["company_code"], record.get("registration_date") or "")
            existing = conn.execute("SELECT id, first_seen_at FROM emerging_registrations WHERE company_code = ? AND IFNULL(registration_date, '') = ?", key).fetchone()
            record_key = "|".join(key)
            first_seen = existing["first_seen_at"] if existing else timestamp
            if not existing:
                market_change("NEW_EMERGING_REGISTRATION", record["dataset_code"], record_key, record, None, "new", conn)
            conn.execute(
                """
                INSERT OR REPLACE INTO emerging_registrations
                (id, company_code, company_name, registration_date, chairman, capital_thousand, reference_price,
                 main_business, lead_recommending_broker, co_recommending_brokers, source_code, dataset_code,
                 source_url, first_seen_at, last_seen_at, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    existing["id"] if existing else None,
                    record.get("company_code"),
                    record.get("company_name"),
                    record.get("registration_date"),
                    record.get("chairman"),
                    record.get("capital_thousand"),
                    record.get("reference_price"),
                    record.get("main_business"),
                    record.get("lead_recommending_broker"),
                    record.get("co_recommending_brokers"),
                    record.get("source_code"),
                    record.get("dataset_code"),
                    record.get("source_url"),
                    first_seen,
                    timestamp,
                    as_json(record),
                ),
            )
    return len(records)


def upsert_auction_events(records: list[dict[str, Any]]) -> int:
    timestamp = db.now()
    with db.connect() as conn:
        for record in records:
            key = (record["security_code"], record.get("auction_start_date") or "")
            existing = conn.execute("SELECT id, status, first_seen_at, actual_underwriting_price, listing_or_delivery_date FROM auction_events WHERE security_code = ? AND IFNULL(auction_start_date, '') = ?", key).fetchone()
            record_key = "|".join(key)
            if existing:
                first_seen = existing["first_seen_at"]
                if existing["status"] != record.get("status"):
                    market_change("AUCTION_RESULT_UPDATED", record["dataset_code"], record_key, record, existing["status"], record.get("status"), conn)
                if existing["listing_or_delivery_date"] != record.get("listing_or_delivery_date"):
                    market_change("LISTING_DATE_UPDATED", record["dataset_code"], record_key, record, existing["listing_or_delivery_date"], record.get("listing_or_delivery_date"), conn)
            else:
                first_seen = timestamp
                market_change("NEW_AUCTION", record["dataset_code"], record_key, record, None, record.get("status"), conn)
                if record.get("status") == "投標中":
                    market_change("AUCTION_STARTED", record["dataset_code"], record_key, record, None, "投標中", conn)
            conn.execute(
                """
                INSERT OR REPLACE INTO auction_events
                (id, security_code, company_name, market, security_type, auction_method, auction_start_date,
                 auction_end_date, opening_date, auction_shares, minimum_bid_price, minimum_winning_price,
                 maximum_winning_price, weighted_average_bid_price, actual_underwriting_price, lead_underwriter,
                 listing_or_delivery_date, status, cancelled, source_code, dataset_code, source_url,
                 first_seen_at, last_seen_at, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    existing["id"] if existing else None,
                    record.get("security_code"),
                    record.get("company_name"),
                    record.get("market"),
                    record.get("security_type"),
                    record.get("auction_method"),
                    record.get("auction_start_date"),
                    record.get("auction_end_date"),
                    record.get("opening_date"),
                    record.get("auction_shares"),
                    record.get("minimum_bid_price"),
                    record.get("minimum_winning_price"),
                    record.get("maximum_winning_price"),
                    record.get("weighted_average_bid_price"),
                    record.get("actual_underwriting_price"),
                    record.get("lead_underwriter"),
                    record.get("listing_or_delivery_date"),
                    record.get("status"),
                    record.get("cancelled"),
                    record.get("source_code"),
                    record.get("dataset_code"),
                    record.get("source_url"),
                    first_seen,
                    timestamp,
                    as_json(record),
                ),
            )
    return len(records)


def last_successful_refresh() -> datetime | None:
    row = db.query_df("SELECT MAX(finished_at) AS finished_at FROM market_source_runs WHERE status = 'success'")
    value = None if row.empty else row["finished_at"].iloc[0]
    if value is None or pd.isna(value):
        return None
    return datetime.fromisoformat(str(value))


def market_source_status() -> pd.DataFrame:
    return db.query_df(
        """
        SELECT r.*
        FROM market_source_runs r
        JOIN (
            SELECT dataset_code, MAX(id) AS max_id
            FROM market_source_runs
            GROUP BY dataset_code
        ) latest ON latest.max_id = r.id
        ORDER BY r.source_code, r.dataset_code
        """
    )


def radar_summary(days: int = RECENT_DAYS_DEFAULT) -> dict[str, int]:
    since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    return {
        "recent_public": int(db.query_df("SELECT COUNT(*) AS c FROM public_companies WHERE first_seen_at >= ?", (since,))["c"].iloc[0]),
        "active_ipo": int(db.query_df("SELECT COUNT(*) AS c FROM ipo_applications WHERE IFNULL(normalized_stage, '') != '已掛牌'")["c"].iloc[0]),
        "recent_emerging": int(db.query_df("SELECT COUNT(*) AS c FROM emerging_registrations WHERE first_seen_at >= ?", (since,))["c"].iloc[0]),
        "upcoming_auction": int(db.query_df("SELECT COUNT(*) AS c FROM auction_events WHERE status IN ('即將開始', '投標中', '等待開標')")["c"].iloc[0]),
    }


def market_changes(days: int = RECENT_DAYS_DEFAULT) -> pd.DataFrame:
    since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    return db.query_df("SELECT * FROM market_changes WHERE detected_at >= ? ORDER BY detected_at DESC LIMIT 80", (since,))


def with_watchlist(frame: pd.DataFrame, code_col: str = "company_code") -> pd.DataFrame:
    if frame.empty:
        return frame
    watch = db.query_df("SELECT * FROM market_watchlist")
    out = frame.copy()
    if watch.empty:
        out["watched"] = 0
        out["watch_note"] = ""
        return out
    out = out.merge(watch.rename(columns={"note": "watch_note"}), left_on=code_col, right_on="company_code", how="left", suffixes=("", "_watch"))
    out["watched"] = out["watched"].fillna(0).astype(int)
    out["watch_note"] = out["watch_note"].fillna("")
    return out


def set_watchlist(company_code: str, watched: bool, note: str = "") -> None:
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO market_watchlist (company_code, watched, note, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(company_code) DO UPDATE SET watched = excluded.watched, note = excluded.note, updated_at = excluded.updated_at
            """,
            (company_code, 1 if watched else 0, note, db.now()),
        )


def public_companies(days: int | None = RECENT_DAYS_DEFAULT, search: str = "", watch_only: bool = False, high_growth_only: bool = False) -> pd.DataFrame:
    frame = db.query_df(
        """
        SELECT p.*, r.revenue_month, r.monthly_yoy, r.ytd_yoy, r.source_url AS revenue_source_url
        FROM public_companies p
        LEFT JOIN public_company_revenue r ON r.company_code = p.company_code
        ORDER BY p.first_seen_at DESC, p.company_code
        """
    )
    frame = with_watchlist(frame)
    return apply_common_filters(frame, search, days, watch_only, high_growth_only)


def ipo_applications(search: str = "", market: str = "all", stage: str = "all", underwriter: str = "", watch_only: bool = False) -> pd.DataFrame:
    frame = db.query_df("SELECT * FROM ipo_applications ORDER BY application_date DESC, market, company_code")
    frame = with_watchlist(frame)
    frame = apply_common_filters(frame, search, None, watch_only, False)
    if market != "all" and not frame.empty:
        frame = frame[frame["market"] == market]
    if stage != "all" and not frame.empty:
        frame = frame[frame["normalized_stage"] == stage]
    if underwriter and not frame.empty:
        frame = frame[frame["lead_underwriter"].fillna("").str.contains(underwriter, case=False, na=False)]
    return frame


def emerging_registrations(days: int | None = RECENT_DAYS_DEFAULT, search: str = "", watch_only: bool = False) -> pd.DataFrame:
    frame = db.query_df("SELECT * FROM emerging_registrations ORDER BY registration_date DESC, company_code")
    frame = with_watchlist(frame)
    return apply_common_filters(frame, search, days, watch_only, False)


def auction_events(search: str = "", show_all: bool = False, watch_only: bool = False) -> pd.DataFrame:
    frame = db.query_df("SELECT * FROM auction_events ORDER BY auction_start_date DESC, security_code")
    frame = with_watchlist(frame, "security_code")
    frame = apply_common_filters(frame, search, None, watch_only, False, code_col="security_code")
    if not show_all and not frame.empty:
        frame = frame[frame["security_type"].fillna("").str.contains("初上|初次|普通股|現金增資", regex=True, na=False)]
    return frame


def upcoming_auctions(limit: int = 5) -> pd.DataFrame:
    frame = auction_events(show_all=False)
    if frame.empty:
        return frame
    return frame[frame["status"].isin(["即將開始", "投標中", "等待開標"])].sort_values("auction_start_date").head(limit)


def apply_common_filters(frame: pd.DataFrame, search: str, days: int | None, watch_only: bool, high_growth_only: bool, code_col: str = "company_code") -> pd.DataFrame:
    if frame.empty:
        return frame
    out = frame
    if search:
        target = search.strip()
        mask = out[code_col].fillna("").str.contains(target, case=False, na=False) | out["company_name"].fillna("").str.contains(target, case=False, na=False)
        out = out[mask]
    if days is not None:
        since = datetime.now() - timedelta(days=days)
        seen = pd.to_datetime(out["first_seen_at"], errors="coerce")
        out = out[seen >= since]
    if watch_only:
        out = out[out["watched"] == 1]
    if high_growth_only and "monthly_yoy" in out.columns:
        out = out[(out["monthly_yoy"] > HIGH_GROWTH_THRESHOLD) | (out["ytd_yoy"] > HIGH_GROWTH_THRESHOLD)]
    return out


def pipeline_counts() -> dict[str, int]:
    counts = {
        "公開發行": int(db.query_df("SELECT COUNT(*) AS c FROM public_companies")["c"].iloc[0]),
        "興櫃": int(db.query_df("SELECT COUNT(DISTINCT company_code) AS c FROM emerging_registrations")["c"].iloc[0]),
        "申請上市 / 上櫃": int(db.query_df("SELECT COUNT(*) AS c FROM ipo_applications WHERE normalized_stage = '已申請'")["c"].iloc[0]),
        "審議會": int(db.query_df("SELECT COUNT(*) AS c FROM ipo_applications WHERE normalized_stage = '審議會'")["c"].iloc[0]),
        "董事會": int(db.query_df("SELECT COUNT(*) AS c FROM ipo_applications WHERE normalized_stage IN ('董事會通過', '備查 / 核准')")["c"].iloc[0]),
        "承銷 / 競拍": int(db.query_df("SELECT COUNT(*) AS c FROM auction_events WHERE status IN ('即將開始', '投標中', '等待開標', '已開標')")["c"].iloc[0]),
        "掛牌": int(db.query_df("SELECT COUNT(*) AS c FROM ipo_applications WHERE normalized_stage = '已掛牌'")["c"].iloc[0]),
    }
    return counts


def company_lookup(search: str) -> dict[str, pd.DataFrame]:
    return {
        "public_companies": public_companies(days=None, search=search),
        "ipo_applications": ipo_applications(search=search),
        "emerging_registrations": emerging_registrations(days=None, search=search),
        "auction_events": auction_events(search=search, show_all=True),
    }
