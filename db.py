from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

APP_DATA_DIR = Path("data")
DB_PATH = APP_DATA_DIR / "bcurrent.db"
UPLOAD_DIR = APP_DATA_DIR / "uploads"
PERIODS = ["2024Q1", "2024Q2", "2024Q3", "2024Q4", "2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2"]
METRIC_CODES = [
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


@contextmanager
def connect(db_path: Path | str | None = None):
    db_path = db_path or DB_PATH
    APP_DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def init_db(db_path: Path | str | None = None) -> None:
    db_path = db_path or DB_PATH
    APP_DATA_DIR.mkdir(exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display_name_en TEXT NOT NULL,
                display_name_zh TEXT NOT NULL,
                industry TEXT NOT NULL,
                impact_theme TEXT NOT NULL,
                investment_year INTEGER NOT NULL,
                status TEXT NOT NULL,
                notes TEXT,
                archived INTEGER NOT NULL DEFAULT 0,
                deleted_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS uploads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id INTEGER NOT NULL REFERENCES companies(id),
                filename TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                uploaded_at TEXT NOT NULL,
                status TEXT NOT NULL,
                row_count INTEGER NOT NULL DEFAULT 0,
                period_start TEXT,
                period_end TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_uploads_company_uploaded ON uploads(company_id, uploaded_at);
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id INTEGER NOT NULL REFERENCES companies(id),
                filename TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                reporting_period TEXT NOT NULL,
                document_type TEXT,
                file_path TEXT NOT NULL,
                uploaded_by INTEGER REFERENCES users(id),
                uploaded_at TEXT NOT NULL,
                processed_at TEXT,
                processing_status TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                deleted_at TEXT,
                UNIQUE(company_id, reporting_period, file_hash)
            );
            CREATE TABLE IF NOT EXISTS extraction_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL REFERENCES documents(id),
                method TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                summary TEXT
            );
            CREATE TABLE IF NOT EXISTS financial_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id INTEGER NOT NULL REFERENCES companies(id),
                reporting_period TEXT NOT NULL,
                period TEXT,
                scope TEXT,
                metric_code TEXT NOT NULL,
                raw_value TEXT,
                normalized_value REAL,
                value REAL,
                currency TEXT DEFAULT 'TWD',
                unit_multiplier REAL DEFAULT 1,
                source_document_id INTEGER REFERENCES documents(id),
                source_upload_id INTEGER REFERENCES uploads(id),
                source_label TEXT,
                source_sheet TEXT,
                source_page INTEGER,
                source_locator TEXT,
                extraction_method TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 1,
                review_status TEXT NOT NULL DEFAULT 'Approved',
                approved_value REAL,
                deleted_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_metrics_company_period ON financial_metrics(company_id, reporting_period);
            CREATE INDEX IF NOT EXISTS idx_metrics_csv_lookup ON financial_metrics(company_id, period, scope, metric_code);
            CREATE UNIQUE INDEX IF NOT EXISTS uq_financial_metrics_csv
                ON financial_metrics(company_id, period, scope, metric_code)
                WHERE period IS NOT NULL AND scope IS NOT NULL AND deleted_at IS NULL;
            CREATE TABLE IF NOT EXISTS review_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_id INTEGER NOT NULL REFERENCES financial_metrics(id),
                status TEXT NOT NULL,
                reviewer_id INTEGER REFERENCES users(id),
                original_value TEXT,
                final_value TEXT,
                review_comment TEXT,
                reviewed_at TEXT,
                warning TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id INTEGER NOT NULL REFERENCES companies(id),
                category TEXT NOT NULL,
                severity TEXT NOT NULL,
                triggered_metric TEXT NOT NULL,
                current_value TEXT,
                previous_value TEXT,
                reason TEXT NOT NULL,
                source_document_id INTEGER REFERENCES documents(id),
                alert_date TEXT NOT NULL,
                resolved_at TEXT
            );
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id),
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id INTEGER,
                before_value TEXT,
                after_value TEXT,
                timestamp TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS market_source_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_code TEXT NOT NULL,
                dataset_code TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                status TEXT NOT NULL,
                record_count INTEGER NOT NULL DEFAULT 0,
                source_date TEXT,
                error_message TEXT
            );
            CREATE TABLE IF NOT EXISTS public_companies (
                company_code TEXT PRIMARY KEY,
                company_name TEXT,
                company_short_name TEXT,
                industry TEXT,
                business_description TEXT,
                capital_thousand REAL,
                chairman TEXT,
                general_manager TEXT,
                source_date TEXT,
                source_code TEXT NOT NULL,
                dataset_code TEXT NOT NULL,
                source_url TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                raw_json TEXT
            );
            CREATE TABLE IF NOT EXISTS public_company_revenue (
                company_code TEXT PRIMARY KEY,
                company_name TEXT,
                industry TEXT,
                revenue_month TEXT,
                monthly_revenue REAL,
                previous_month_revenue REAL,
                previous_year_month_revenue REAL,
                monthly_yoy REAL,
                ytd_revenue REAL,
                previous_year_ytd_revenue REAL,
                ytd_yoy REAL,
                note TEXT,
                source_date TEXT,
                source_code TEXT NOT NULL,
                dataset_code TEXT NOT NULL,
                source_url TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                raw_json TEXT
            );
            CREATE TABLE IF NOT EXISTS ipo_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                market TEXT NOT NULL,
                company_code TEXT NOT NULL,
                company_name TEXT,
                application_date TEXT,
                chairman TEXT,
                capital_thousand REAL,
                normalized_stage TEXT,
                review_committee_date TEXT,
                board_approval_date TEXT,
                regulator_record_date TEXT,
                listing_date TEXT,
                lead_underwriter TEXT,
                underwriting_price REAL,
                note TEXT,
                source_code TEXT NOT NULL,
                dataset_code TEXT NOT NULL,
                source_url TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                raw_json TEXT,
                UNIQUE(market, company_code, application_date)
            );
            CREATE TABLE IF NOT EXISTS emerging_registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_code TEXT NOT NULL,
                company_name TEXT,
                registration_date TEXT,
                chairman TEXT,
                capital_thousand REAL,
                reference_price REAL,
                main_business TEXT,
                lead_recommending_broker TEXT,
                co_recommending_brokers TEXT,
                source_code TEXT NOT NULL,
                dataset_code TEXT NOT NULL,
                source_url TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                raw_json TEXT,
                UNIQUE(company_code, registration_date)
            );
            CREATE TABLE IF NOT EXISTS auction_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                security_code TEXT NOT NULL,
                company_name TEXT,
                market TEXT,
                security_type TEXT,
                auction_method TEXT,
                auction_start_date TEXT,
                auction_end_date TEXT,
                opening_date TEXT,
                auction_shares REAL,
                minimum_bid_price REAL,
                minimum_winning_price REAL,
                maximum_winning_price REAL,
                weighted_average_bid_price REAL,
                actual_underwriting_price REAL,
                lead_underwriter TEXT,
                listing_or_delivery_date TEXT,
                status TEXT,
                cancelled TEXT,
                source_code TEXT NOT NULL,
                dataset_code TEXT NOT NULL,
                source_url TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                raw_json TEXT,
                UNIQUE(security_code, auction_start_date)
            );
            CREATE TABLE IF NOT EXISTS market_changes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                dataset_code TEXT NOT NULL,
                record_key TEXT NOT NULL,
                company_code TEXT,
                company_name TEXT,
                old_value TEXT,
                new_value TEXT,
                detected_at TEXT NOT NULL,
                source_code TEXT NOT NULL,
                source_url TEXT NOT NULL,
                UNIQUE(event_type, dataset_code, record_key, new_value)
            );
            CREATE TABLE IF NOT EXISTS market_watchlist (
                company_code TEXT PRIMARY KEY,
                watched INTEGER NOT NULL DEFAULT 0,
                note TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )
        ensure_column(conn, "financial_metrics", "period", "TEXT")
        ensure_column(conn, "financial_metrics", "scope", "TEXT")
        ensure_column(conn, "financial_metrics", "value", "REAL")
        ensure_column(conn, "financial_metrics", "source_upload_id", "INTEGER REFERENCES uploads(id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_metrics_csv_lookup ON financial_metrics(company_id, period, scope, metric_code)")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_financial_metrics_csv
            ON financial_metrics(company_id, period, scope, metric_code)
            WHERE period IS NOT NULL AND scope IS NOT NULL AND deleted_at IS NULL
            """
        )


def ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def table_count(conn: sqlite3.Connection, table: str) -> int:
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def init_app_db(db_path: Path | str | None = None) -> None:
    init_db(db_path or DB_PATH)


def clear_runtime_data(db_path: Path | str | None = None) -> None:
    db_path = db_path or DB_PATH
    init_db(db_path)
    with connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        for table in ["audit_logs", "alerts", "review_items", "financial_metrics", "extraction_runs", "documents", "uploads", "companies", "users"]:
            conn.execute(f"DELETE FROM {table}")
            conn.execute(f"DELETE FROM sqlite_sequence WHERE name = ?", (table,))
        conn.execute("PRAGMA foreign_keys = ON")


def pct(current: float, previous: float | None) -> float | None:
    if previous in (None, 0):
        return None
    return (current - previous) / abs(previous)


def query_df(sql: str, params: Iterable[Any] = (), db_path: Path | str | None = None) -> pd.DataFrame:
    db_path = db_path or DB_PATH
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def get_user(username: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    db_path = db_path or DB_PATH
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ? AND active = 1", (username,)).fetchone()
        return dict(row) if row else None


def get_companies(include_archived: bool = False) -> pd.DataFrame:
    clause = "" if include_archived else "WHERE archived = 0 AND deleted_at IS NULL"
    return query_df(f"SELECT * FROM companies {clause} ORDER BY id")


def get_company(company_id: int) -> dict[str, Any]:
    df = query_df("SELECT * FROM companies WHERE id = ?", (company_id,))
    return df.iloc[0].to_dict()


def get_documents(company_id: int | None = None) -> pd.DataFrame:
    if company_id:
        return query_df("SELECT * FROM documents WHERE company_id = ? AND deleted_at IS NULL ORDER BY uploaded_at DESC", (company_id,))
    return query_df("SELECT * FROM documents WHERE deleted_at IS NULL ORDER BY uploaded_at DESC")


def get_official_metrics(period: str | None = None) -> pd.DataFrame:
    where = "m.review_status = 'Approved' AND m.deleted_at IS NULL AND c.archived = 0 AND c.deleted_at IS NULL"
    params: list[Any] = []
    if period:
        where += " AND m.reporting_period = ?"
        params.append(period)
    return query_df(
        f"""
        SELECT m.*, c.display_name_en, c.display_name_zh, c.industry, c.impact_theme, c.status AS company_status
        FROM financial_metrics m
        JOIN companies c ON c.id = m.company_id
        WHERE {where}
        """,
        params,
    )


def metrics_wide(period: str) -> pd.DataFrame:
    df = get_official_metrics(period)
    if df.empty:
        return pd.DataFrame()
    wide = df.pivot_table(index=["company_id", "display_name_en", "display_name_zh", "industry", "impact_theme"], columns="metric_code", values="approved_value", aggfunc="last").reset_index()
    wide = ensure_metric_columns(wide)
    latest_doc = query_df(
        """
        SELECT company_id, reporting_period, MAX(uploaded_at) AS last_updated
        FROM documents
        WHERE deleted_at IS NULL
        GROUP BY company_id, reporting_period
        """
    )
    wide = wide.merge(latest_doc[latest_doc["reporting_period"] == period][["company_id", "last_updated"]], on="company_id", how="left")
    wide["reporting_period"] = period
    wide["data_freshness_days"] = (pd.Timestamp.utcnow().tz_localize(None) - pd.to_datetime(wide["last_updated"], errors="coerce")).dt.days
    wide["status"] = wide.apply(row_status, axis=1)
    return wide


def metrics_wide_from_conn(conn: sqlite3.Connection, period: str) -> pd.DataFrame:
    df = pd.read_sql_query(
        """
        SELECT m.*, c.display_name_en, c.display_name_zh, c.industry, c.impact_theme, c.status AS company_status
        FROM financial_metrics m
        JOIN companies c ON c.id = m.company_id
        WHERE m.review_status = 'Approved'
          AND m.deleted_at IS NULL
          AND c.archived = 0
          AND c.deleted_at IS NULL
          AND m.reporting_period = ?
        """,
        conn,
        params=(period,),
    )
    if df.empty:
        return pd.DataFrame()
    wide = df.pivot_table(index=["company_id", "display_name_en", "display_name_zh", "industry", "impact_theme"], columns="metric_code", values="approved_value", aggfunc="last").reset_index()
    wide = ensure_metric_columns(wide)
    latest_doc = pd.read_sql_query(
        """
        SELECT company_id, reporting_period, MAX(uploaded_at) AS last_updated
        FROM documents
        WHERE deleted_at IS NULL
        GROUP BY company_id, reporting_period
        """,
        conn,
    )
    wide = wide.merge(latest_doc[latest_doc["reporting_period"] == period][["company_id", "last_updated"]], on="company_id", how="left")
    wide["reporting_period"] = period
    wide["data_freshness_days"] = (pd.Timestamp.utcnow().tz_localize(None) - pd.to_datetime(wide["last_updated"], errors="coerce")).dt.days
    wide["status"] = wide.apply(row_status, axis=1)
    return wide


def ensure_metric_columns(wide: pd.DataFrame) -> pd.DataFrame:
    for code in METRIC_CODES:
        if code not in wide.columns:
            wide[code] = math.nan
    return wide


def company_history(company_id: int) -> pd.DataFrame:
    df = query_df(
        """
        SELECT * FROM financial_metrics
        WHERE company_id = ? AND review_status = 'Approved' AND deleted_at IS NULL
        ORDER BY reporting_period, metric_code
        """,
        (company_id,),
    )
    if df.empty:
        return df
    return df.pivot_table(index="reporting_period", columns="metric_code", values="approved_value", aggfunc="last").reindex(PERIODS).reset_index()


def row_status(row: pd.Series) -> str:
    if pd.notna(row.get("data_freshness_days")) and row["data_freshness_days"] > 90:
        return "Stale"
    if row.get("estimated_runway_months", 36) < 9 or row.get("revenue_qoq_growth", 0) < -0.15:
        return "Needs Review"
    if row.get("estimated_runway_months", 36) < 15 or row.get("revenue_qoq_growth", 0) < 0:
        return "Watch"
    return "Healthy"


def portfolio_stats(period: str) -> dict[str, Any]:
    wide = metrics_wide(period)
    if wide.empty:
        return {}
    return {
        "company_count": len(get_companies()),
        "coverage": len(wide) / max(len(get_companies()), 1),
        "median_revenue_growth": safe_median(wide["revenue_qoq_growth"]),
        "positive_growth_ratio": safe_positive_ratio(wide["revenue_qoq_growth"]),
        "median_gross_margin": safe_median(wide["gross_margin"]),
        "profitable_count": int((wide["net_income"] > 0).sum()),
        "declining_cash_count": count_declining_cash(period),
        "pending_review": int(query_df("SELECT COUNT(*) AS c FROM review_items WHERE status = 'Pending'")["c"].iloc[0]),
        "active_alerts": int(query_df("SELECT COUNT(*) AS c FROM alerts WHERE resolved_at IS NULL")["c"].iloc[0]),
    }


def safe_median(series: pd.Series) -> float:
    clean = series.dropna()
    return math.nan if clean.empty else float(clean.median())


def safe_positive_ratio(series: pd.Series) -> float:
    clean = series.dropna()
    return math.nan if clean.empty else float((clean > 0).mean())


def count_declining_cash(period: str) -> int:
    idx = PERIODS.index(period)
    if idx == 0:
        return 0
    current = metrics_wide(period)
    previous = metrics_wide(PERIODS[idx - 1])
    if current.empty or previous.empty:
        return 0
    merged = current[["company_id", "cash_and_cash_equivalents"]].merge(previous[["company_id", "cash_and_cash_equivalents"]], on="company_id", suffixes=("_cur", "_prev"))
    return int((merged["cash_and_cash_equivalents_cur"] < merged["cash_and_cash_equivalents_prev"]).sum())


def historical_stats() -> pd.DataFrame:
    rows = []
    for period in PERIODS:
        stats = portfolio_stats(period)
        if stats:
            rows.append({"period": period, **stats})
    return pd.DataFrame(rows)


def rebuild_alerts(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM alerts")
    latest = metrics_wide_from_conn(conn, "2026 Q2")
    if latest.empty:
        return
    prev = metrics_wide_from_conn(conn, "2026 Q1")
    prev_lookup = prev.set_index("company_id") if not prev.empty else pd.DataFrame()
    for _, row in latest.iterrows():
        checks = []
        checks.append((row.get("estimated_runway_months", 36) < 9, "Financial", "High", "estimated_runway_months", f"{row.get('estimated_runway_months', 0):.1f} mo", "Runway below 9 months"))
        checks.append((row.get("revenue_qoq_growth", 0) < -0.20, "Financial", "High", "revenue", fmt_money(row.get("revenue")), "Revenue declined >20% QoQ"))
        if row["company_id"] in getattr(prev_lookup, "index", []):
            p = prev_lookup.loc[row["company_id"]]
            ar_growth = pct(row.get("accounts_receivable"), p.get("accounts_receivable"))
            inv_growth = pct(row.get("inventory"), p.get("inventory"))
            checks.append((ar_growth is not None and ar_growth > 0.55, "Financial", "Medium", "accounts_receivable", fmt_money(row.get("accounts_receivable")), "Accounts receivable increased sharply"))
            checks.append((inv_growth is not None and inv_growth > 0.50, "Financial", "Medium", "inventory", fmt_money(row.get("inventory")), "Inventory increased sharply"))
        checks.append((row.get("data_freshness_days", 0) > 90, "Data Freshness", "Medium", "last_updated", f"{row.get('data_freshness_days')} days", "No portfolio update for more than 90 days"))
        for active, category, severity, metric, current_value, reason in checks:
            if active:
                conn.execute(
                    """
                    INSERT INTO alerts (company_id, category, severity, triggered_metric, current_value, previous_value, reason, alert_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (int(row["company_id"]), category, severity, metric, current_value, "", reason, now()),
                )


def fmt_money(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "-"
    return f"NT${value / 1_000_000:,.1f}M"


def create_upload(conn: sqlite3.Connection, company_id: int, filename: str, file_hash: str, row_count: int, period_start: str | None, period_end: str | None, status: str = "validated") -> int:
    return conn.execute(
        """
        INSERT INTO uploads (company_id, filename, file_hash, uploaded_at, status, row_count, period_start, period_end)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (company_id, filename, file_hash, now(), status, row_count, period_start, period_end),
    ).lastrowid


def upsert_financial_metrics(conn: sqlite3.Connection, company_id: int, upload_id: int, rows: list[dict[str, Any]]) -> tuple[int, int, int]:
    inserted = updated = skipped = 0
    for row in rows:
        value = row.get("value")
        if value is None or (isinstance(value, float) and math.isnan(value)):
            skipped += 1
            continue
        existing = conn.execute(
            """
            SELECT id FROM financial_metrics
            WHERE company_id = ? AND period = ? AND scope = ? AND metric_code = ? AND deleted_at IS NULL
            """,
            (company_id, row["period"], row["scope"], row["metric_code"]),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE financial_metrics
                SET value = ?, normalized_value = ?, approved_value = ?, raw_value = ?, source_upload_id = ?,
                    source_label = ?, updated_at = ?, reporting_period = ?
                WHERE id = ?
                """,
                (value, value, value, str(value), upload_id, row.get("metric_label"), now(), row["period"], existing["id"]),
            )
            updated += 1
        else:
            conn.execute(
                """
                INSERT INTO financial_metrics
                (company_id, reporting_period, period, scope, metric_code, raw_value, normalized_value, value,
                 source_upload_id, source_label, extraction_method, confidence, review_status, approved_value, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CSV Import', 1, 'Approved', ?, ?, ?)
                """,
                (company_id, row["period"], row["period"], row["scope"], row["metric_code"], str(value), value, value, upload_id, row.get("metric_label"), value, now(), now()),
            )
            inserted += 1
    return inserted, updated, skipped


def import_financial_csv(company_id: int, parsed: Any) -> dict[str, int]:
    all_rows: list[dict[str, Any]] = []
    for frame in [parsed.quarterly, parsed.cumulative]:
        if not frame.empty:
            all_rows.extend(frame.to_dict("records"))
    available = getattr(parsed, "available_periods", []) or []
    period_start = available[0] if available else (parsed.periods[0] if parsed.periods else None)
    period_end = available[-1] if available else (parsed.periods[-1] if parsed.periods else None)
    with connect() as conn:
        upload_id = create_upload(conn, company_id, parsed.filename, parsed.file_hash, len(all_rows), period_start, period_end, status="imported")
        inserted, updated, skipped = upsert_financial_metrics(conn, company_id, upload_id, all_rows)
        log(conn, None, "csv_import", "upload", upload_id, None, {"inserted": inserted, "updated": updated, "skipped": skipped})
    return {"upload_id": upload_id, "inserted": inserted, "updated": updated, "skipped": skipped}


def get_upload_history(company_id: int | None = None) -> pd.DataFrame:
    if company_id is None:
        return query_df("SELECT * FROM uploads ORDER BY uploaded_at DESC")
    return query_df("SELECT * FROM uploads WHERE company_id = ? ORDER BY uploaded_at DESC", (company_id,))


def get_company_metrics(company_id: int, scope: str | None = None) -> pd.DataFrame:
    params: list[Any] = [company_id]
    scope_clause = ""
    if scope:
        scope_clause = "AND scope = ?"
        params.append(scope)
    return query_df(
        f"""
        SELECT * FROM financial_metrics
        WHERE company_id = ? AND period IS NOT NULL AND deleted_at IS NULL {scope_clause}
        ORDER BY period, metric_code
        """,
        params,
    )


def get_company_metrics_wide(company_id: int, scope: str = "quarterly") -> pd.DataFrame:
    df = get_company_metrics(company_id, scope)
    if df.empty:
        return pd.DataFrame()
    wide = df.pivot_table(index="period", columns="metric_code", values="value", aggfunc="last").reset_index()
    for code in METRIC_CODES:
        if code not in wide.columns:
            wide[code] = math.nan
    return wide.sort_values("period", key=lambda s: s.map(period_sort_key))


def get_company_available_periods(company_id: int, scope: str = "quarterly") -> list[str]:
    wide = get_company_metrics_wide(company_id, scope)
    if wide.empty:
        return []
    available = wide.dropna(how="all", subset=METRIC_CODES)
    return sorted(available["period"].dropna().unique().tolist(), key=period_sort_key)


def get_company_metrics_for_period(company_id: int, period: str, scope: str = "quarterly") -> dict[str, Any]:
    wide = get_company_metrics_wide(company_id, scope)
    if wide.empty:
        return {}
    row = wide[wide["period"] == period]
    return {} if row.empty else row.iloc[0].to_dict()


def get_company_metric_history(company_id: int, metric_code: str, scope: str = "quarterly") -> pd.DataFrame:
    wide = get_company_metrics_wide(company_id, scope)
    if wide.empty or metric_code not in wide.columns:
        return pd.DataFrame(columns=["period", metric_code])
    return wide[["period", metric_code]].dropna(subset=[metric_code]).sort_values("period", key=lambda s: s.map(period_sort_key))


def get_company_upload_history(company_id: int) -> pd.DataFrame:
    return get_upload_history(company_id)


def get_portfolio_metrics(period: str, scope: str = "quarterly") -> pd.DataFrame:
    df = query_df(
        """
        SELECT m.company_id, m.period, m.scope, m.metric_code, m.value,
               c.display_name_en, c.display_name_zh, c.industry, c.impact_theme
        FROM financial_metrics m
        JOIN companies c ON c.id = m.company_id
        WHERE m.period = ? AND m.scope = ? AND m.deleted_at IS NULL AND c.archived = 0 AND c.deleted_at IS NULL
        """,
        (period, scope),
    )
    if df.empty:
        return pd.DataFrame()
    wide = df.pivot_table(index=["company_id", "period", "display_name_en", "display_name_zh", "industry", "impact_theme"], columns="metric_code", values="value", aggfunc="last").reset_index()
    for code in METRIC_CODES:
        if code not in wide.columns:
            wide[code] = math.nan
    latest = get_latest_uploads()
    latest_periods = get_latest_reporting_periods()
    wide = wide.merge(latest, on="company_id", how="left").merge(latest_periods, on="company_id", how="left")
    return wide


def get_latest_reporting_periods() -> pd.DataFrame:
    df = query_df(
        """
        SELECT company_id, MAX(period) AS latest_period
        FROM financial_metrics
        WHERE period IS NOT NULL AND deleted_at IS NULL
        GROUP BY company_id
        """
    )
    return df


def get_latest_reporting_period(company_id: int) -> str | None:
    df = get_latest_reporting_periods()
    row = df[df["company_id"] == company_id]
    return None if row.empty else row.iloc[0]["latest_period"]


def get_latest_uploads() -> pd.DataFrame:
    return query_df(
        """
        SELECT company_id, MAX(uploaded_at) AS last_upload
        FROM uploads
        GROUP BY company_id
        """
    )


def get_latest_upload(company_id: int) -> dict[str, Any] | None:
    df = query_df("SELECT * FROM uploads WHERE company_id = ? ORDER BY uploaded_at DESC LIMIT 1", (company_id,))
    return None if df.empty else df.iloc[0].to_dict()


def portfolio_summary(period: str) -> dict[str, Any]:
    companies = get_companies()
    wide = get_portfolio_metrics(period, "quarterly")
    if wide.empty:
        return {
            "company_count": len(companies),
            "with_data": 0,
            "missing": len(companies),
            "median_qoq": math.nan,
            "median_yoy": math.nan,
            "median_gross_margin": math.nan,
            "profitable_ratio": math.nan,
        }
    wide = add_growth_columns(wide)
    return {
        "company_count": len(companies),
        "with_data": int(wide["company_id"].nunique()),
        "missing": int(len(companies) - wide["company_id"].nunique()),
        "median_qoq": safe_median(wide["revenue_qoq_growth"]),
        "median_yoy": safe_median(wide["revenue_yoy_growth"]),
        "median_gross_margin": safe_median(wide["gross_margin"]),
        "profitable_ratio": safe_positive_ratio(wide["pretax_income"]),
    }


def add_growth_columns(wide: pd.DataFrame) -> pd.DataFrame:
    if wide.empty:
        return wide
    out = wide.copy()
    qoq_values = []
    yoy_values = []
    for _, row in out.iterrows():
        history = get_company_metrics_wide(int(row["company_id"]), "quarterly")
        history = history.sort_values("period", key=lambda s: s.map(period_sort_key))
        current_period = row.get("period") or out.get("period")
        if "period" not in row or pd.isna(row.get("period")):
            current_period = None
        if current_period is None:
            qoq_values.append(math.nan)
            yoy_values.append(math.nan)
            continue
        idx = history.index[history["period"] == current_period].tolist()
        if not idx:
            qoq_values.append(math.nan)
            yoy_values.append(math.nan)
            continue
        pos = history.index.get_loc(idx[0])
        current = row.get("revenue")
        prev = history.iloc[pos - 1]["revenue"] if pos >= 1 else math.nan
        four = history.iloc[pos - 4]["revenue"] if pos >= 4 else math.nan
        qoq_values.append(calc_growth(current, prev))
        yoy_values.append(calc_growth(current, four))
    out["revenue_qoq_growth"] = qoq_values
    out["revenue_yoy_growth"] = yoy_values
    return out


def calc_growth(current: Any, previous: Any) -> float:
    if current is None or previous is None or pd.isna(current) or pd.isna(previous) or previous == 0:
        return math.nan
    return (float(current) / float(previous)) - 1


def get_company_financial_context(company_id: int, periods: list[str] | None = None) -> dict[str, Any]:
    metrics = get_company_metrics(company_id)
    if periods:
        metrics = metrics[metrics["period"].isin(periods)]
    return {
        "company": get_company(company_id),
        "metrics": metrics.to_dict("records"),
        "latest_period": get_latest_reporting_period(company_id),
        "latest_upload": get_latest_upload(company_id),
    }


def period_sort_key(period: str) -> tuple[int, int]:
    text = str(period)
    if len(text) >= 6 and "Q" in text:
        year, quarter = text.split("Q", 1)
        try:
            return int(year), int(quarter[:1])
        except ValueError:
            return 0, 0
    return 0, 0


def create_company(data: dict[str, Any], user_id: int | None = None) -> int:
    name = str(data.get("name") or data.get("display_name_zh") or data.get("display_name_en") or "").strip()
    if not name:
        raise ValueError("Company name is required.")
    industry = str(data.get("industry") or "").strip()
    impact_theme = str(data.get("impact_theme") or "").strip()
    investment_year = int(data.get("investment_year") or datetime.now().year)
    with connect() as conn:
        company_id = conn.execute(
            """
            INSERT INTO companies (display_name_en, display_name_zh, industry, impact_theme, investment_year, status, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'Active', ?, ?, ?)
            """,
            (
                str(data.get("display_name_en") or name).strip(),
                str(data.get("display_name_zh") or name).strip(),
                industry,
                impact_theme,
                investment_year,
                str(data.get("notes") or "").strip(),
                now(),
                now(),
            ),
        ).lastrowid
        log(conn, user_id, "company_create", "company", company_id, None, data)
        return company_id


def update_company(company_id: int, data: dict[str, Any], user_id: int | None = None) -> None:
    name = str(data.get("name") or data.get("display_name_zh") or data.get("display_name_en") or "").strip()
    if not name:
        raise ValueError("Company name is required.")
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone())
        conn.execute(
            """
            UPDATE companies
            SET display_name_en = ?, display_name_zh = ?, industry = ?, impact_theme = ?, status = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                str(data.get("display_name_en") or name).strip(),
                str(data.get("display_name_zh") or name).strip(),
                str(data.get("industry") or "").strip(),
                str(data.get("impact_theme") or "").strip(),
                str(data.get("status") or before.get("status") or "Active").strip(),
                str(data.get("notes") or "").strip(),
                now(),
                company_id,
            ),
        )
        log(conn, user_id, "company_edit", "company", company_id, before, data)


def archive_company(company_id: int, user_id: int) -> None:
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone())
        conn.execute("UPDATE companies SET archived = 1, updated_at = ? WHERE id = ?", (now(), company_id))
        log(conn, user_id, "company_archive", "company", company_id, before, {"archived": 1})


def delete_company(company_id: int, user_id: int | None = None) -> None:
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone())
        deleted_at = now()
        conn.execute("UPDATE companies SET deleted_at = ?, updated_at = ? WHERE id = ?", (deleted_at, deleted_at, company_id))
        log(conn, user_id, "company_delete", "company", company_id, before, {"deleted_at": deleted_at})


def upsert_manual_financial_metric(company_id: int, period: str, scope: str, metric_code: str, value: float, user_id: int | None = None) -> None:
    timestamp = now()
    with connect() as conn:
        existing = conn.execute(
            """
            SELECT * FROM financial_metrics
            WHERE company_id = ? AND period = ? AND scope = ? AND metric_code = ? AND deleted_at IS NULL
            """,
            (company_id, period, scope, metric_code),
        ).fetchone()
        if existing:
            before = dict(existing)
            conn.execute(
                """
                UPDATE financial_metrics
                SET raw_value = ?, normalized_value = ?, approved_value = ?, value = ?,
                    review_status = 'Approved', updated_at = ?
                WHERE id = ?
                """,
                (str(value), value, value, value, timestamp, existing["id"]),
            )
            metric_id = int(existing["id"])
            action = "metric_manual_edit"
        else:
            before = None
            metric_id = conn.execute(
                """
                INSERT INTO financial_metrics
                (company_id, reporting_period, period, scope, metric_code, raw_value, normalized_value, value,
                 source_label, extraction_method, confidence, review_status, approved_value, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Manual Edit', 1, 'Approved', ?, ?, ?)
                """,
                (company_id, period, period, scope, metric_code, str(value), value, value, metric_code, value, timestamp, timestamp),
            ).lastrowid
            action = "metric_manual_create"
        log(conn, user_id, action, "financial_metric", metric_id, before, {"company_id": company_id, "period": period, "scope": scope, "metric_code": metric_code, "value": value})
        rebuild_alerts(conn)


def delete_financial_metric_by_key(company_id: int, period: str, scope: str, metric_code: str, user_id: int | None = None) -> None:
    deleted_at = now()
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM financial_metrics
            WHERE company_id = ? AND period = ? AND scope = ? AND metric_code = ? AND deleted_at IS NULL
            """,
            (company_id, period, scope, metric_code),
        ).fetchall()
        for row in rows:
            before = dict(row)
            conn.execute("UPDATE financial_metrics SET deleted_at = ?, updated_at = ? WHERE id = ?", (deleted_at, deleted_at, row["id"]))
            log(conn, user_id, "metric_manual_delete", "financial_metric", row["id"], before, {"deleted_at": deleted_at})
        rebuild_alerts(conn)


def delete_financial_period(company_id: int, period: str, scope: str, user_id: int | None = None) -> int:
    deleted_at = now()
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM financial_metrics
            WHERE company_id = ? AND period = ? AND scope = ? AND deleted_at IS NULL
            """,
            (company_id, period, scope),
        ).fetchall()
        for row in rows:
            before = dict(row)
            conn.execute("UPDATE financial_metrics SET deleted_at = ?, updated_at = ? WHERE id = ?", (deleted_at, deleted_at, row["id"]))
            log(conn, user_id, "financial_period_delete", "financial_metric", row["id"], before, {"deleted_at": deleted_at, "period": period, "scope": scope})
        rebuild_alerts(conn)
        return len(rows)


def approve_metric(metric_id: int, final_value: float, user_id: int, comment: str = "") -> None:
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM financial_metrics WHERE id = ?", (metric_id,)).fetchone())
        conn.execute(
            "UPDATE financial_metrics SET approved_value = ?, normalized_value = ?, review_status = 'Approved', updated_at = ? WHERE id = ?",
            (final_value, final_value, now(), metric_id),
        )
        conn.execute(
            "UPDATE review_items SET status = 'Approved', reviewer_id = ?, final_value = ?, review_comment = ?, reviewed_at = ? WHERE metric_id = ?",
            (user_id, str(final_value), comment, now(), metric_id),
        )
        log(conn, user_id, "metric_approve", "financial_metric", metric_id, before, {"approved_value": final_value})
        rebuild_alerts(conn)


def reject_metric(metric_id: int, user_id: int, comment: str = "") -> None:
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM financial_metrics WHERE id = ?", (metric_id,)).fetchone())
        conn.execute("UPDATE financial_metrics SET review_status = 'Rejected', updated_at = ? WHERE id = ?", (now(), metric_id))
        conn.execute(
            "UPDATE review_items SET status = 'Rejected', reviewer_id = ?, review_comment = ?, reviewed_at = ? WHERE metric_id = ?",
            (user_id, comment, now(), metric_id),
        )
        log(conn, user_id, "metric_reject", "financial_metric", metric_id, before, {"review_status": "Rejected"})
        rebuild_alerts(conn)


def edit_metric(metric_id: int, final_value: float, user_id: int, approve: bool = True) -> None:
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM financial_metrics WHERE id = ?", (metric_id,)).fetchone())
        review_status = "Approved" if approve else "Pending"
        approved = final_value if approve else None
        conn.execute(
            "UPDATE financial_metrics SET normalized_value = ?, approved_value = ?, value = ?, review_status = ?, updated_at = ? WHERE id = ?",
            (final_value, approved, final_value, review_status, now(), metric_id),
        )
        conn.execute(
            "UPDATE review_items SET final_value = ?, status = ? WHERE metric_id = ?",
            (str(final_value), review_status, metric_id),
        )
        log(conn, user_id, "metric_edit", "financial_metric", metric_id, before, {"value": final_value, "review_status": review_status})
        rebuild_alerts(conn)


def delete_metric(metric_id: int, user_id: int) -> None:
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM financial_metrics WHERE id = ?", (metric_id,)).fetchone())
        conn.execute("UPDATE financial_metrics SET deleted_at = ?, updated_at = ? WHERE id = ?", (now(), now(), metric_id))
        log(conn, user_id, "metric_delete", "financial_metric", metric_id, before, {"deleted_at": now()})
        rebuild_alerts(conn)


def soft_delete_document(document_id: int, user_id: int) -> None:
    with connect() as conn:
        before = dict(conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone())
        conn.execute("UPDATE documents SET deleted_at = ? WHERE id = ?", (now(), document_id))
        conn.execute("UPDATE financial_metrics SET deleted_at = ?, updated_at = ? WHERE source_document_id = ?", (now(), now(), document_id))
        log(conn, user_id, "document_delete", "document", document_id, before, {"deleted_at": now()})
        rebuild_alerts(conn)


def log(conn: sqlite3.Connection, user_id: int | None, action: str, entity_type: str, entity_id: int | None, before: Any, after: Any) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (user_id, action, entity_type, entity_id, before_value, after_value, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, action, entity_type, entity_id, json.dumps(before, default=str, ensure_ascii=False) if before is not None else None, json.dumps(after, default=str, ensure_ascii=False) if after is not None else None, now()),
    )
