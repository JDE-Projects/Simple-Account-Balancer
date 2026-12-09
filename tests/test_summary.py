"""Focused coverage for the read-only Spending Summary service."""

import datetime

from app.api import Api
from app.db import open_db
from app.services import summary



TODAY = datetime.date(2026, 12, 8)


def _api(tmp_path, accounts=1, categories=()):
    conn = open_db(str(tmp_path / "summary.db"))
    conn.execute("DELETE FROM categories")
    conn.executemany("INSERT INTO categories (name) VALUES (?)", [(name,) for name in categories])
    for index in range(accounts):
        conn.execute(
            "INSERT INTO accounts (name, starting_balance_cents, starting_date, created_at) "
            "VALUES (?, 0, '2026-01-01', '2026-01-01')", (f"Account {index + 1}",)
        )
    conn.commit()
    api = Api("test")
    api.set_conn(conn)
    return api


def _add(api, date, category, amount, account_id=1):
    api._conn.execute(
        "INSERT INTO transactions "
        "(account_id, date, payee, category, notes, amount_cents, cleared, created_at) "
        "VALUES (?, ?, 'Test', ?, '', ?, 0, '2026-01-01')",
        (account_id, date, category, amount),
    )


def _summary(api, period="last_month", account_id=1, today=TODAY):
    return summary.get_summary(api, account_id, period, today)


def _close(api):
    api._conn.close()


def test_period_ranges_for_each_key(tmp_path):
    api = _api(tmp_path)
    try:
        expected = {
            "last_month": ("2026-11-01", "2026-11-30"),
            "last_3_months": ("2026-09-01", "2026-11-30"),
            "last_6_months": ("2026-06-01", "2026-11-30"),
        }
        for key, dates in expected.items():
            result = _summary(api, key)
            assert (result["from_date"], result["to_date"]) == dates
            assert result["months"] == ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    finally:
        _close(api)


def test_period_ranges_across_year_change(tmp_path):
    api = _api(tmp_path)
    try:
        day = datetime.date(2027, 1, 15)
        assert (_summary(api, "last_month", today=day)["from_date"], _summary(api, "last_month", today=day)["to_date"]) == ("2026-12-01", "2026-12-31")
        result = _summary(api, "last_3_months", today=day)
        assert (result["from_date"], result["to_date"]) == ("2026-10-01", "2026-12-31")
        assert result["months"] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
        assert (_summary(api, "last_6_months", today=day)["from_date"], _summary(api, "last_6_months", today=day)["to_date"]) == ("2026-07-01", "2026-12-31")
    finally:
        _close(api)


def test_today_on_first_of_month(tmp_path):
    api = _api(tmp_path)
    try:
        result = _summary(api, today=datetime.date(2026, 12, 1))
        assert (result["from_date"], result["to_date"]) == ("2026-11-01", "2026-11-30")
    finally:
        _close(api)


def test_current_month_and_future_rows_ignored(tmp_path):
    api = _api(tmp_path, categories=("Food",))
    try:
        _add(api, "2026-11-15", "Food", -100)
        for day in ("2026-12-05", "2026-12-20", "2027-01-05"):
            _add(api, day, "Food", -900)
        result = _summary(api)
        assert result["money_out_cents"] == 100 and result["slices"][0]["monthly_cents"][-1] == 100
    finally:
        _close(api)


def test_totals_by_category(tmp_path):
    api = _api(tmp_path, categories=("Food", "Gas", "Rent"))
    try:
        for category, amount in (("Food", -200), ("Gas", -300), ("Rent", -100)):
            _add(api, "2026-11-10", category, amount)
        result = _summary(api)
        assert [entry["name"] for entry in result["slices"]] == ["Gas", "Food", "Rent"]
        assert result["money_out_cents"] == 600
    finally:
        _close(api)


def test_monthly_figures_by_category(tmp_path):
    api = _api(tmp_path, categories=("Food",))
    try:
        _add(api, "2026-06-01", "Food", -60)
        _add(api, "2026-08-01", "Food", -120)
        _add(api, "2026-11-01", "Food", -121)
        entry = _summary(api, "last_6_months")["slices"][0]
        assert entry["monthly_cents"] == [60, 0, 120, 0, 0, 121]
        assert entry["monthly_average_cents"] == 50
    finally:
        _close(api)


def test_deposit_does_not_reduce_its_category(tmp_path):
    api = _api(tmp_path, categories=("Groceries",))
    try:
        _add(api, "2026-11-01", "Groceries", -10_000)
        _add(api, "2026-11-02", "Groceries", 2_000)
        result = _summary(api)
        entry = result["slices"][0]
        assert (entry["amount_cents"], result["money_in_cents"], result["net_cents"]) == (10_000, 2_000, -8_000)
    finally:
        _close(api)


def test_income_only_category_counts_as_money_in(tmp_path):
    api = _api(tmp_path, categories=("Paycheck",))
    try:
        _add(api, "2026-11-01", "Paycheck", 7_000)
        result = _summary(api)
        assert result["slices"] == [] and result["money_in_cents"] == 7_000
    finally:
        _close(api)


def test_blank_category_deposit_counts_as_money_in(tmp_path):
    api = _api(tmp_path)
    try:
        _add(api, "2026-11-01", "", 700)
        assert _summary(api)["money_in_cents"] == 700
    finally:
        _close(api)


def test_large_deposit_keeps_category(tmp_path):
    api = _api(tmp_path, categories=("Food",))
    try:
        _add(api, "2026-11-01", "Food", -3_000)
        _add(api, "2026-11-02", "Food", 5_000)
        result = _summary(api)
        entry = result["slices"][0]
        assert (entry["amount_cents"], result["money_in_cents"], result["net_cents"]) == (3_000, 5_000, 2_000)
    finally:
        _close(api)


def test_period_with_money_in_but_no_spending(tmp_path):
    api = _api(tmp_path)
    try:
        _add(api, "2026-11-01", "", 2_000)
        result = _summary(api)
        assert result["ok"] and result["slices"] == [] and (result["money_out_cents"], result["money_in_cents"], result["net_cents"]) == (0, 2_000, 2_000)
    finally:
        _close(api)


def test_case_insensitive_matching_uses_list_spelling(tmp_path):
    api = _api(tmp_path, categories=("Groceries",))
    try:
        _add(api, "2026-11-01", "groceries", -100)
        _add(api, "2026-11-02", "GROCERIES", -200)
        result = _summary(api)
        assert [(result["slices"][0]["name"], result["slices"][0]["amount_cents"])] == [("Groceries", 300)]
    finally:
        _close(api)


def test_non_ascii_case_not_merged(tmp_path):
    api = _api(tmp_path)
    try:
        _add(api, "2026-11-01", "Café", -100)
        _add(api, "2026-11-02", "CAFÉ", -200)
        assert [entry["name"] for entry in _summary(api)["slices"]] == ["CAFÉ (removed)", "Café (removed)"]
    finally:
        _close(api)


def test_renamed_category_rows_follow_list(tmp_path):
    api = _api(tmp_path, categories=("New",))
    try:
        _add(api, "2026-11-01", "New", -100)
        _add(api, "2026-11-02", "Old", -200)
        assert [(e["name"], e["kind"]) for e in _summary(api)["slices"]] == [("Old (removed)", "removed"), ("New", "category")]
    finally:
        _close(api)


def test_merged_categories_combine(tmp_path):
    api = _api(tmp_path, categories=("Combined",))
    try:
        _add(api, "2026-11-01", "combined", -100)
        _add(api, "2026-11-02", "COMBINED", -200)
        assert _summary(api)["slices"][0]["amount_cents"] == 300
    finally:
        _close(api)


def test_removed_category_still_counts(tmp_path):
    api = _api(tmp_path)
    try:
        _add(api, "2026-11-01", "Gone", -100)
        entry = _summary(api)["slices"][0]
        assert (entry["kind"], entry["name"], entry["amount_cents"]) == ("removed", "Gone (removed)", 100)
    finally:
        _close(api)


def test_blank_category_is_uncategorized(tmp_path):
    api = _api(tmp_path)
    try:
        _add(api, "2026-11-01", "", -100)
        _add(api, "2026-11-02", "  ", -200)
        entry = _summary(api)["slices"][0]
        assert (entry["kind"], entry["name"], entry["amount_cents"]) == ("uncategorized", "Uncategorized", 300)
    finally:
        _close(api)


def test_blank_deposit_never_offsets_uncategorized(tmp_path):
    api = _api(tmp_path)
    try:
        _add(api, "2026-11-01", "", -300)
        _add(api, "2026-11-02", "", 200_000)
        result = _summary(api)
        assert result["slices"][0]["amount_cents"] == 300 and result["money_in_cents"] == 200_000
    finally:
        _close(api)


def test_real_other_and_uncategorized_not_merged(tmp_path):
    names = ("Other", "Uncategorized", "A", "B", "C", "D", "E", "F", "G")
    api = _api(tmp_path, categories=names)
    try:
        for index, name in enumerate(names):
            _add(api, "2026-11-01", name, -(1_000 - index))
        _add(api, "2026-11-02", "", -500)
        result = _summary(api)
        assert {entry["key"] for entry in result["slices"]} >= {"cat:other", "cat:uncategorized", "other"}
    finally:
        _close(api)


def test_other_slice_groups_seventh_onward(tmp_path):
    names = tuple(f"C{index}" for index in range(8))
    api = _api(tmp_path, categories=names)
    try:
        for index, name in enumerate(names):
            _add(api, "2026-11-01", name, -(800 - index * 100))
        result = _summary(api)
        other = result["slices"][-1]
        assert len(result["slices"]) == 7 and other["key"] == "other" and len(other["members"]) == 2
        assert other["amount_cents"] == 300 and other["monthly_cents"][-1] == 300 and other["monthly_average_cents"] == 50
    finally:
        _close(api)


def test_deposit_inside_other_member_ignored(tmp_path):
    names = tuple(f"C{index}" for index in range(7))
    api = _api(tmp_path, categories=names)
    try:
        for index, name in enumerate(names):
            _add(api, "2026-11-01", name, -(700 - index * 100))
        _add(api, "2026-11-02", "C6", 50)
        member = _summary(api)["slices"][-1]["members"][0]
        assert member["amount_cents"] == 100
    finally:
        _close(api)


def test_category_totals_add_up_to_money_out(tmp_path):
    api = _api(tmp_path, categories=("A", "B", "C"))
    try:
        for name in ("A", "B", "C"):
            _add(api, "2026-11-01", name, -1)
        _add(api, "2026-11-02", "A", 50)
        result = _summary(api)
        assert sum(entry["amount_cents"] for entry in result["slices"]) == result["money_out_cents"]
        assert sum(entry["percent_tenths"] for entry in result["slices"]) == 1000
    finally:
        _close(api)


def test_equal_amounts_sort_by_name(tmp_path):
    api = _api(tmp_path, categories=("Zoo", "Alpha"))
    try:
        _add(api, "2026-11-01", "Zoo", -100)
        _add(api, "2026-11-01", "Alpha", -100)
        assert [entry["name"] for entry in _summary(api)["slices"]] == ["Alpha", "Zoo"]
    finally:
        _close(api)


def test_net_equals_deposits_minus_withdrawals(tmp_path):
    api = _api(tmp_path, categories=("A", "B"))
    try:
        for category, amount in (("A", -1_000), ("A", 200), ("B", 500), ("B", -300)):
            _add(api, "2026-11-01", category, amount)
        result = _summary(api)
        assert result["net_cents"] == 500 + 200 - 1_000 - 300
    finally:
        _close(api)


def test_monthly_ignores_deposits(tmp_path):
    api = _api(tmp_path, categories=("A",))
    try:
        _add(api, "2026-11-01", "A", -100)
        _add(api, "2026-11-02", "A", 300)
        _add(api, "2026-10-01", "A", -600)
        entry = _summary(api, "last_6_months")["slices"][0]
        assert entry["monthly_cents"][-2:] == [600, 100] and entry["monthly_average_cents"] == 117
    finally:
        _close(api)


def test_transfer_counts_per_account(tmp_path):
    api = _api(tmp_path, accounts=2, categories=("Transfer",))
    try:
        _add(api, "2026-11-01", "Transfer", -10_000, 1)
        _add(api, "2026-11-01", "Transfer", 10_000, 2)
        account_one = _summary(api, account_id=1)
        account_two = _summary(api, account_id=2)
        assert account_one["slices"][0]["name"] == "Transfer" and account_one["slices"][0]["amount_cents"] == 10_000
        assert account_one["money_in_cents"] == 0
        assert account_two["slices"] == [] and account_two["money_in_cents"] == 10_000
    finally:
        _close(api)


def test_invalid_period_and_missing_account(tmp_path):
    api = _api(tmp_path)
    try:
        assert _summary(api, "bad")["error"] == "Choose a period."
        assert _summary(api, account_id=99)["error"] == "No account exists yet."
    finally:
        _close(api)


def test_all_is_not_an_account(tmp_path):
    api = _api(tmp_path)
    try:
        assert _summary(api, account_id="all")["error"] == "No account exists yet."
    finally:
        _close(api)


def test_deposit_only_category_has_no_entry(tmp_path):
    api = _api(tmp_path, categories=("Paycheck",))
    try:
        _add(api, "2026-11-01", "Paycheck", 7_000)
        result = _summary(api, "last_6_months")
        assert result["slices"] == [] and result["money_in_cents"] == 7_000
    finally:
        _close(api)


def test_payload_has_no_refund_fields(tmp_path):
    names = tuple(f"C{index}" for index in range(7))
    api = _api(tmp_path, categories=names)
    try:
        for index, name in enumerate(names):
            _add(api, "2026-11-01", name, -(700 - index * 100))
        _add(api, "2026-11-02", "C6", 50)
        result = _summary(api)
        entries = result["slices"] + result["slices"][-1]["members"]
        forbidden = {"refunds_cents", "spent_cents", "deposits_cents"}
        assert all(not forbidden.intersection(entry) for entry in entries)
        assert not forbidden.intersection(result["slices"][-1])
    finally:
        _close(api)


def test_api_method_returns_ok(tmp_path):
    api = _api(tmp_path)
    try:
        assert api.get_summary(1, "last_month")["ok"] is True
    finally:
        _close(api)
