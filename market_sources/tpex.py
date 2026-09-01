from __future__ import annotations

from typing import Any

from .twse import determine_ipo_stage
from .utils import clean_text, fetch_json, parse_number, roc_to_gregorian


APPLY_LISTING_URL = "https://www.tpex.org.tw/openapi/v1/tpex_esb_applicant_companies"
EMERGING_RECOMMENDED_DEALER_URL = "https://www.tpex.org.tw/openapi/v1/tpex_esb_recommended_dealer"


def fetch_listing_applications() -> list[dict[str, Any]]:
    rows = fetch_json(APPLY_LISTING_URL)
    normalized: list[dict[str, Any]] = []
    for row in rows:
        capital = parse_number(row.get("CapitalWhileApplying"))
        if capital is not None and capital > 10_000_000:
            capital = capital / 1000
        item = {
            "market": "上櫃",
            "company_code": clean_text(row.get("SecuritiesCompanyCode")),
            "company_name": clean_text(row.get("CompanyName")),
            "application_date": roc_to_gregorian(row.get("Date")),
            "chairman": clean_text(row.get("Chairman")),
            "capital_thousand": capital,
            "review_committee_date": roc_to_gregorian(row.get("TPExListingScreeningCommitteeDate")),
            "board_approval_date": roc_to_gregorian(row.get("TPExSanctionedDate")),
            "regulator_record_date": roc_to_gregorian(row.get("TPExApprovedTradingDate")),
            "listing_date": roc_to_gregorian(row.get("ListingDate")),
            "lead_underwriter": clean_text(row.get("LeadUnderwriter")),
            "underwriting_price": parse_number(row.get("OfferingPrice")),
            "note": clean_text(row.get("Note")),
            "source_code": "TPEx",
            "dataset_code": "tpex_esb_applicant_companies",
            "source_url": APPLY_LISTING_URL,
        }
        if item["company_code"]:
            item["normalized_stage"] = determine_ipo_stage(item)
            normalized.append(item)
    return normalized


def fetch_emerging_registrations() -> list[dict[str, Any]]:
    rows = fetch_json(EMERGING_RECOMMENDED_DEALER_URL)
    normalized: list[dict[str, Any]] = []
    for row in rows:
        item = {
            "company_code": clean_text(row.get("SecuritiesCompanyCode")),
            "company_name": clean_text(row.get("CompanyName")),
            "registration_date": roc_to_gregorian(row.get("AddDate")),
            "chairman": "",
            "capital_thousand": None,
            "reference_price": None,
            "main_business": "",
            "lead_recommending_broker": clean_text(row.get("DealerName")),
            "co_recommending_brokers": clean_text(row.get("RecommendedDealersForAssistance")),
            "source_code": "TPEx",
            "dataset_code": "tpex_esb_recommended_dealer",
            "source_url": EMERGING_RECOMMENDED_DEALER_URL,
        }
        if item["company_code"]:
            normalized.append(item)
    return normalized

