"""Clean messy feedback before it is stored or sent to an LLM.

Pure functions, no database and no network, so they are cheap to test.
Uses only the standard library and python-dateutil (already a dependency).

What it does, in order:
1. Decode bytes (UTF-8, UTF-8 with BOM, then Windows-1252 as a fallback).
2. Detect the delimiter (comma, semicolon, tab, pipe).
3. Find the feedback text, date and source columns by name, else by shape.
4. Normalise text: strip HTML, entities, control and zero-width characters,
   collapse whitespace, cap the length.
5. Redact personal data (emails, phone numbers, card-like numbers) so it is
   never stored or sent to Groq or Hindsight.
6. Drop empty rows and junk ("n/a", "test", "-", rows without real words).
7. Drop duplicates (case, punctuation and spacing ignored).
8. Parse dates, choosing day-first or month-first from the whole column.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from dateutil import parser as date_parser

MAX_TEXT_CHARS = 2000
MIN_LETTERS = 8

TEXT_COLUMNS = (
    "feedback",
    "feedback_text",
    "text",
    "comment",
    "comments",
    "review",
    "message",
    "body",
    "content",
    "response",
    "description",
    "note",
    "notes",
)
DATE_COLUMNS = (
    "date",
    "created_at",
    "created",
    "timestamp",
    "submitted_at",
    "submitted",
    "received_at",
    "time",
    "datetime",
    "feedback_date",
)
SOURCE_COLUMNS = ("source", "channel", "platform", "origin")

JUNK = {
    "n/a",
    "na",
    "none",
    "null",
    "nil",
    "test",
    "testing",
    "asdf",
    "-",
    "--",
    "...",
    "nothing",
    "no comment",
    "no comments",
    "ok",
    "okay",
    "nan",
}

_TAG = re.compile(r"<[^>]{0,200}>")
_INVISIBLE = re.compile(r"[\u0000-\u0008\u000b-\u001f\u007f​-‏⁠﻿]")
_SPACE = re.compile(r"\s+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")
_LETTER = re.compile(r"[^\W\d_]", re.UNICODE)
_DEDUPE_STRIP = re.compile(r"[^\w\s]", re.UNICODE)


class CsvError(ValueError):
    """The file cannot be used at all. The message is safe to show the user."""


@dataclass
class CleanRow:
    text: str
    text_hash: str
    received_at: datetime | None
    source: str | None
    pii_redacted: bool


@dataclass
class CleanReport:
    rows: list[CleanRow] = field(default_factory=list)
    rows_total: int = 0
    rows_empty: int = 0
    rows_junk: int = 0
    rows_duplicate: int = 0
    rows_bad_date: int = 0
    rows_pii_redacted: int = 0
    text_column: str | None = None
    date_column: str | None = None
    warnings: list[str] = field(default_factory=list)


def normalise_text(raw: str) -> str:
    text = html.unescape(_TAG.sub(" ", raw or ""))
    text = _INVISIBLE.sub("", text)
    text = _SPACE.sub(" ", text).strip()
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS].rsplit(" ", 1)[0] + " …"
    return text


def redact_pii(text: str) -> tuple[str, bool]:
    out = _EMAIL.sub("[email]", text)
    out = _CARD.sub("[number]", out)
    out = _PHONE.sub("[phone]", out)
    return out, out != text


def is_junk(text: str) -> bool:
    if text.lower().strip(" .!?") in JUNK:
        return True
    return len(_LETTER.findall(text)) < MIN_LETTERS


def text_hash(text: str) -> str:
    key = _SPACE.sub(" ", _DEDUPE_STRIP.sub(" ", text.lower())).strip()
    return hashlib.sha256(key.encode()).hexdigest()


def clean_single(text: str) -> tuple[CleanRow | None, str | None]:
    """Clean one manually entered item. Returns (row, reason_if_rejected)."""
    norm = normalise_text(text)
    if not norm:
        return None, "Feedback is empty."
    if is_junk(norm):
        return None, "Feedback is too short or has no real words."
    norm, redacted = redact_pii(norm)
    return CleanRow(norm, text_hash(norm), None, None, redacted), None


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (h or "").strip().lower()).strip("_")


def _pick(headers: list[str], wanted: tuple[str, ...]) -> int | None:
    for name in wanted:
        if name in headers:
            return headers.index(name)
    for i, h in enumerate(headers):  # e.g. "customer_feedback", "review_text"
        if any(name in h for name in wanted if len(name) > 3):
            return i
    return None


def _date_style(values: list[str]) -> bool:
    """True if the column is day-first (13/02/2026), False if month-first."""
    day_first = month_first = 0
    for v in values:
        m = re.match(r"\s*(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}", v)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            day_first += a > 12
            month_first += b > 12
    return day_first >= month_first


_ISO = re.compile(r"\s*\d{4}-\d{1,2}-\d{1,2}")


def _parse_date(value: str, dayfirst: bool) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        if _ISO.match(value):  # 2026-02-11: always year-month-day
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            dt = date_parser.parse(value, dayfirst=dayfirst)
    except (ValueError, OverflowError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    if dt > datetime.now(UTC):
        return None
    return dt


def clean_csv(data: bytes, max_rows: int) -> CleanReport:
    text = _decode(data)
    if not text.strip():
        raise CsvError("The file is empty.")
    # The header line is the most reliable place to spot the delimiter,
    # because feedback text itself often contains commas.
    header_line = next((ln for ln in text.splitlines() if ln.strip()), "")
    counts = {d: header_line.count(d) for d in ",;\t|"}
    delimiter = max(counts, key=counts.__getitem__)
    if counts[delimiter] == 0:
        delimiter = ","  # single-column file
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise CsvError("The file needs a header row and at least one feedback row.")

    raw_headers = rows[0]
    headers = [_norm_header(h) for h in raw_headers]
    body = rows[1:]
    report = CleanReport()
    if len(body) > max_rows:
        report.warnings.append(
            f"Only the first {max_rows} of {len(body)} rows were processed."
        )
        body = body[:max_rows]

    t_idx = _pick(headers, TEXT_COLUMNS)
    if t_idx is None:
        # No known name: use the column with the longest average text.
        widths = [0] * len(headers)
        for r in body[:200]:
            for i, c in enumerate(r[: len(headers)]):
                widths[i] += len(c)
        t_idx = max(range(len(headers)), key=widths.__getitem__)
        report.warnings.append(
            f"No column named like 'feedback' or 'comment'; used "
            f"'{raw_headers[t_idx]}' because it has the longest text."
        )
    d_idx = _pick(headers, DATE_COLUMNS)
    s_idx = _pick(headers, SOURCE_COLUMNS)
    if d_idx == t_idx:
        d_idx = None
    report.text_column = raw_headers[t_idx]
    report.date_column = raw_headers[d_idx] if d_idx is not None else None
    if d_idx is None:
        report.warnings.append("No date column found; upload time is used as the date.")

    def cell(r: list[str], i: int | None) -> str:
        return r[i] if i is not None and i < len(r) else ""

    dayfirst = (
        _date_style([cell(r, d_idx) for r in body]) if d_idx is not None else True
    )
    seen: set[str] = set()
    for r in body:
        report.rows_total += 1
        norm = normalise_text(cell(r, t_idx))
        if not norm:
            report.rows_empty += 1
            continue
        if is_junk(norm):
            report.rows_junk += 1
            continue
        norm, redacted = redact_pii(norm)
        h = text_hash(norm)
        if h in seen:
            report.rows_duplicate += 1
            continue
        seen.add(h)
        received = None
        if d_idx is not None:
            received = _parse_date(cell(r, d_idx), dayfirst)
            if received is None:
                report.rows_bad_date += 1
        source = normalise_text(cell(r, s_idx))[:100] or None
        report.rows_pii_redacted += redacted
        report.rows.append(CleanRow(norm, h, received, source, redacted))

    if report.rows_bad_date:
        report.warnings.append(
            f"{report.rows_bad_date} rows had a missing or unreadable date; "
            "upload time was used for them."
        )
    if report.rows_pii_redacted:
        report.warnings.append(
            f"Removed emails or phone numbers from {report.rows_pii_redacted} rows."
        )
    return report
