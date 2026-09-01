from __future__ import annotations

from datetime import date
from typing import Any

from .utils import clean_text, fetch_json, parse_date, parse_number, roc_to_gregorian


IPO_HUB_URL = "https://mops.twse.com.tw/IPO/imformationhub.html"
APPLY_LISTING_LOCAL_URL = "https://openapi.twse.com.tw/v1/company/applylistingLocal"
AUCTION_URL = "https://www.twse.com.tw/rwd/zh/announcement/auction?response=json"


def determine_ipo_stage(record: dict[str, Any]) -> str:
    if record.get("listing_date"):
        return "已掛牌"
    if record.get("regulator_record_date"):
        return "備查 / 核准"
    if record.get("board_approval_date"):
        return "董事會通過"
    if record.get("review_committee_date"):
        return "審議會"
    if record.get("application_date"):
        return "已申請"
    return "未判定"


def determine_auction_status(record: dict[str, Any], today: date | None = None) -> str:
    today = today or date.today()
    if clean_text(record.get("cancelled")):
        return "已取消"
    if record.get("actual_underwriting_price") is not None or record.get("weighted_average_bid_price") is not None:
        return "已開標"
    start = parse_date(record.get("auction_start_date"))
    end = parse_date(record.get("auction_end_date"))
    open_date = parse_date(record.get("opening_date"))
    delivery = parse_date(record.get("listing_or_delivery_date"))
    if start and today < start:
        return "即將開始"
    if start and end and start <= today <= end:
        return "投標中"
    if end and open_date and end < today < open_date:
        return "等待開標"
    if open_date and today >= open_date:
        return "已開標"
    if delivery and today >= delivery:
        return "已完成"
    return "資料不足"


def fetch_listing_applications() -> list[dict[str, Any]]:
    rows = fetch_json(APPLY_LISTING_LOCAL_URL)
    normalized: list[dict[str, Any]] = []
    for row in rows:
        item = {
            "market": "上市",
            "company_code": clean_text(row.get("Company")),
            "company_name": clean_text(row.get("ApplicationDate")),
            "application_date": roc_to_gregorian(row.get("Chairman")),
            "chairman": clean_text(row.get("AmountofCapital ")),
            "capital_thousand": parse_number(row.get("CommitteeDate")),
            "review_committee_date": roc_to_gregorian(row.get("ApprovedDate")),
            "board_approval_date": roc_to_gregorian(row.get("AgreementDate")),
            "regulator_record_date": roc_to_gregorian(row.get("ListingDate")),
            "listing_date": roc_to_gregorian(row.get("ApprovedListingDate")),
            "lead_underwriter": clean_text(row.get("Underwriter")),
            "underwriting_price": parse_number(row.get("UnderwritingPrice")),
            "note": clean_text(row.get("Note")),
            "source_code": "TWSE",
            "dataset_code": "twse_applylisting_local",
            "source_url": APPLY_LISTING_LOCAL_URL,
        }
        if item["company_code"]:
            item["normalized_stage"] = determine_ipo_stage(item)
            normalized.append(item)
    return normalized


def fetch_auction_events() -> list[dict[str, Any]]:
    payload = fetch_json(AUCTION_URL)
    fields = payload.get("fields") or []
    normalized: list[dict[str, Any]] = []
    for raw in payload.get("data") or []:
        row = dict(zip(fields, raw))
        item = {
            "company_name": clean_text(row.get("證券名稱")),
            "security_code": clean_text(row.get("證券代號")),
            "market": clean_text(row.get("發行市場")),
            "security_type": clean_text(row.get("發行性質")),
            "auction_method": clean_text(row.get("競拍方式")),
            "auction_start_date": roc_to_gregorian(row.get("投標開始日")),
            "auction_end_date": roc_to_gregorian(row.get("投標結束日")),
            "opening_date": roc_to_gregorian(row.get("開標日期")),
            "auction_shares": parse_number(row.get("競拍數量(張)")),
            "minimum_bid_price": parse_number(row.get("最低投標價格(元)")),
            "minimum_winning_price": parse_number(row.get("最低得標價格(元)")),
            "maximum_winning_price": parse_number(row.get("最高得標價格(元)")),
            "weighted_average_bid_price": parse_number(row.get("得標加權平均價格(元)")),
            "actual_underwriting_price": parse_number(row.get("實際承銷價格(元)")),
            "lead_underwriter": clean_text(row.get("主辦券商")),
            "listing_or_delivery_date": roc_to_gregorian(row.get("撥券日期(上市、上櫃日期)")),
            "cancelled": clean_text(row.get("取消競價拍賣(流標或取消)")),
            "source_code": "TWSE",
            "dataset_code": "twse_auction",
            "source_url": AUCTION_URL,
        }
        if item["security_code"]:
            item["status"] = determine_auction_status(item)
            normalized.append(item)
    return normalized

