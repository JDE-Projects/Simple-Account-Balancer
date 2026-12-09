"""Read-only per-account spending summary operations."""

import datetime

from app import utils



_PERIOD_MONTHS = {"last_month": 1, "last_3_months": 3, "last_6_months": 6}
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _ascii_lower(value):
    return value.translate(_ASCII_LOWER)


def _month_start(day, months_back):
    month_number = day.year * 12 + day.month - 1 - months_back
    return datetime.date(month_number // 12, month_number % 12 + 1, 1)


def _round_divide_six(value):
    if value >= 0:
        return (value + 3) // 6
    return -((-value + 3) // 6)


def _sort_key(entry):
    return (-entry["amount_cents"], _ascii_lower(entry["name"]), entry["name"], entry["key"])


def _member_payload(entry):
    return {
        name: entry[name]
        for name in (
            "key", "name", "kind", "amount_cents", "percent_tenths", "monthly_cents",
            "monthly_average_cents",
        )
    }


def get_summary(api, account_id=None, period=None, today=None):
    """Return one account's withdrawal categories and period totals without changing the database."""
    try:
        period_key = period or "last_month"
        if period_key not in _PERIOD_MONTHS:
            return {"ok": False, "error": "Choose a period."}

        account = api._get_account(account_id)
        if account is None:
            return {"ok": False, "error": "No account exists yet."}

        today = today or datetime.date.today()
        current_month = datetime.date(today.year, today.month, 1)
        from_day = _month_start(current_month, _PERIOD_MONTHS[period_key])
        to_day = current_month - datetime.timedelta(days=1)
        monthly_start = _month_start(current_month, 6)
        months = [_month_start(monthly_start, -index).strftime("%Y-%m") for index in range(6)]
        month_indexes = {month: index for index, month in enumerate(months)}

        category_rows = api._conn.execute("SELECT name FROM categories").fetchall()
        category_names = {_ascii_lower(row["name"]): row["name"] for row in category_rows}
        rows = api._conn.execute(
            "SELECT date, category, amount_cents FROM transactions "
            "WHERE account_id=? AND date>=? AND date<=? AND date<=?",
            [account["id"], monthly_start.isoformat(), to_day.isoformat(), today.isoformat()],
        ).fetchall()

        entries = {}
        total_deposits = 0
        total_withdrawals = 0
        for row in rows:
            amount = row["amount_cents"]
            if amount >= 0:
                if row["date"] >= from_day.isoformat():
                    total_deposits += amount
                continue

            raw_name = row["category"]
            if not raw_name.strip():
                key, name, kind = "uncategorized", "Uncategorized", "uncategorized"
            else:
                folded = _ascii_lower(raw_name)
                listed_name = category_names.get(folded)
                key = f"cat:{folded}"
                if listed_name is None:
                    name, kind = f"{raw_name} (removed)", "removed"
                else:
                    name, kind = listed_name, "category"
            entry = entries.get(key)
            if entry is None:
                entry = {
                    "key": key, "name": name, "kind": kind, "amount_cents": 0,
                    "percent_tenths": 0, "monthly_cents": [0] * 6,
                }
                entries[key] = entry
            elif kind == "removed" and raw_name < entry["name"][:-10]:
                entry["name"] = f"{raw_name} (removed)"

            month_index = month_indexes[row["date"][:7]]
            spent = -amount
            entry["monthly_cents"][month_index] += spent
            if row["date"] >= from_day.isoformat():
                entry["amount_cents"] += spent
                total_withdrawals += spent

        flat_entries = []
        for entry in entries.values():
            entry["monthly_average_cents"] = _round_divide_six(sum(entry["monthly_cents"]))
            if entry["amount_cents"]:
                flat_entries.append(entry)
        flat_entries.sort(key=_sort_key)

        money_out = total_withdrawals
        money_in = total_deposits
        if money_out:
            remainders = []
            assigned = 0
            for index, entry in enumerate(flat_entries):
                scaled = entry["amount_cents"] * 1000
                entry["percent_tenths"] = scaled // money_out
                assigned += entry["percent_tenths"]
                remainders.append((scaled % money_out, index))
            for _, index in sorted(remainders, key=lambda item: (-item[0], item[1]))[:1000 - assigned]:
                flat_entries[index]["percent_tenths"] += 1

        slices = flat_entries[:6]
        if len(flat_entries) >= 7:
            members = flat_entries[6:]
            other = {
                "key": "other", "name": "Other", "kind": "other",
                "amount_cents": sum(entry["amount_cents"] for entry in members),
                "percent_tenths": sum(entry["percent_tenths"] for entry in members),
                "monthly_cents": [sum(entry["monthly_cents"][index] for entry in members) for index in range(6)],
                "members": [_member_payload(entry) for entry in members],
            }
            other["monthly_average_cents"] = _round_divide_six(sum(other["monthly_cents"]))
            slices.append(other)

        return {
            "ok": True, "period": period_key, "from_date": from_day.isoformat(),
            "to_date": to_day.isoformat(), "months": months, "money_in_cents": money_in,
            "money_out_cents": money_out, "net_cents": money_in - money_out, "slices": slices,
        }
    except Exception as e:
        api._log(f"get_summary failed: {utils.describe_error(e)}")
        return {"ok": False, "error": "Couldn't load the summary."}
