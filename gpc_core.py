"""Core data and workbook helpers for the Graded Pairwise Comparison app.

The Streamlit UI imports this module so that workbook validation, randomization,
score mapping, and export can be tested independently of a running app.
"""

from __future__ import annotations

from copy import copy
from hashlib import sha256
from io import BytesIO
import json
import random
from typing import Any, Iterable

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import PatternFill


SCORE_HEADER = "T2–T1"
CANONICAL_COLUMNS = ["ID", "Source", "Translation 1", "Translation 2", SCORE_HEADER]

LIGHT_GREEN = "C6EFCE"
STRONG_GREEN = "A9D18E"
PEACH = "FCE4D6"


def _canonical_header(value: Any) -> str:
    """Normalize common variants of the five required headers."""

    text = "" if value is None else str(value).strip()
    compact = text.lower().replace(" ", "")
    aliases = {
        "id": "ID",
        "source": "Source",
        "translation1": "Translation 1",
        "translation2": "Translation 2",
        "t2–t1": SCORE_HEADER,
        "t2-t1": SCORE_HEADER,
        "t2−t1": SCORE_HEADER,
        "t2-t1score": SCORE_HEADER,
    }
    return aliases.get(compact, text)


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == ""


def _as_score(value: Any) -> int | None:
    if _empty(value):
        return None
    try:
        number = int(float(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Score {value!r} is not an integer.") from exc
    return number


def _id_key(value: Any) -> str:
    """Use the same stable key for integer IDs read by pandas and openpyxl."""

    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def validate_points(points: int) -> int:
    points = int(points)
    if points < 3 or points > 9 or points % 2 == 0:
        raise ValueError("The number of fixed points must be an odd integer from 3 through 9.")
    return points


def score_values(points: int = 5) -> list[int]:
    points = validate_points(points)
    half = points // 2
    return list(range(-half, half + 1))


def default_descriptions(points: int = 5) -> dict[int, str]:
    values = score_values(points)
    descriptions: dict[int, str] = {}
    for value in values:
        if value == 0:
            descriptions[value] = "same or identical"
        elif value == -max(values):
            descriptions[value] = "much better: left"
        elif value == max(values):
            descriptions[value] = "much better: right"
        elif value < 0:
            descriptions[value] = "better: left"
        else:
            descriptions[value] = "better: right"
    return descriptions


def load_records(workbook_bytes: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """Load the first worksheet and return records plus the normalized headers."""

    try:
        frame = pd.read_excel(BytesIO(workbook_bytes), sheet_name=0, dtype=object)
    except Exception as exc:  # pragma: no cover - pandas gives engine-specific errors
        raise ValueError(f"The uploaded file could not be read as an Excel workbook: {exc}") from exc

    normalized = [_canonical_header(column) for column in frame.columns]
    frame.columns = normalized
    missing = [column for column in CANONICAL_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError("Missing required column(s): " + ", ".join(missing))

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row_number, row in frame.iterrows():
        raw_id = row["ID"]
        if _empty(raw_id):
            raise ValueError(f"Row {row_number + 2} has an empty ID.")
        record_id = _id_key(raw_id)
        if record_id in seen_ids:
            raise ValueError(f"The ID {record_id!r} occurs more than once.")
        seen_ids.add(record_id)
        source = "" if _empty(row["Source"]) else str(row["Source"])
        t1 = "" if _empty(row["Translation 1"]) else str(row["Translation 1"])
        t2 = "" if _empty(row["Translation 2"]) else str(row["Translation 2"])
        if not source or not t1 or not t2:
            raise ValueError(f"Row {row_number + 2} (ID {record_id}) must have Source, Translation 1, and Translation 2.")
        score = _as_score(row[SCORE_HEADER])
        records.append(
            {
                "id": record_id,
                "id_value": raw_id,
                "source": source,
                "t1": t1,
                "t2": t2,
                "input_score": score,
            }
        )

    if not records:
        raise ValueError("The workbook contains no data rows.")
    return records, normalized


def workbook_fingerprint(workbook_bytes: bytes) -> str:
    return sha256(workbook_bytes).hexdigest()


def build_display_orders(records: Iterable[dict[str, Any]], seed: str) -> dict[str, bool]:
    """Return ID -> left_is_t1. The decision is stable for a session and per segment."""

    orders: dict[str, bool] = {}
    for record in records:
        randomizer = random.Random(f"{seed}:{record['id']}")
        orders[record["id"]] = bool(randomizer.getrandbits(1))
    return orders


def display_score_from_output(output_score: int | None, left_is_t1: bool) -> int:
    if output_score is None:
        return 0
    return int(output_score) if left_is_t1 else -int(output_score)


def output_score_from_display(display_score: int, left_is_t1: bool) -> int:
    return int(display_score) if left_is_t1 else -int(display_score)


def make_progress_payload(
    fingerprint: str,
    scores: dict[str, int | None],
    display_orders: dict[str, bool],
    points: int,
    descriptions: dict[int, str],
) -> bytes:
    payload = {
        "format": 1,
        "fingerprint": fingerprint,
        "scores": scores,
        "display_orders": display_orders,
        "points": points,
        "descriptions": {str(key): value for key, value in descriptions.items()},
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def read_progress_payload(progress_bytes: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(progress_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("The progress file is not valid UTF-8 JSON.") from exc
    if payload.get("format") != 1 or not isinstance(payload.get("scores"), dict):
        raise ValueError("This progress file is not a supported GPC progress file.")
    payload["scores"] = {str(key): (_as_score(value) if value is not None else None) for key, value in payload["scores"].items()}
    payload["display_orders"] = {str(key): bool(value) for key, value in payload.get("display_orders", {}).items()}
    return payload


def _find_source_columns(ws) -> dict[str, int]:
    columns: dict[str, int] = {}
    for index, cell in enumerate(ws[1], start=1):
        columns[_canonical_header(cell.value)] = index
    missing = [column for column in CANONICAL_COLUMNS if column not in columns]
    if missing:
        raise ValueError("The uploaded workbook is missing required column(s): " + ", ".join(missing))
    return columns


def make_output_xlsx(workbook_bytes: bytes, records: list[dict[str, Any]], scores: dict[str, int | None]) -> bytes:
    """Fill the original workbook in genuine T1/T2 order and color the result cells."""

    try:
        workbook = load_workbook(BytesIO(workbook_bytes))
    except Exception as exc:  # pragma: no cover
        raise ValueError(f"The uploaded file could not be opened for output: {exc}") from exc
    worksheet = workbook.active
    columns = _find_source_columns(worksheet)
    score_column = columns[SCORE_HEADER]
    translation_1_column = columns["Translation 1"]
    translation_2_column = columns["Translation 2"]
    record_by_id = {record["id"]: record for record in records}

    for row_number in range(2, worksheet.max_row + 1):
        raw_id = worksheet.cell(row_number, columns["ID"]).value
        if _empty(raw_id):
            continue
        record_id = _id_key(raw_id)
        record = record_by_id.get(record_id)
        if record is None:
            continue
        score = scores.get(record_id)
        worksheet.cell(row_number, score_column).value = score
        # Clear prior GPC fills in the two translation cells without changing other workbook styles.
        for column in (translation_1_column, translation_2_column):
            cell = worksheet.cell(row_number, column)
            if cell.fill.fgColor.type == "rgb" and str(cell.fill.fgColor.rgb)[-6:] in {LIGHT_GREEN, STRONG_GREEN, PEACH}:
                cell.fill = PatternFill(fill_type=None)
            if score is None:
                continue
            if score == 0:
                cell.fill = PatternFill(fill_type="solid", fgColor=PEACH)
            elif (score < 0 and column == translation_1_column) or (score > 0 and column == translation_2_column):
                cell.fill = PatternFill(fill_type="solid", fgColor=STRONG_GREEN if abs(score) > 1 else LIGHT_GREEN)

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
