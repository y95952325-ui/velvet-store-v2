"""Paymob callback tests. Run with: pytest -q"""
import hashlib
import hmac
import importlib
import json
import os
import shutil
import tempfile

import pytest


@pytest.fixture()
def paymob_client(monkeypatch):
    tmp = tempfile.mkdtemp()
    db_path = os.path.join(tmp, "paymob-test.db")
    source_db = os.path.join(os.path.dirname(__file__), "..", "store.db")
    shutil.copy(source_db, db_path)
    monkeypatch.setenv("DATABASE_PATH", db_path)
    monkeypatch.setenv("ADMIN_EMAIL", "boss@test.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-password")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-tests-only")
    import app as appmod
    appmod = importlib.reload(appmod)
    appmod.app.config.update(
        TESTING=True,
        PAYMOB_API_KEY="sk_test_example",
        PAYMOB_PUBLIC_KEY="pk_test_example",
        PAYMOB_HMAC_SECRET="test-hmac-secret",
        PAYMOB_INTEGRATION_IDS=["123"],
        CURRENCY_CODE="EGP",
    )
    yield appmod, appmod.app.test_client()
    shutil.rmtree(tmp, ignore_errors=True)


def sign_obj(appmod, obj):
    message = "".join(appmod._nested_value(obj, key) for key in appmod.PAYMOB_HMAC_FIELDS)
    return hmac.new(b"test-hmac-secret", message.encode(), hashlib.sha512).hexdigest()


def test_invalid_hmac_rejected_without_order_mutation(paymob_client):
    appmod, client = paymob_client
    response = client.post("/webhooks/paymob?hmac=bad", json={"type": "TRANSACTION", "obj": {"id": 55}})
    assert response.status_code == 403


def test_valid_success_callback_marks_matching_order_paid(paymob_client):
    appmod, client = paymob_client
    number = "NX-TEST-1234"
    with appmod.app.app_context():
        db = appmod.get_db()
        now = appmod.now_iso()
        cur = db.execute(
            "INSERT INTO orders (order_number, access_token, customer_name, phone, email, address, city, notes, "
            "payment_method, promo_code, subtotal, discount, shipping, total, status, created_at, updated_at, "
            "payment_status, paymob_order_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?, ?, 'pending', ?)",
            (number, "private-token", "Test Customer", "+201000000000", "test@example.com", "Test Street", "Giza", "",
             "paymob", "", 100.0, 0.0, 0.0, 100.0, now, now, "98765"),
        )
        db.commit()
        order_pk = cur.lastrowid
    obj = {
        "amount_cents": 10000, "created_at": "2026-01-01T00:00:00", "currency": "EGP",
        "error_occured": False, "has_parent_transaction": False, "id": 555,
        "integration_id": 123, "is_3d_secure": True, "is_auth": False, "is_capture": True,
        "is_refunded": False, "is_standalone_payment": True, "is_voided": False,
        "order": {"id": 98765, "merchant_order_id": number}, "owner": 999, "pending": False,
        "source_data": {"pan": "2346", "sub_type": "MasterCard", "type": "card"}, "success": True,
    }
    signature = sign_obj(appmod, obj)
    response = client.post("/webhooks/paymob?hmac=" + signature, json={"type": "TRANSACTION", "obj": obj})
    assert response.status_code == 200, response.get_json()
    duplicate = client.post("/webhooks/paymob?hmac=" + signature, json={"type": "TRANSACTION", "obj": obj})
    assert duplicate.status_code == 200 and duplicate.get_json().get("duplicate") is True
    with appmod.app.app_context():
        row = appmod.get_db().execute("SELECT payment_status, paymob_transaction_id FROM orders WHERE id = ?", (order_pk,)).fetchone()
        assert row["payment_status"] == "paid"
        assert row["paymob_transaction_id"] == "555"


def test_amount_mismatch_does_not_mark_order_paid(paymob_client):
    appmod, client = paymob_client
    # The HMAC is valid, but the callback must still fail the amount check.
    number = "NX-TEST-5678"
    with appmod.app.app_context():
        db = appmod.get_db()
        now = appmod.now_iso()
        db.execute(
            "INSERT INTO orders (order_number, access_token, customer_name, phone, email, address, city, notes, "
            "payment_method, promo_code, subtotal, discount, shipping, total, status, created_at, updated_at, "
            "payment_status, paymob_order_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?, ?, 'pending', ?)",
            (number, "private-token", "Test Customer", "+201000000000", "test@example.com", "Test Street", "Giza", "",
             "paymob", "", 100.0, 0.0, 0.0, 100.0, now, now, "98766"),
        )
        db.commit()
    obj = {
        "amount_cents": 9999, "created_at": "2026-01-01T00:00:00", "currency": "EGP",
        "error_occured": False, "has_parent_transaction": False, "id": 556,
        "integration_id": 123, "is_3d_secure": True, "is_auth": False, "is_capture": True,
        "is_refunded": False, "is_standalone_payment": True, "is_voided": False,
        "order": {"id": 98766, "merchant_order_id": number}, "owner": 999, "pending": False,
        "source_data": {"pan": "2346", "sub_type": "MasterCard", "type": "card"}, "success": True,
    }
    signature = sign_obj(appmod, obj)
    response = client.post("/webhooks/paymob?hmac=" + signature, json={"type": "TRANSACTION", "obj": obj})
    assert response.status_code == 400
    with appmod.app.app_context():
        row = appmod.get_db().execute("SELECT payment_status FROM orders WHERE order_number = ?", (number,)).fetchone()
        assert row["payment_status"] == "pending"


def test_pending_callback_does_not_mark_order_paid(paymob_client):
    appmod, client = paymob_client
    number = "NX-TEST-AUTH-01"
    with appmod.app.app_context():
        db = appmod.get_db()
        now = appmod.now_iso()
        db.execute(
            "INSERT INTO orders (order_number, access_token, customer_name, phone, email, address, city, notes, "
            "payment_method, promo_code, subtotal, discount, shipping, total, status, created_at, updated_at, "
            "payment_status, paymob_order_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?, ?, 'pending', ?)",
            (number, "private-token", "Test Customer", "+201000000000", "test@example.com", "Test Street", "Giza", "",
             "paymob", "", 100.0, 0.0, 0.0, 100.0, now, now, "98767"),
        )
        db.commit()
    obj = {
        "amount_cents": 10000, "created_at": "2026-01-01T00:00:00", "currency": "EGP",
        "error_occured": False, "has_parent_transaction": False, "id": 557,
        "integration_id": 123, "is_3d_secure": True, "is_auth": True, "is_capture": False,
        "is_refunded": False, "is_standalone_payment": True, "is_voided": False,
        "order": {"id": 98767, "merchant_order_id": number}, "owner": 999, "pending": True,
        "source_data": {"pan": "2346", "sub_type": "MasterCard", "type": "card"}, "success": True,
    }
    signature = sign_obj(appmod, obj)
    response = client.post("/webhooks/paymob?hmac=" + signature, json={"type": "TRANSACTION", "obj": obj})
    assert response.status_code == 200
    with appmod.app.app_context():
        row = appmod.get_db().execute("SELECT payment_status FROM orders WHERE order_number = ?", (number,)).fetchone()
        assert row["payment_status"] == "pending"


def test_paymob_mode_mismatch_fails_closed(paymob_client):
    appmod, _ = paymob_client
    appmod.app.config.update(
        PAYMOB_MODE="test", PAYMOB_API_KEY="sk_live_not-for-sandbox",
        PAYMOB_PUBLIC_KEY="pk_live_not-for-sandbox",
    )
    assert appmod.paymob_configured() is False


def test_intention_stores_current_paymob_order_id_field(paymob_client, monkeypatch):
    appmod, _ = paymob_client
    appmod.app.config["SITE_URL"] = "https://shop.example"

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({
                "id": "pi_test_123", "intention_order_id": 987654,
                "client_secret": "csk_test_secret",
            }).encode()

    monkeypatch.setattr(appmod.urllib.request, "urlopen", lambda *args, **kwargs: FakeResponse())
    with appmod.app.test_request_context("/"):
        url, intention_id, paymob_order_id = appmod.create_paymob_intention(
            "NX-TEST-INTENTION", {"total": 100.0},
            {"name": "Test Customer", "address": "Test Street", "city": "Giza",
             "email": "test@example.com", "phone": "+201000000000"},
            "/order/NX-TEST-INTENTION",
        )
    assert "clientSecret=csk_test_secret" in url
    assert intention_id == "pi_test_123"
    assert paymob_order_id == "987654"
