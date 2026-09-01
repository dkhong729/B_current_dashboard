from __future__ import annotations

from typing import Any

from .utils import clean_text, fetch_json, parse_number, parse_percent, roc_to_gregorian


PUBLIC_COMPANY_URL = "https://openapi.twse.com.tw/v1/opendata/t187ap03_P"
PUBLIC_REVENUE_URL = "https://openapi.twse.com.tw/v1/opendata/t187ap05_P"


def fetch_public_companies() -> list[dict[str, Any]]:
    rows = fetch_json(PUBLIC_COMPANY_URL)
    normalized: list[dict[str, Any]] = []
    for row in rows:
        item = {
            "company_code": clean_text(row.get("公司代號")),
            "company_name": clean_text(row.get("公司名稱")),
            "company_short_name": clean_text(row.get("公司簡稱")),
            "industry": clean_text(row.get("產業別")),
            "business_description": clean_text(row.get("所營事業資料")),
            "capital_thousand": parse_number(row.get("實收資本額")),
            "chairman": clean_text(row.get("董事長")),
            "general_manager": clean_text(row.get("總經理")),
            "source_date": roc_to_gregorian(row.get("出表日期")),
            "source_code": "MOPS",
            "dataset_code": "mops_public_company_basic",
            "source_url": PUBLIC_COMPANY_URL,
        }
        if item["company_code"]:
            normalized.append(item)
    return normalized


def fetch_public_revenue() -> list[dict[str, Any]]:
    rows = fetch_json(PUBLIC_REVENUE_URL)
    normalized: list[dict[str, Any]] = []
    for row in rows:
        item = {
            "company_code": clean_text(row.get("公司代號")),
            "company_name": clean_text(row.get("公司名稱")),
            "industry": clean_text(row.get("產業別")),
            "revenue_month": clean_text(row.get("資料年月")),
            "monthly_revenue": parse_number(row.get("營業收入-當月營收")),
            "previous_month_revenue": parse_number(row.get("營業收入-上月營收")),
            "previous_year_month_revenue": parse_number(row.get("營業收入-去年當月營收")),
            "monthly_yoy": parse_percent(row.get("營業收入-去年同月增減(%)")),
            "ytd_revenue": parse_number(row.get("累計營業收入-當月累計營收")),
            "previous_year_ytd_revenue": parse_number(row.get("累計營業收入-去年累計營收")),
            "ytd_yoy": parse_percent(row.get("累計營業收入-前期比較增減(%)")),
            "note": clean_text(row.get("備註")),
            "source_date": roc_to_gregorian(row.get("出表日期")),
            "source_code": "MOPS",
            "dataset_code": "mops_public_company_revenue",
            "source_url": PUBLIC_REVENUE_URL,
        }
        if item["company_code"]:
            normalized.append(item)
    return normalized

