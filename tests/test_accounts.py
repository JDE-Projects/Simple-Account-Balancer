"""Regression coverage for loading and updating individual accounts."""

from app.api import Api
from app.db import open_db
from app.services import accounts


def _api(tmp_path, monkeypatch):
    """Build an Api on a fresh database without writing preferences outside it."""
    prefs_data = {}
    monkeypatch.setattr(accounts.prefs, "load_prefs", lambda: prefs_data.copy())
    monkeypatch.setattr(
        accounts.prefs, "save_prefs", lambda new_prefs: not prefs_data.update(new_prefs)
    )
    api = Api("test")
    api.set_conn(open_db(str(tmp_path / "accounts.db")))
    return api


def _account(api, name, balance, starting_date):
    result = api.create_account(name, balance, starting_date)
    assert result["ok"] is True
    return api._conn.execute("SELECT id FROM accounts WHERE name=?", (name,)).fetchone()["id"]


def _add(api, account_id, payee, amount, direction):
    assert api.add_transaction(
        account_id, "2024-03-01", payee, "", "", amount, direction
    ) == {"ok": True}


def test_get_account_returns_non_active_account(tmp_path, monkeypatch):
    api = _api(tmp_path, monkeypatch)
    try:
        checking_id = _account(api, "Checking", "100.00", "2024-01-01")
        savings_id = _account(api, "Savings", "50.00", "2024-02-01")
        assert api.set_active_account(checking_id)["ok"] is True

        result = api.get_account(savings_id)

        assert result["ok"] is True
        assert result["account"] == {
            "id": savings_id,
            "name": "Savings",
            "starting_balance_cents": 5000,
            "starting_date": "2024-02-01",
            "current_balance_cents": 5000,
            "today_balance_cents": 5000,
            "transaction_count": 0,
            "starting_balance_prev_cents": None,
            "starting_balance_changed_at": None,
        }
    finally:
        api.close_conn()


def test_get_account_counts_that_accounts_transactions(tmp_path, monkeypatch):
    api = _api(tmp_path, monkeypatch)
    try:
        checking_id = _account(api, "Checking", "100.00", "2024-01-01")
        savings_id = _account(api, "Savings", "50.00", "2024-02-01")
        assert api.set_active_account(checking_id)["ok"] is True
        _add(api, savings_id, "Savings one", "1.00", "deposit")
        _add(api, savings_id, "Savings two", "2.00", "withdraw")
        _add(api, checking_id, "Checking one", "3.00", "deposit")

        result = api.get_account(savings_id)

        assert result["ok"] is True
        assert result["account"]["transaction_count"] == 2
    finally:
        api.close_conn()


def test_get_account_does_not_change_active_account(tmp_path, monkeypatch):
    api = _api(tmp_path, monkeypatch)
    try:
        checking_id = _account(api, "Checking", "100.00", "2024-01-01")
        savings_id = _account(api, "Savings", "50.00", "2024-02-01")
        assert api.set_active_account(checking_id)["ok"] is True

        assert api.get_account(savings_id)["ok"] is True

        assert api.get_config()["account"]["id"] == checking_id
    finally:
        api.close_conn()


def test_get_account_missing_id(tmp_path, monkeypatch):
    api = _api(tmp_path, monkeypatch)
    try:
        assert api.get_account(9999) == {
            "ok": False,
            "error": "That account no longer exists.",
        }
    finally:
        api.close_conn()


def test_update_non_active_account_leaves_active_untouched(tmp_path, monkeypatch):
    api = _api(tmp_path, monkeypatch)
    try:
        checking_id = _account(api, "Checking", "100.00", "2024-01-01")
        savings_id = _account(api, "Savings", "50.00", "2024-02-01")
        assert api.set_active_account(checking_id)["ok"] is True
        _add(api, checking_id, "Checking deposit", "10.00", "deposit")
        _add(api, checking_id, "Checking withdrawal", "2.00", "withdraw")
        _add(api, savings_id, "Savings deposit", "3.00", "deposit")
        checking_transactions = api.get_transactions(checking_id, "2024-01-01", "2024-12-31")

        assert api.update_account(savings_id, "Savings 2", "75.00", "2024-03-01")["ok"] is True

        active = api.get_config()["account"]
        assert active["id"] == checking_id
        assert active["starting_balance_cents"] == 10000
        unchanged_transactions = api.get_transactions(checking_id, "2024-01-01", "2024-12-31")
        assert len(unchanged_transactions["rows"]) == len(checking_transactions["rows"])
        assert [row["amount_cents"] for row in unchanged_transactions["rows"]] == [
            row["amount_cents"] for row in checking_transactions["rows"]
        ]
        savings = api.get_account(savings_id)["account"]
        assert savings["name"] == "Savings 2"
        assert savings["starting_balance_cents"] == 7500
        assert savings["starting_balance_prev_cents"] == 5000
    finally:
        api.close_conn()
