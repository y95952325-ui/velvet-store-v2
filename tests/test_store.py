import os, shutil, tempfile
import pytest

SRC_DB = os.path.join(os.path.dirname(__file__), "..", "store.db")


@pytest.fixture()
def client(monkeypatch):
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "t.db")
    shutil.copy(SRC_DB, db)
    monkeypatch.setenv("DATABASE_PATH", db)
    monkeypatch.setenv("ADMIN_EMAIL", "boss@test.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "s3cret-pass")
    monkeypatch.setenv("SECRET_KEY", "test")
    import importlib, app as appmod
    importlib.reload(appmod)
    appmod.app.config["TESTING"] = True
    appmod._hits.clear()
    yield appmod.app.test_client()
    shutil.rmtree(tmp, ignore_errors=True)


CUSTOMER = {"name": "Sara Ali", "phone": "+201001234567", "email": "s@x.com", "city": "Giza", "address": "12 Nile St"}


def order(client, items, **kw):
    return client.post("/api/orders", json={"items": items, "customer": CUSTOMER, "payment_method": "cod", **kw})


def login(client):
    client.get("/admin/login")
    with client.session_transaction() as s:
        tok = s["csrf"]
    r = client.post("/admin/login", data={"email": "boss@test.com", "password": "s3cret-pass", "csrf": tok})
    assert r.status_code == 302
    with client.session_transaction() as s:
        return s["csrf"]


def pids(client):
    return sorted(p["id"] for p in client.get("/api/products").get_json())


def test_pages_render(client):
    first = pids(client)[0]
    for path in ["/", f"/product/{first}", "/checkout", "/track", "/about", "/lookbook", "/contact",
                 "/policies/privacy", "/robots.txt", "/sitemap.xml", "/healthz"]:
        assert client.get(path).status_code == 200, path
    assert client.get("/product/99999").status_code == 404


def test_server_ignores_client_prices_and_decrements_stock(client):
    pid = pids(client)[0]
    before = {p["id"]: p for p in client.get("/api/products").get_json()}[pid]
    r = order(client, [{"id": pid, "quantity": 2, "price": 1}])
    assert r.status_code == 201
    after = {p["id"]: p for p in client.get("/api/products").get_json()}[pid]
    assert after["stock"] == before["stock"] - 2
    q = client.post("/api/quote", json={"items": [{"id": pid, "quantity": 2}]}).get_json()
    assert q["subtotal"] == before["price"] * 2


def test_stock_limit_and_validation(client):
    pid = pids(client)[0]
    assert order(client, [{"id": pid, "quantity": 11}]).status_code == 400
    assert order(client, []).status_code == 400
    bad = client.post("/api/orders", json={"items": [{"id": pid, "quantity": 1}], "customer": {**CUSTOMER, "phone": "abc"}})
    assert bad.status_code == 400


def test_promo_and_shipping(client):
    pid = pids(client)[0]
    q = client.post("/api/quote", json={"items": [{"id": pid, "quantity": 1}], "promo": "velvet10"}).get_json()
    assert q["promo_percent"] == 10 and q["discount"] == round(q["subtotal"] * 0.1, 2)
    assert q["shipping"] == 0  # first catalog piece (1,450 EGP) is over the 1,000 free-shipping threshold


def test_order_link_requires_token(client):
    r = order(client, [{"id": pids(client)[0], "quantity": 1}]).get_json()
    assert client.get(r["redirect"]).status_code == 200
    assert client.get(r["redirect"].split("?")[0]).status_code == 404
    assert client.get(r["redirect"].split("?")[0] + "?t=wrong").status_code == 404


def test_admin_requires_login_and_csrf(client):
    assert client.get("/admin/dashboard").status_code == 302
    assert client.get("/admin/api/orders").status_code == 401
    assert client.post("/admin/login", data={"email": "boss@test.com", "password": "s3cret-pass"}).status_code == 200  # no csrf
    tok = login(client)
    assert client.delete("/admin/api/products/8").status_code == 403           # missing CSRF header
    assert client.delete("/admin/api/products/8", headers={"X-CSRF-Token": tok}).status_code == 200


def test_promo_code_is_case_insensitive(client):
    pid = pids(client)[0]
    q = client.post("/api/quote", json={"items": [{"id": pid, "quantity": 1}], "promo": "VELVET10"}).get_json()
    assert q["promo_percent"] == 10


def test_old_hardcoded_credentials_rejected(client):
    client.get("/admin/login")
    with client.session_transaction() as s:
        tok = s["csrf"]
    r = client.post("/admin/login", data={"email": "yassin@admin.com", "password": "yassin1234", "csrf": tok})
    assert r.status_code == 200 and b"Invalid credentials" in r.data


def test_cancel_restores_stock(client):
    tok = login(client)
    pid = pids(client)[1]
    order(client, [{"id": pid, "quantity": 3}])
    oid = client.get("/admin/api/orders").get_json()[0]["id"]
    s0 = {p["id"]: p for p in client.get("/api/products").get_json()}[pid]["stock"]
    client.patch(f"/admin/api/orders/{oid}", json={"status": "cancelled"}, headers={"X-CSRF-Token": tok})
    s1 = {p["id"]: p for p in client.get("/api/products").get_json()}[pid]["stock"]
    assert s1 == s0 + 3


def test_upload_rejects_non_images(client):
    import io
    tok = login(client)
    data = {"name": "X", "price": "10", "category": "Test", "stock": "1", "full_specs": "{}",
            "image": (io.BytesIO(b"<?php echo 1;"), "shell.php")}
    r = client.post("/admin/api/products", data=data, headers={"X-CSRF-Token": tok}, content_type="multipart/form-data")
    assert r.status_code == 400



def test_order_rejects_malformed_customer_object(client):
    r = client.post("/api/orders", json={"items": [{"id": pids(client)[0], "quantity": 1}], "customer": "not-an-object"})
    assert r.status_code == 400
    assert "customer" in r.get_json()["error"].lower()


def test_admin_logout_requires_post_and_csrf(client):
    tok = login(client)
    assert client.get("/admin/logout").status_code == 405
    assert client.post("/admin/logout").status_code == 403
    r = client.post("/admin/logout", data={"csrf": tok})
    assert r.status_code == 302
    assert client.get("/admin/dashboard").status_code == 302


def test_order_tracking_requires_full_phone_number(client):
    created = order(client, [{"id": pids(client)[0], "quantity": 1}]).get_json()
    number = created["order_number"]
    short = client.post("/track", data={"order_number": number, "phone": "4567"})
    assert short.status_code == 200
    assert b"could not find an order" in short.data.lower()
    full = client.post("/track", data={"order_number": number, "phone": CUSTOMER["phone"]})
    assert full.status_code == 302
    assert "/order/" + number in full.headers["Location"]


def test_paid_paymob_order_cannot_be_cancelled_without_refund(client, monkeypatch):
    # Enable the Paymob payment method for this test without making any network call.
    import app as appmod
    appmod.app.config.update(
        PAYMOB_API_KEY="sk_test_example", PAYMOB_PUBLIC_KEY="pk_test_example",
        PAYMOB_HMAC_SECRET="test-hmac-secret", PAYMOB_INTEGRATION_IDS=["123"], CURRENCY_CODE="EGP",
    )
    db = None
    with appmod.app.app_context():
        db = appmod.get_db()
        now = appmod.now_iso()
        cur = db.execute(
            "INSERT INTO orders (order_number, access_token, customer_name, phone, email, address, city, notes, "
            "payment_method, promo_code, subtotal, discount, shipping, total, status, created_at, updated_at, payment_status) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?, ?, 'paid')",
            ("NX-PAID-TEST", "token", "Test Customer", CUSTOMER["phone"], "", "Test Street", "Giza", "",
             "paymob", "", 100.0, 0.0, 0.0, 100.0, now, now),
        )
        db.commit()
        oid = cur.lastrowid
    tok = login(client)
    response = client.patch(f"/admin/api/orders/{oid}", json={"status": "cancelled"}, headers={"X-CSRF-Token": tok})
    assert response.status_code == 409



def test_chat_recommends_only_in_stock_products_and_logs(client):
    r = client.post('/api/chat', json={'message': 'عايز قطعة كاجوال بميزانية 5000'})
    assert r.status_code == 200
    data = r.get_json()
    assert 'text' in data and 'products' in data
    assert all(x['stock'] > 0 and x['url'].startswith('/product/') for x in data['products'])
    with __import__('app').app.app_context():
        assert __import__('app').get_db().execute('SELECT COUNT(*) FROM chat_logs').fetchone()[0] == 1


def test_shipping_update_records_notification_and_is_visible_on_order_page(client):
    created = order(client, [{'id': pids(client)[0], 'quantity': 1}]).get_json()
    number = created['order_number']
    with __import__('app').app.app_context():
        import app as appmod
        oid = appmod.get_db().execute('SELECT id FROM orders WHERE order_number=?', (number,)).fetchone()['id']
    tok = login(client)
    response = client.patch(f'/admin/api/orders/{oid}', json={
        'shipping_status':'with_courier', 'carrier_name':'Test Express', 'tracking_code':'TRK-123'
    }, headers={'X-CSRF-Token':tok})
    assert response.status_code == 200
    with __import__('app').app.app_context():
        import app as appmod
        assert appmod.get_db().execute('SELECT COUNT(*) FROM notifications WHERE order_id=?',(oid,)).fetchone()[0] == 1
    assert client.get(created['redirect']).status_code == 200


def test_admin_reports_and_chat_count(client):
    tok = login(client)
    client.post('/api/chat', json={'message':'محتاج ترشيح'} )
    stats = client.get('/admin/api/stats', headers={'X-CSRF-Token':tok}).get_json()
    assert stats['chat_conversations'] == 1
    reports = client.get('/admin/api/reports', headers={'X-CSRF-Token':tok})
    assert reports.status_code == 200
    assert 'daily_sales' in reports.get_json() and 'top_products' in reports.get_json()
