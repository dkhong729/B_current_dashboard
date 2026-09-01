from __future__ import annotations

import json
import math
import urllib.request
from datetime import date, datetime
from typing import Any


USER_AGENT = "BCurrentCapitalMarketRadar/0.1 (+https://github.com/dkhong729/B_current_dashboard)"


def fetch_json(url: str, timeout: int = 15) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json,text/plain,*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read()
    return json.loads(raw.decode("utf-8-sig"))


def clean_text(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.strip().replace("\u3000", " ")


def parse_number(value: Any) -> float | None:
    text = clean_text(value).replace(",", "")
    if not text or text in {"-", "--", "N/A", "NA"}:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return None if math.isnan(number) else number


def parse_percent(value: Any) -> float | None:
    text = clean_text(value)
    if not text or text in {"-", "--", "N/A", "NA"}:
        return None
    text = text.rstrip("%")
    number = parse_number(text)
    return None if number is None else number / 100


def roc_to_gregorian(value: Any) -> str | None:
    text = clean_text(value)
    if not text or text in {"-", "--"}:
        return None
    for sep in ["/", "-", "."]:
        if sep in text:
            parts = text.split(sep)
            if len(parts) == 3 and all(part.isdigit() for part in parts):
                year = int(parts[0])
                if year < 1911:
                    year += 1911
                return f"{year:04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"
    compact = "".join(ch for ch in text if ch.isdigit())
    if len(compact) == 7:
        return f"{int(compact[:3]) + 1911:04d}-{int(compact[3:5]):02d}-{int(compact[5:7]):02d}"
    if len(compact) == 8:
        return f"{int(compact[:4]):04d}-{int(compact[4:6]):02d}-{int(compact[6:8]):02d}"
    return None


def parse_date(value: Any) -> date | None:
    normalized = roc_to_gregorian(value)
    if normalized is None:
        return None
    try:
        return datetime.strptime(normalized, "%Y-%m-%d").date()
    except ValueError:
        return None


def iso_today() -> str:
    return date.today().isoformat()

