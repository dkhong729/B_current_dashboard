from __future__ import annotations

import csv
import io
from pathlib import Path

import auth
import db
import market_data
import pandas as pd
from streamlit.testing.v1 import AppTest
from csv_ingest import parse_upload_bytes, parse_value
from i18n import t
from market_sources.twse import determine_auction_status, determine_ipo_stage
from market_sources.utils import parse_number, parse_percent, roc_to_gregorian


ROOT = Path(__file__).resolve().parents[1]


def sample_csv(revenue_2026q1: str = "46,000", blank_2024: bool = False, include_2026q2: bool = False) -> bytes:
    periods = ["2024Q1", "2024Q2", "2024Q3", "2024Q4", "2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2"]

    def values(normal: list[str], q2_value: str = "") -> list[str]:
        out = normal.copy()
        if blank_2024:
            out[:4] = ["", "", "", ""]
        out[-1] = q2_value if include_2026q2 else ""
        return out

    cumulative = [
        ["營收", *values(["41,288", "82,000", "124,000", "170,000", "43,000", "88,000", "134,000", "180,000", "46,000", ""], "95,000")],
        ["毛利", *values(["15,896", "31,000", "47,000", "65,000", "17,000", "35,000", "53,000", "72,000", "18,000", ""], "19,000")],
        ["毛利率", *values(["38.50%", "37.80%", "37.90%", "38.20%", "39.50%", "39.80%", "39.60%", "40.00%", "39.13%", ""], "38.78%")],
        ["營業費用", *values(["12,000", "24,000", "36,000", "48,000", "13,000", "26,000", "39,000", "52,000", "14,000", ""], "15,000")],
        ["税前淨利", *values(["3,896", "7,000", "11,000", "17,000", "4,000", "9,000", "14,000", "20,000", "4,000", ""], "4,000")],
        ["税前淨利率", *values(["9.44%", "8.54%", "8.87%", "10.00%", "9.30%", "10.23%", "10.45%", "11.11%", "8.70%", ""], "8.16%")],
        ["現金和約當現金", *values(["80,000", "82,000", "83,000", "84,000", "90,000", "92,000", "95,000", "96,000", "98,000", ""], "99,000")],
        ["股本和資本公積", *values(["100,000", "100,000", "100,000", "100,000", "100,000", "100,000", "100,000", "100,000", "100,000", ""], "100,000")],
        ["保留盈餘", *values(["-74,806", "-70,000", "-66,000", "-60,000", "-56,000", "-50,000", "-44,000", "-38,000", "-34,000", ""], "-33,000")],
    ]
    quarterly = [
        ["營收", *values(["41,288", "40,712", "42,000", "46,000", "43,000", "45,000", "46,000", "46,000", revenue_2026q1, ""], "49,000")],
        ["毛利", *values(["15,896", "15,104", "16,000", "18,000", "17,000", "18,000", "18,000", "19,000", "18,000", ""], "19,000")],
        ["毛利率", *values(["38.50%", "37.10%", "38.10%", "39.13%", "39.50%", "40.00%", "39.13%", "41.30%", "39.13%", ""], "38.78%")],
        ["營業費用", *values(["12,000", "12,000", "12,000", "12,000", "13,000", "13,000", "13,000", "13,000", "14,000", ""], "15,000")],
        ["税前淨利", *values(["3,896", "3,104", "4,000", "6,000", "4,000", "5,000", "5,000", "6,000", "4,000", ""], "4,000")],
        ["税前淨利率", *values(["9.44%", "7.62%", "9.52%", "13.04%", "9.30%", "11.11%", "10.87%", "13.04%", "8.70%", ""], "8.16%")],
        ["現金和約當現金", *values(["80,000", "82,000", "83,000", "84,000", "90,000", "92,000", "95,000", "96,000", "98,000", ""], "99,000")],
        ["股本和資本公積", *values(["100,000", "100,000", "100,000", "100,000", "100,000", "100,000", "100,000", "100,000", "100,000", ""], "100,000")],
        ["保留盈餘", *values(["-74,806", "-70,000", "-66,000", "-60,000", "-56,000", "-50,000", "-44,000", "-38,000", "-34,000", ""], "-33,000")],
    ]
    rows = [["合併財報-累計", *[""] * 10], ["項目 \\ 季度", *periods], *cumulative, [""] * 11, ["合併財報-單季", *[""] * 10], ["項目 \\ 季度", *periods], *quarterly, [""] * 11]
    stream = io.StringIO()
    csv.writer(stream, lineterminator="\n").writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def prepare_empty_db(tmp_path, monkeypatch):
    path = tmp_path / "bcurrent.db"
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(db, "APP_DATA_DIR", tmp_path)
    db.init_app_db(path)
    return path


def test_database_initialization_starts_empty(tmp_path, monkeypatch):
    path = prepare_empty_db(tmp_path, monkeypatch)
    with db.connect(path) as conn:
        assert db.table_count(conn, "companies") == 0
        assert db.table_count(conn, "uploads") == 0
        assert db.table_count(conn, "financial_metrics") == 0
    assert db.get_companies().empty
    assert db.portfolio_summary("2026Q1")["company_count"] == 0


def test_simple_auth_helpers_are_still_available():
    password_hash = auth.hash_password("password")
    assert auth.verify_password("password", password_hash)
    assert auth.can("ADMIN", "delete_company")
    assert not auth.can("INTERN", "approve_metric")


def test_csv_value_parsing():
    assert parse_value("41,288") == 41288.0
    assert parse_value("-74,806") == -74806.0
    assert parse_value("4657.5") == 4657.5
    assert parse_value("38.50%") == 0.385
    assert parse_value("0.00%") == 0.0
    assert parse_value("0") == 0.0
    assert parse_value("") is None
    assert parse_value("NaN") is None
    assert parse_value("   ") is None


def test_csv_parser_detects_sections_and_nulls():
    parsed = parse_upload_bytes(sample_csv(), "A.csv")
    assert parsed.is_valid
    assert parsed.periods[0] == "2024Q1"
    assert parsed.periods[-1] == "2026Q2"
    assert parsed.latest_header_period == "2026Q2"
    assert parsed.latest_available_period == "2026Q1"
    assert parsed.cumulative["metric_code"].nunique() == 9
    assert parsed.quarterly["metric_code"].nunique() == 9
    assert parsed.missing_value_count > 0
    blank = parsed.quarterly[(parsed.quarterly["period"] == "2026Q2") & (parsed.quarterly["metric_code"] == "revenue")].iloc[0]
    assert pd.isna(blank["value"])
    margin = parsed.quarterly[(parsed.quarterly["period"] == "2024Q1") & (parsed.quarterly["metric_code"] == "gross_margin")].iloc[0]
    assert margin["value"] == 0.385


def test_b_csv_partial_history_starts_2025_and_tax_variant_maps():
    parsed = parse_upload_bytes(sample_csv(blank_2024=True, include_2026q2=True), "B.csv")
    assert parsed.is_valid
    assert parsed.periods[0] == "2024Q1"
    assert parsed.periods[-1] == "2026Q2"
    assert parsed.earliest_available_period == "2025Q1"
    assert parsed.latest_available_period == "2026Q2"
    assert parsed.quarterly["metric_code"].nunique() == 9
    assert "pretax_income" in set(parsed.quarterly["metric_code"])
    assert "cash_and_cash_equivalents" in set(parsed.quarterly["metric_code"])
    blank = parsed.quarterly[(parsed.quarterly["period"] == "2024Q1") & (parsed.quarterly["metric_code"] == "revenue")].iloc[0]
    assert pd.isna(blank["value"])


def test_create_company_import_upsert_and_dashboard_reads_db(tmp_path, monkeypatch):
    prepare_empty_db(tmp_path, monkeypatch)
    company_id = db.create_company({"name": "測試公司", "industry": "環境科技", "impact_theme": "永續成長"})
    parsed = parse_upload_bytes(sample_csv(), "A.csv")
    first = db.import_financial_csv(company_id, parsed)
    assert first["inserted"] == 162
    assert db.get_companies().shape[0] == 1
    assert db.get_upload_history(company_id).shape[0] == 1
    company = db.get_company_metrics_wide(company_id, "quarterly")
    assert company[company["period"] == "2026Q1"]["revenue"].iloc[0] == 46000.0
    assert db.get_latest_reporting_period(company_id) == "2026Q1"
    assert db.get_company_available_periods(company_id, "quarterly")[-1] == "2026Q1"
    assert db.get_company_metrics_for_period(company_id, "2026Q1", "quarterly")["revenue"] == 46000.0
    revenue_history = db.get_company_metric_history(company_id, "revenue", "quarterly")
    assert revenue_history["period"].iloc[-1] == "2026Q1"

    second_company = db.create_company({"name": "第二家公司"})
    db.import_financial_csv(second_company, parsed)
    assert db.portfolio_summary("2026Q1")["company_count"] == 2

    revised = parse_upload_bytes(sample_csv("47,500"), "A_revised.csv")
    result = db.import_financial_csv(company_id, revised)
    assert result["updated"] > 0
    company2 = db.get_company_metrics_wide(company_id, "quarterly")
    assert company2[company2["period"] == "2026Q1"]["revenue"].iloc[0] == 47500.0
    rows = db.query_df(
        """
        SELECT COUNT(*) AS c FROM financial_metrics
        WHERE company_id = ? AND period = '2026Q1' AND scope = 'quarterly' AND metric_code = 'revenue' AND deleted_at IS NULL
        """,
        (company_id,),
    )["c"].iloc[0]
    assert rows == 1


def test_new_company_without_financial_data_has_no_available_periods(tmp_path, monkeypatch):
    prepare_empty_db(tmp_path, monkeypatch)
    company_id = db.create_company({"name": "尚未匯入公司", "industry": "教育科技"})
    assert db.get_company_available_periods(company_id, "quarterly") == []
    assert db.get_company_metrics_for_period(company_id, "2026Q1", "quarterly") == {}
    assert db.get_company_metric_history(company_id, "revenue", "quarterly").empty


def test_company_and_financial_data_can_be_edited_and_deleted(tmp_path, monkeypatch):
    prepare_empty_db(tmp_path, monkeypatch)
    company_id = db.create_company({"name": "原始公司", "industry": "教育科技"})
    db.update_company(company_id, {"name": "更新公司", "industry": "醫療科技", "impact_theme": "健康", "status": "Active", "notes": "已更新"})
    company = db.get_company(company_id)
    assert company["display_name_zh"] == "更新公司"
    assert company["industry"] == "醫療科技"

    db.upsert_manual_financial_metric(company_id, "2026Q1", "quarterly", "revenue", 123.0)
    assert db.get_company_metrics_for_period(company_id, "2026Q1", "quarterly")["revenue"] == 123.0
    db.upsert_manual_financial_metric(company_id, "2026Q1", "quarterly", "revenue", 456.0)
    assert db.get_company_metrics_for_period(company_id, "2026Q1", "quarterly")["revenue"] == 456.0
    db.delete_financial_metric_by_key(company_id, "2026Q1", "quarterly", "revenue")
    assert db.get_company_available_periods(company_id, "quarterly") == []

    db.upsert_manual_financial_metric(company_id, "2026Q1", "quarterly", "revenue", 100.0)
    db.upsert_manual_financial_metric(company_id, "2026Q1", "quarterly", "gross_margin", 0.4)
    assert db.delete_financial_period(company_id, "2026Q1", "quarterly") == 2
    assert db.get_company_available_periods(company_id, "quarterly") == []

    db.delete_company(company_id)
    assert db.get_companies().empty


def test_upload_page_can_reset_after_import_success(tmp_path, monkeypatch):
    prepare_empty_db(tmp_path, monkeypatch)
    company_id = db.create_company({"name": "測試公司"})
    at = AppTest.from_file(ROOT / "app.py")
    at.session_state["user"] = {"id": 1, "username": "demo", "display_name": "demo", "role": "internal"}
    at.session_state["current_page"] = "upload"
    at.session_state["upload_company_id"] = company_id
    at.session_state["last_import_result"] = {"company_id": company_id, "company_name": "測試公司", "inserted": 1, "updated": 0, "skipped": 0, "period_start": "2026Q1", "period_end": "2026Q1", "updated_at": db.now()}
    at.run(timeout=10)
    assert len(at.exception) == 0
    assert any(button.label == "上傳下一份資料" for button in at.button)
    for button in at.button:
        if button.label == "上傳下一份資料":
            button.click().run(timeout=10)
            break
    assert len(at.exception) == 0
    assert "last_import_result" not in at.session_state
    assert not any(button.label == "上傳下一份資料" for button in at.button)
    assert len(at.file_uploader) == 1


def test_language_switch_strings():
    assert t("portfolio_overview", "en") == "Portfolio Overview"
    assert t("portfolio_overview", "zh") == "投資組合總覽"
    assert t("upload_financial_data", "en") == "Upload Financial Data"
    assert t("upload_financial_data", "zh") == "上傳財務資料"


def test_market_source_normalization_helpers():
    assert roc_to_gregorian("115/07/27") == "2026-07-27"
    assert roc_to_gregorian("1150727") == "2026-07-27"
    assert roc_to_gregorian("20260907") == "2026-09-07"
    assert parse_number("1,836") == 1836.0
    assert parse_number("-") is None
    assert parse_percent("39.025") == 0.39025
    assert parse_percent("-") is None


def test_market_stage_determination():
    assert determine_ipo_stage({"application_date": "2026-07-27"}) == "已申請"
    assert determine_ipo_stage({"application_date": "2026-07-27", "review_committee_date": "2026-08-01"}) == "審議會"
    assert determine_ipo_stage({"application_date": "2026-07-27", "board_approval_date": "2026-08-10"}) == "董事會通過"
    assert determine_ipo_stage({"application_date": "2026-07-27", "regulator_record_date": "2026-08-15"}) == "備查 / 核准"
    assert determine_ipo_stage({"application_date": "2026-07-27", "listing_date": "2026-09-01"}) == "已掛牌"
    assert determine_auction_status({"auction_start_date": "2026-09-03", "auction_end_date": "2026-09-05"}, today=pd.Timestamp("2026-09-01").date()) == "即將開始"
    assert determine_auction_status({"auction_start_date": "2026-09-01", "auction_end_date": "2026-09-03"}, today=pd.Timestamp("2026-09-02").date()) == "投標中"
    assert determine_auction_status({"auction_start_date": "2026-09-01", "auction_end_date": "2026-09-03", "opening_date": "2026-09-05"}, today=pd.Timestamp("2026-09-04").date()) == "等待開標"
    assert determine_auction_status({"auction_start_date": "2026-09-01", "auction_end_date": "2026-09-03", "opening_date": "2026-09-05"}, today=pd.Timestamp("2026-09-06").date()) == "已開標"


def test_market_upsert_change_detection_and_watchlist(tmp_path, monkeypatch):
    prepare_empty_db(tmp_path, monkeypatch)
    market_data.upsert_public_companies(
        [
            {
                "company_code": "9999",
                "company_name": "雷達公司",
                "company_short_name": "雷達",
                "industry": "科技",
                "business_description": "測試",
                "capital_thousand": 1000,
                "source_date": "2026-09-01",
                "source_code": "MOPS",
                "dataset_code": "mops_public_company_basic",
                "source_url": "https://openapi.twse.com.tw/v1/opendata/t187ap03_P",
            }
        ]
    )
    assert market_data.public_companies(days=None).shape[0] == 1
    assert market_data.market_changes(days=365).query("event_type == 'NEW_PUBLIC_COMPANY'").shape[0] == 1
    market_data.set_watchlist("9999", True, "mentor 關注")
    watched = market_data.public_companies(days=None, watch_only=True)
    assert watched.shape[0] == 1
    assert watched["watch_note"].iloc[0] == "mentor 關注"

    first_count = db.query_df("SELECT COUNT(*) AS c FROM public_companies")["c"].iloc[0]
    started_at = db.now()
    market_data.finish_source_run("TPEx", "temporary_failure", started_at, "failed", 0, None, "timeout")
    assert db.query_df("SELECT COUNT(*) AS c FROM public_companies")["c"].iloc[0] == first_count
