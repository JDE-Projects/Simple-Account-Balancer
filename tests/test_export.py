"""CSV export: user-typed text can never run as a spreadsheet formula."""
import csv
import datetime

import pytest

import app.services.export as sab
from app import platform_win
from test_rollback import _make_api


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1", '=HYPERLINK("x")'])
def test_csv_safe_text_prefixes_formula_leaders(text):
    assert sab.csv_safe_text(text) == "'" + text


@pytest.mark.parametrize("text", ["Groceries", "1+1", " =1", "a=b", "", "'quoted", "Café"])
def test_csv_safe_text_leaves_plain_text_alone(text):
    assert sab.csv_safe_text(text) == text


def test_csv_safe_text_none_is_empty():
    assert sab.csv_safe_text(None) == ""


def _row(payee="Store", category="Food", notes="", amount_cents=-500, balance_cents=-500, date="2024-01-02"):
    return {
        "date": date,
        "payee": payee,
        "category": category,
        "notes": notes,
        "amount_cents": amount_cents,
        "balance_cents": balance_cents,
    }


def test_export_rows_header_is_first_line():
    rows = sab.csv_export_rows([_row()])
    assert rows[0] == ["Date", "Payee / Description", "Category", "Notes", "Withdraw", "Deposit", "Balance"]


def test_csv_export_rows_guards_every_user_text_field():
    rows = sab.csv_export_rows([_row(payee="=cmd", category="+cat", notes="@note")])
    assert rows[1][1:4] == ["'=cmd", "'+cat", "'@note"]


def test_csv_export_rows_guards_transaction_date():
    rows = sab.csv_export_rows([_row(date='=HYPERLINK("x")')])
    assert rows[1][0] == "'=HYPERLINK(\"x\")"


def test_csv_export_rows_keeps_dates_and_amounts_plain():
    rows = sab.csv_export_rows([
        _row(amount_cents=-500, balance_cents=-500), _row(amount_cents=1250, balance_cents=750),
    ])
    assert rows[1][0] == "2024-01-02"
    assert rows[1][4:] == ["5.00", "", "-5.00"]
    assert rows[2][4:] == ["", "12.50", "7.50"]


def test_export_csv_writes_guarded_file(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)
    api._conn.execute("UPDATE accounts SET name='-Checking' WHERE id=1")
    api._conn.execute(
        "INSERT INTO transactions "
        "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
        "VALUES (1, '2024-01-02', '=HYPERLINK(\"http://x\")', '+Food', '@x', -500, 0, 0, 1, '2024-01-01')"
    )
    api._conn.commit()
    out_path = tmp_path / "export"

    class Window:
        def create_file_dialog(self, *_args, **_kwargs):
            return (str(out_path),)

    api.set_window(Window())
    result = api.export_csv(1, "", "")
    assert result["ok"] is True and result["count"] == 1

    with open(result["path"], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["Date", "Payee / Description", "Category", "Notes", "Withdraw", "Deposit", "Balance"]
    assert rows[1] == ["2024-01-02", "'=HYPERLINK(\"http://x\")", "'+Food", "'@x", "5.00", "", "-5.00"]


def test_calendar_preset_this_month():
    assert sab.calendar_preset_range("ThisMonth", datetime.date(2026, 3, 15)) == ("2026-03-01", "2026-03-15")


def test_calendar_preset_last_month():
    assert sab.calendar_preset_range("LastMonth", datetime.date(2026, 3, 15)) == ("2026-02-01", "2026-02-28")


def test_calendar_preset_last_month_in_january():
    assert sab.calendar_preset_range("LastMonth", datetime.date(2026, 1, 10)) == ("2025-12-01", "2025-12-31")


def test_calendar_preset_last_month_leap_february():
    assert sab.calendar_preset_range("LastMonth", datetime.date(2024, 3, 5)) == ("2024-02-01", "2024-02-29")


def test_calendar_preset_this_year():
    assert sab.calendar_preset_range("ThisYear", datetime.date(2026, 3, 15)) == ("2026-01-01", "2026-03-15")


def test_calendar_preset_last_year():
    assert sab.calendar_preset_range("LastYear", datetime.date(2026, 3, 15)) == ("2025-01-01", "2025-12-31")


def test_calendar_preset_unknown_token_raises():
    with pytest.raises(ValueError):
        sab.calendar_preset_range("Last30Days", datetime.date(2026, 3, 15))


def test_describe_range_same_year():
    assert sab.describe_export_range("2026-11-01", "2026-11-30", 14) == (
        "November 1 to November 30, 2026", "14 transactions"
    )


def test_describe_range_across_years():
    assert sab.describe_export_range("2025-12-01", "2026-01-31", 2) == (
        "December 1, 2025 to January 31, 2026", "2 transactions"
    )


def test_describe_range_single_day():
    assert sab.describe_export_range("2026-11-30", "2026-11-30", 1) == (
        "November 30, 2026", "1 transaction"
    )


def test_describe_range_from_only():
    assert sab.describe_export_range("2026-11-09", "", 3) == (
        "November 9, 2026 onward", "3 transactions"
    )


def test_describe_range_to_only():
    assert sab.describe_export_range("", "2026-11-30", 3) == (
        "Through November 30, 2026", "3 transactions"
    )


def test_describe_range_all_dates_empty():
    assert sab.describe_export_range("", "", 0) == (
        "All dates", "No transactions in this range"
    )


def _freeze_export_today(monkeypatch, iso_date):
    real_date = datetime.date

    class FrozenDate(real_date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(iso_date)

    monkeypatch.setattr(sab.datetime, "date", FrozenDate)


def test_export_snapshot_last_month_filters_rows(tmp_path, monkeypatch):
    _freeze_export_today(monkeypatch, "2026-01-10")
    api, _, _ = _make_api(tmp_path, monkeypatch)
    api._conn.executemany(
        "INSERT INTO transactions "
        "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
        "VALUES (1, ?, ?, '', '', 100, 0, 0, ?, '2025-01-01')",
        [(date, date, index) for index, date in enumerate(("2025-11-30", "2025-12-01", "2025-12-31", "2026-01-01"), 1)],
    )
    api._conn.commit()
    snapshot = api._export_csv_snapshot(1, "", "", "LastMonth")
    assert sorted(row["date"] for row in snapshot["rows"]) == ["2025-12-01", "2025-12-31"]


def test_export_filename_custom_range_uses_dates(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)
    snapshot = api._export_csv_snapshot(1, "2026-11-01", "2026-11-30", "CustomRange")
    assert "_Export_2026-11-01_to_2026-11-30_" in snapshot["default_name"]


def test_export_filename_preset_token(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)
    snapshot = api._export_csv_snapshot(1, "", "", "LastMonth")
    assert "_Export_LastMonth_" in snapshot["default_name"]


def test_export_filename_unknown_label_falls_back(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)
    snapshot = api._export_csv_snapshot(1, "", "", "Bogus")
    assert "_Export_AllHistory_" in snapshot["default_name"]


def test_export_csv_last_month_writes_header_then_month_rows(tmp_path, monkeypatch):
    _freeze_export_today(monkeypatch, "2026-12-08")
    api, _, _ = _make_api(tmp_path, monkeypatch)
    api._conn.executemany(
        "INSERT INTO transactions "
        "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
        "VALUES (1, ?, ?, '', '', -100, 0, 0, ?, '2024-01-01')",
        [(date, date, index) for index, date in enumerate(("2026-10-31", "2026-11-01", "2026-11-30", "2026-12-01"), 1)],
    )
    api._conn.commit()
    out_path = tmp_path / "last-month"

    class Window:
        def create_file_dialog(self, *_args, **_kwargs):
            return (str(out_path),)

    api.set_window(Window())
    result = api.export_csv(1, None, None, "LastMonth")
    assert result["ok"] is True and result["count"] == 2

    with open(result["path"], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["Date", "Payee / Description", "Category", "Notes", "Withdraw", "Deposit", "Balance"]
    assert sorted(row[0] for row in rows[1:]) == ["2026-11-01", "2026-11-30"]


def test_export_range_preview_last_month(tmp_path, monkeypatch):
    _freeze_export_today(monkeypatch, "2026-12-08")
    api, _, _ = _make_api(tmp_path, monkeypatch)
    api._conn.executemany(
        "INSERT INTO transactions "
        "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
        "VALUES (1, ?, ?, '', '', 100, 0, 0, ?, '2024-01-01')",
        [(date, date, index) for index, date in enumerate(("2026-10-31", "2026-11-01", "2026-11-30", "2026-12-01"), 1)],
    )
    api._conn.commit()

    result = api.export_range_preview(1, None, None, "LastMonth")

    assert result == {
        "ok": True,
        "range_text": "November 1 to November 30, 2026",
        "count_text": "2 transactions",
        "count": 2,
    }


def test_export_range_preview_reports_failure(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)

    def snapshot_fails(*_args):
        raise RuntimeError("snapshot failed")

    monkeypatch.setattr(api, "_export_csv_snapshot", snapshot_fails)

    assert api.export_range_preview(1, None, None, "AllHistory") == {
        "ok": False,
        "error": "Couldn't count the transactions in this range.",
    }


def test_clipboard_text_header_first():
    first_line = sab.clipboard_text([_row()]).split("\r\n")[0]
    assert first_line.split("\t") == sab.csv_export_rows([])[0]


def test_clipboard_text_rows_match_csv_rows():
    rows = [_row(), _row(payee="Deposit", amount_cents=1250, balance_cents=750)]
    copied_rows = [line.split("\t") for line in sab.clipboard_text(rows).split("\r\n")[:-1]]
    assert copied_rows == sab.csv_export_rows(rows)


def test_clipboard_text_guards_formulas():
    copied = sab.clipboard_text([_row(payee="=1+1", category="+x", notes="@SUM(A1)")])
    assert [cell.startswith("'") for cell in copied.split("\r\n")[1].split("\t")[1:4]] == [True, True, True]


def test_clipboard_text_flattens_tabs_and_newlines():
    copied = sab.clipboard_text([_row(payee="a\tb", notes="line1\r\nline2\nline3")])
    lines = copied.split("\r\n")[:-1]
    assert len(lines) == 2
    assert all(len(line.split("\t")) == 7 for line in lines)
    assert lines[1].split("\t")[1:4] == ["a b", "Food", "line1 line2 line3"]


def test_clipboard_text_guard_survives_flattening():
    copied = sab.clipboard_text([_row(payee="\t=1")])
    assert copied.split("\r\n")[1].split("\t")[1] == "' =1"


def test_clipboard_text_ends_with_crlf():
    assert sab.clipboard_text([_row()]).endswith("\r\n")


def test_copy_export_sends_text_to_clipboard(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)
    api._conn.execute(
        "INSERT INTO transactions "
        "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
        "VALUES (1, '2024-01-02', 'Store', 'Food', '', -500, 0, 0, 1, '2024-01-01')"
    )
    api._conn.commit()
    copied, logs = [], []
    monkeypatch.setattr(sab.platform_win, "set_private_clipboard_text", copied.append)
    monkeypatch.setattr(api, "_log", logs.append)

    assert api.copy_export(1, "", "") == {"ok": True, "count": 1}
    snapshot = api._export_csv_snapshot(1, "", "", "")
    assert copied == [sab.clipboard_text(snapshot["rows"])]
    assert logs == ["Copied 1 transactions to the clipboard"]


def test_copy_export_last_month_range(tmp_path, monkeypatch):
    _freeze_export_today(monkeypatch, "2026-01-10")
    api, _, _ = _make_api(tmp_path, monkeypatch)
    api._conn.executemany(
        "INSERT INTO transactions "
        "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
        "VALUES (1, ?, ?, '', '', 100, 0, 0, ?, '2025-01-01')",
        [(date, date, index) for index, date in enumerate(("2025-11-30", "2025-12-01", "2025-12-31", "2026-01-01"), 1)],
    )
    api._conn.commit()
    copied = []
    monkeypatch.setattr(sab.platform_win, "set_private_clipboard_text", copied.append)

    assert api.copy_export(1, "", "", "LastMonth") == {"ok": True, "count": 2}
    assert [line.split("\t")[0] for line in copied[0].split("\r\n")[1:-1]] == ["2025-12-01", "2025-12-31"]


def test_copy_export_reports_failure(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)
    logs = []

    def fail(_text):
        raise OSError("boom")

    monkeypatch.setattr(sab.platform_win, "set_private_clipboard_text", fail)
    monkeypatch.setattr(api, "_log", logs.append)

    assert api.copy_export(1, "", "") == {"ok": False, "error": "Couldn't copy to the clipboard."}
    assert any(line.startswith("copy_export failed") for line in logs)


def test_copy_export_no_account(tmp_path, monkeypatch):
    api, _, _ = _make_api(tmp_path, monkeypatch)
    copied = []
    monkeypatch.setattr(sab.platform_win, "set_private_clipboard_text", copied.append)

    assert api.copy_export(999, "", "") == {"ok": False, "error": "No account exists yet."}
    assert copied == []


def test_clipboard_payloads_include_text_and_privacy_markers():
    payloads = platform_win._clipboard_payloads("hello")
    assert payloads == [
        (13, b"h\x00e\x00l\x00l\x00o\x00\x00\x00"),
        ("ExcludeClipboardContentFromMonitorProcessing", b"\x00\x00\x00\x00"),
        ("CanIncludeInClipboardHistory", b"\x00\x00\x00\x00"),
        ("CanUploadToCloudClipboard", b"\x00\x00\x00\x00"),
    ]
