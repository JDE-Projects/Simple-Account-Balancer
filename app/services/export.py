"""CSV export helpers and operations."""

import datetime
import os

import webview

from app import paths, platform_win, utils

# Excel and other spreadsheets treat a cell starting with one of these as a
# formula (tab and carriage return can hide one).
_CSV_FORMULA_LEADERS = ("=", "+", "-", "@", "\t", "\r")


def csv_safe_text(value) -> str:
    """Make user-typed text safe for a CSV cell: text that a spreadsheet would
    run as a formula gets a leading apostrophe so it shows as plain text."""
    text = "" if value is None else str(value)
    if text.startswith(_CSV_FORMULA_LEADERS):
        return "'" + text
    return text


def calendar_preset_range(token, today):
    """Return inclusive ISO dates for a calendar export preset on today."""
    if token == "ThisMonth":
        return today.replace(day=1).isoformat(), today.isoformat()
    if token == "LastMonth":
        first_this_month = today.replace(day=1)
        last_month_end = first_this_month - datetime.timedelta(days=1)
        return last_month_end.replace(day=1).isoformat(), last_month_end.isoformat()
    if token == "ThisYear":
        return today.replace(month=1, day=1).isoformat(), today.isoformat()
    if token == "LastYear":
        last_year = today.year - 1
        return f"{last_year}-01-01", f"{last_year}-12-31"
    raise ValueError(f"Unknown calendar preset: {token}")


def describe_export_range(from_iso, to_iso, count):
    """Return readable date-range and transaction-count text for an export."""
    from_date = datetime.date.fromisoformat(from_iso) if from_iso else None
    to_date = datetime.date.fromisoformat(to_iso) if to_iso else None

    def format_date(date):
        return f"{date.strftime('%B')} {date.day}, {date.year}"

    if from_date and to_date:
        if from_date == to_date:
            range_text = format_date(from_date)
        elif from_date.year == to_date.year:
            range_text = f"{from_date.strftime('%B')} {from_date.day} to {format_date(to_date)}"
        else:
            range_text = f"{format_date(from_date)} to {format_date(to_date)}"
    elif from_date:
        range_text = f"{format_date(from_date)} onward"
    elif to_date:
        range_text = f"Through {format_date(to_date)}"
    else:
        range_text = "All dates"

    if count == 0:
        count_text = "No transactions in this range"
    elif count == 1:
        count_text = "1 transaction"
    else:
        count_text = f"{count} transactions"
    return range_text, count_text


def csv_export_rows(rows) -> list:
    """Build header-first rows for the register CSV export. Transaction date,
    payee, category, and notes pass through csv_safe_text so user text cannot
    become a spreadsheet formula. Amounts stay plain values so spreadsheets
    read them as numbers, including negative balances."""
    out = [["Date", "Payee / Description", "Category", "Notes", "Withdraw", "Deposit", "Balance"]]
    for r in rows:
        withdraw = utils.cents_to_decimal_str(-r["amount_cents"]) if r["amount_cents"] < 0 else ""
        deposit = utils.cents_to_decimal_str(r["amount_cents"]) if r["amount_cents"] > 0 else ""
        balance = utils.cents_to_decimal_str(r["balance_cents"])
        out.append([
            csv_safe_text(r["date"]),
            csv_safe_text(r["payee"]),
            csv_safe_text(r["category"]),
            csv_safe_text(r["notes"]),
            withdraw,
            deposit,
            balance,
        ])
    return out


def clipboard_text(rows) -> str:
    """Build tab-delimited, formula-safe text for pasting an export."""
    def flatten(cell):
        return str(cell).replace("\r\n", " ").replace("\r", " ").replace("\n", " ").replace("\t", " ")

    return "\r\n".join("\t".join(flatten(cell) for cell in row) for row in csv_export_rows(rows)) + "\r\n"


def _export_csv_snapshot(api, account_id, from_date, to_date, range_label):
    account = api._get_account(account_id)
    if account is None:
        return {"ok": False, "error": "No account exists yet."}
    computed = api._rows_with_balance(account)
    from_s = (from_date or "").strip()
    to_s = (to_date or "").strip()
    all_history = not from_s and not to_s
    expected_tokens = (
        "AllHistory",
        "Last7Days",
        "Last14Days",
        "Last30Days",
        "Last90Days",
        "CustomRange",
        "ThisMonth",
        "LastMonth",
        "ThisYear",
        "LastYear",
    )
    token = (range_label or "").strip()
    if token not in expected_tokens:
        token = "AllHistory" if all_history else "CustomRange"
    calendar_tokens = ("ThisMonth", "LastMonth", "ThisYear", "LastYear")
    if token in calendar_tokens:
        from_s, to_s = calendar_preset_range(token, datetime.date.today())
        all_history = False
    rows = computed
    if from_s:
        rows = [r for r in rows if r["date"] >= from_s]
    if to_s:
        rows = [r for r in rows if r["date"] <= to_s]
    range_part = token
    if token == "CustomRange" and from_s and to_s:
        range_part = f"{from_s}_to_{to_s}"
    return {
        "ok": True,
        "account_name": account["name"],
        "rows": rows,
        "from_date": from_s,
        "to_date": to_s,
        "all_history": all_history,
        "default_name": utils.sanitize_filename(
            f"{account['name']}_Export_{range_part}_{datetime.date.today().strftime('%m%d%Y')}.csv"
        ),
    }


def export_csv(api, account_id, from_date, to_date, range_label=""):
    """Export the register to a CSV file via a native save dialog. An
        empty from_date and to_date together mean all history (no default
        range applied here; that default is only for the register views).
        range_label is the preset token the UI picked (e.g. AllHistory,
        Last30Days, CustomRange); it only affects the default filename."""
    try:
        snapshot = api._export_csv_snapshot(account_id, from_date, to_date, range_label)
        if not snapshot["ok"]:
            return snapshot
        rows = snapshot["rows"]
        documents_dir = os.path.join(os.path.expanduser("~"), "Documents")
        start_dir = documents_dir if os.path.isdir(documents_dir) else paths.app_dir()
        result = api._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=start_dir,
            save_filename=snapshot["default_name"],
            file_types=("CSV Files (*.csv)",),
        )
        if not result:
            return {"ok": True, "cancelled": True}
        path = result[0] if isinstance(result, (list, tuple)) else result
        if not path:
            return {"ok": True, "cancelled": True}
        if not path.lower().endswith(".csv"):
            path += ".csv"
        import csv
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(csv_export_rows(rows))
        api._log(f"Exported {len(rows)} transactions to CSV")
        return {"ok": True, "path": path, "count": len(rows)}
    except Exception as e:
        api._log(f"export_csv failed: {utils.describe_error(e)}")
        return {"ok": False, "error": "Couldn't export the CSV file."}


def copy_export(api, account_id, from_date, to_date, range_label=""):
    """Copy the selected register export to the Windows clipboard."""
    try:
        snapshot = api._export_csv_snapshot(account_id, from_date, to_date, range_label)
        if not snapshot["ok"]:
            return snapshot
        rows = snapshot["rows"]
        platform_win.set_private_clipboard_text(clipboard_text(rows))
        api._log(f"Copied {len(rows)} transactions to the clipboard")
        return {"ok": True, "count": len(rows)}
    except Exception as e:
        api._log(f"copy_export failed: {utils.describe_error(e)}")
        return {"ok": False, "error": "Couldn't copy to the clipboard."}


def export_range_preview(api, account_id, from_date, to_date, range_label=""):
    """Return the effective export range and row count without writing a file."""
    try:
        snapshot = api._export_csv_snapshot(account_id, from_date, to_date, range_label)
        if not snapshot["ok"]:
            return snapshot
        count = len(snapshot["rows"])
        range_text, count_text = describe_export_range(
            snapshot["from_date"], snapshot["to_date"], count
        )
        return {"ok": True, "range_text": range_text, "count_text": count_text, "count": count}
    except Exception as e:
        api._log(f"export_range_preview failed: {utils.describe_error(e)}")
        return {"ok": False, "error": "Couldn't count the transactions in this range."}

