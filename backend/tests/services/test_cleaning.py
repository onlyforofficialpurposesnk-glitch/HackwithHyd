import pytest

from app.services.cleaning import CsvError, clean_csv, clean_single, redact_pii

MESSY = (
    "﻿Customer Feedback;Submitted At;Channel;Email\n"
    "<p>Login takes   forever<br/>on mobile</p>;13/02/2026;app;a@b.com\n"
    "login takes forever on mobile!!;14/02/2026;web;x@y.com\n"
    "n/a;14/02/2026;web;\n"
    ";15/02/2026;web;\n"
    "Call me on +91 98765 43210, export to CSV is broken;not a date;email;\n"
    "Dark mode please, my eyes hurt at night;01/03/2026;app;\n"
).encode()


def test_clean_csv_handles_messy_file() -> None:
    r = clean_csv(MESSY, max_rows=100)
    assert r.text_column == "Customer Feedback"
    assert r.date_column == "Submitted At"
    assert r.rows_total == 6
    assert (r.rows_empty, r.rows_junk, r.rows_duplicate) == (1, 1, 1)
    assert len(r.rows) == 3
    first = r.rows[0]
    assert first.text == "Login takes forever on mobile"
    assert first.received_at is not None and first.received_at.day == 13
    assert first.source == "app"
    phone_row = r.rows[1]
    assert "98765" not in phone_row.text and "[phone]" in phone_row.text
    assert phone_row.received_at is None and r.rows_bad_date == 1


def test_month_first_dates_detected() -> None:
    data = b"comment,date\nCheckout button does nothing,02/13/2026\n"
    row = clean_csv(data, max_rows=10).rows[0]
    assert (row.received_at.month, row.received_at.day) == (2, 13)


def test_unknown_headers_pick_longest_column() -> None:
    data = b"id,col_b\n1,The search results are completely irrelevant\n"
    r = clean_csv(data, max_rows=10)
    assert r.text_column == "col_b" and r.warnings


def test_row_cap_warns() -> None:
    data = (
        "feedback\n" + "\n".join(f"Problem number {i} with sync" for i in range(20))
    ).encode()
    r = clean_csv(data, max_rows=5)
    assert len(r.rows) == 5 and "first 5" in r.warnings[0]


@pytest.mark.parametrize("data", [b"", b"feedback\n", b"   \n\n"])
def test_unusable_files_rejected(data: bytes) -> None:
    with pytest.raises(CsvError):
        clean_csv(data, max_rows=10)


def test_redaction_and_single() -> None:
    text, changed = redact_pii("mail me at bob@corp.io or 4111 1111 1111 1111")
    assert changed and "bob@" not in text and "4111" not in text
    assert clean_single("ok")[0] is None
    row, _ = clean_single("  Upload fails for files over 10MB  ")
    assert row is not None and row.text == "Upload fails for files over 10MB"


def test_normalise_text_entities_and_invisible_chars() -> None:
    from app.services.cleaning import normalise_text

    assert normalise_text("Fast&nbsp;&amp;​  easy\n\tapp") == "Fast & easy app"


def test_iso_dates_never_read_day_first() -> None:
    data = b"feedback,date\nThe login page is slow today,2026-02-11\n"
    row = clean_csv(data, max_rows=10).rows[0]
    assert (row.received_at.month, row.received_at.day) == (2, 11)
