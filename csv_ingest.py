from __future__ import annotations

import csv
import hashlib
import io
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

import pandas as pd


QUARTER_RE = re.compile(r"^(20\d{2})Q([1-4])$")

METRIC_ALIASES: dict[str, list[str]] = {
    "revenue": ["營收", "收入", "revenue", "sales", "\uee02\ue713"],
    "gross_profit": ["毛利", "gross profit", "\u7625\ueb8d\uf34a"],
    "gross_margin": ["毛利率", "gross margin", "\u7625\ueb8d\uf34a??"],
    "operating_expenses": ["營業費用", "operating expense", "opex", "\uee02\u5e73\u978e\u990c\ue713"],
    "pretax_income": ["稅前淨利", "稅前損益", "税前淨利", "税前損益", "pre-tax", "pretax", "\u8754\uf1af", "\u8754\ue394"],
    "pretax_margin": ["稅前淨利率", "稅前損益率", "税前淨利率", "税前損益率", "pretax margin", "pre-tax margin"],
    "cash_and_cash_equivalents": ["現金及約當現金", "現金和約當現金", "現金", "cash", "暸"],
    "paid_in_capital": ["實收資本", "股本和資本公積", "股本", "資本公積", "paid-in capital", "paid in capital"],
    "retained_earnings": ["保留盈餘", "累積虧損", "retained earnings", "\u977d\uecc9"],
}

FLOW_METRICS = {"revenue", "gross_profit", "operating_expenses", "pretax_income"}
PERCENT_METRICS = {"gross_margin", "pretax_margin"}


@dataclass
class ParsedCSV:
    filename: str
    file_hash: str
    periods: list[str] = field(default_factory=list)
    available_periods: list[str] = field(default_factory=list)
    cumulative: pd.DataFrame = field(default_factory=pd.DataFrame)
    quarterly: pd.DataFrame = field(default_factory=pd.DataFrame)
    warnings: list[str] = field(default_factory=list)
    valid_value_count: int = 0
    missing_value_count: int = 0

    @property
    def is_valid(self) -> bool:
        return bool(self.periods) and (not self.cumulative.empty or not self.quarterly.empty) and self.valid_value_count > 0

    @property
    def latest_header_period(self) -> str | None:
        return self.periods[-1] if self.periods else None

    @property
    def earliest_available_period(self) -> str | None:
        return self.available_periods[0] if self.available_periods else None

    @property
    def latest_available_period(self) -> str | None:
        return self.available_periods[-1] if self.available_periods else None


def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_upload_bytes(data: bytes, filename: str = "upload.csv") -> ParsedCSV:
    text = decode_csv_bytes(data)
    rows = list(csv.reader(io.StringIO(text)))
    parsed = parse_rows(rows, filename=filename, digest=file_sha256(data))
    validate_parsed(parsed)
    return parsed


def decode_csv_bytes(data: bytes) -> str:
    for encoding in ["utf-8-sig", "utf-8", "big5", "cp950"]:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_rows(rows: list[list[str]], filename: str, digest: str) -> ParsedCSV:
    parsed = ParsedCSV(filename=filename, file_hash=digest)
    section_indexes = find_sections(rows)
    if len(section_indexes) < 2:
        parsed.warnings.append("找不到完整的累計與單季兩個區段。")
    scopes = ["cumulative", "quarterly"]
    frames: dict[str, pd.DataFrame] = {}
    all_periods: list[str] = []
    valid = 0
    missing = 0

    for order, start in enumerate(section_indexes[:2]):
        scope = scopes[order]
        end = section_indexes[order + 1] if order + 1 < len(section_indexes) else len(rows)
        section_rows = rows[start + 1 : end]
        header_idx, periods = find_header(section_rows)
        if header_idx is None:
            parsed.warnings.append(f"{scope_label(scope)} 區段找不到季度欄位。")
            frames[scope] = pd.DataFrame()
            continue
        all_periods.extend([period for _, period in periods if period not in all_periods])
        metric_rows = []
        for row in section_rows[header_idx + 1 :]:
            if not any(cell.strip() for cell in row):
                continue
            label = row[0].strip() if row else ""
            if looks_like_section(label):
                break
            metric_code = normalize_metric(label)
            if not metric_code:
                if label:
                    parsed.warnings.append(f"未知財務指標：{label}，已略過。")
                continue
            for col_idx, period in periods:
                raw = row[col_idx].strip() if col_idx < len(row) else ""
                value = parse_value(raw)
                if value is None:
                    missing += 1
                else:
                    valid += 1
                metric_rows.append(
                    {
                        "scope": scope,
                        "period": period,
                        "metric_code": metric_code,
                        "metric_label": label,
                        "raw_value": raw,
                        "value": value,
                    }
                )
        frames[scope] = pd.DataFrame(metric_rows)

    parsed.periods = sorted(all_periods, key=period_sort_key)
    parsed.cumulative = frames.get("cumulative", pd.DataFrame())
    parsed.quarterly = frames.get("quarterly", pd.DataFrame())
    parsed.available_periods = available_periods(parsed)
    parsed.valid_value_count = valid
    parsed.missing_value_count = missing
    return parsed


def find_sections(rows: list[list[str]]) -> list[int]:
    indexes = []
    for i, row in enumerate(rows):
        first = row[0].strip() if row else ""
        if looks_like_section(first):
            indexes.append(i)
    if len(indexes) >= 2:
        return indexes
    header_indexes = [i for i, row in enumerate(rows) if find_quarter_columns(row)]
    if len(header_indexes) >= 2:
        return [max(0, header_indexes[0] - 1), max(0, header_indexes[1] - 1)]
    return indexes


def looks_like_section(text: str) -> bool:
    lowered = text.lower()
    return bool(text) and ("-" in text or "累計" in text or "單季" in text or "quarter" in lowered or "cumulative" in lowered)


def find_header(rows: list[list[str]]) -> tuple[int | None, list[tuple[int, str]]]:
    for i, row in enumerate(rows):
        quarters = find_quarter_columns(row)
        if quarters:
            return i, quarters
    return None, []


def find_quarter_columns(row: list[str]) -> list[tuple[int, str]]:
    periods = []
    for idx, cell in enumerate(row):
        normalized = normalize_period(cell)
        if normalized:
            periods.append((idx, normalized))
    return periods


def normalize_period(value: Any) -> str | None:
    text = str(value).strip().upper().replace(" ", "")
    match = QUARTER_RE.match(text)
    return text if match else None


def period_sort_key(period: str) -> tuple[int, int]:
    match = QUARTER_RE.match(period)
    if not match:
        return (0, 0)
    return (int(match.group(1)), int(match.group(2)))


def scope_label(scope: str) -> str:
    return "累計" if scope == "cumulative" else "單季"


def normalize_metric(label: str) -> str | None:
    normalized = normalize_text(label)
    if not normalized:
        return None
    # Prefer more specific margin matches before profit matches.
    ordered = ["gross_margin", "pretax_margin", "cash_and_cash_equivalents", "paid_in_capital", "retained_earnings", "operating_expenses", "pretax_income", "gross_profit", "revenue"]
    for code in ordered:
        for alias in METRIC_ALIASES[code]:
            if normalize_text(alias) in normalized:
                return code
    return None


def normalize_text(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    replacements = {
        "税": "稅",
        "臺": "台",
        "　": "",
        " ": "",
        "\t": "",
        "\r": "",
        "\n": "",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.lower().strip()


def parse_value(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "" or text.lower() in {"nan", "na", "n/a", "null", "-"}:
        return None
    is_percent = text.endswith("%")
    cleaned = text.replace(",", "").replace("%", "").replace("(", "-").replace(")", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if math.isnan(value):
        return None
    return value / 100 if is_percent else value


def validate_parsed(parsed: ParsedCSV) -> None:
    if parsed.cumulative.empty:
        parsed.warnings.append("缺少累計區段或沒有可辨識的累計資料。")
    if parsed.quarterly.empty:
        parsed.warnings.append("缺少單季區段或沒有可辨識的單季資料。")
    if not parsed.periods:
        parsed.warnings.append("找不到有效季度欄位，季度格式需為 YYYYQ1 到 YYYYQ4。")
    if parsed.valid_value_count == 0:
        parsed.warnings.append("沒有找到任何有效財務數值。")


def available_periods(parsed: ParsedCSV) -> list[str]:
    frames = [frame for frame in [parsed.quarterly, parsed.cumulative] if not frame.empty]
    if not frames:
        return []
    df = pd.concat(frames, ignore_index=True)
    valid = df[df["value"].notna()]
    return sorted(valid["period"].dropna().unique().tolist(), key=period_sort_key)


def preview_frame(parsed: ParsedCSV, scope: str, latest_n: int = 4) -> pd.DataFrame:
    df = parsed.quarterly if scope == "quarterly" else parsed.cumulative
    if df.empty:
        return df
    periods = sorted(df["period"].unique().tolist(), key=period_sort_key)[-latest_n:]
    filtered = df[df["period"].isin(periods)]
    pivot = filtered.pivot_table(index=["metric_code", "metric_label"], columns="period", values="value", aggfunc="last").reset_index()
    return pivot
