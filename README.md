# VELVET Premium Flask Ecommerce Template (clothing edition)

A configurable Flask-based ecommerce starter template for a **single website**,
pre-loaded with a clothing catalog (shirts, dresses, outerwear, denim, knitwear,
footwear and accessories, priced in EGP). This distribution includes the
storefront, product browsing, cart and checkout flows, order tracking, About /
Lookbook / Contact pages, an admin dashboard, shipping status tools, an Arabic
customer chat, and an optional Paymob Egypt integration that must be configured
and tested by the purchaser before use.

> **Release status:** This is a candidate commercial package, not a certified
> production-ready payment system. See `docs/TEST_REPORT_AR.md` and
> `PAYMOB_SANDBOX_AR.md`. Paymob has not been verified against a live merchant
> account or a real sandbox transaction in this build environment.

## Requirements

- Python 3.10–3.12 (recommended: Python 3.12; verify compatibility before using
  another Python version)
- pip and a virtual environment
- A persistent local disk for SQLite, or a separately configured production DB
- HTTPS for production and payment webhooks

## Quick start (Windows)

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` before launch. Set a unique `SECRET_KEY` (at least 32 characters),
unique administrator credentials, store name, currency, shipping values, and
support details. Never publish or send your `.env` file.

```cmd
py app.py
```

Open `http://127.0.0.1:5000` for local development. The included `store.db`
contains a sample clothing catalog; it has no customer orders or subscribers
at package time. Replace the demo catalog and prices before using the template
for a real business.

## Run tests

```cmd
py -m pip install -r requirements-dev.txt
py -m pytest -q
```

The included automated suite contains 22 test functions. A successful local run is
required before production deployment. Save the complete test output with the
release record.

## Configuration

All main store settings are read from environment variables. See `.env.example`.
The storefront name, tagline, currency, shipping fee, free-shipping threshold,
promo codes, support details, and site URL can be configured without editing
Python source code.

## Payment integration

Paymob support is optional and currently specific to Paymob Egypt / EGP. Start
with test credentials. Configure the API key, public key, HMAC secret, and
integration IDs from the merchant dashboard. Use a public HTTPS callback URL.
Do not enable live payments until a complete sandbox purchase, webhook signature
verification, amount/currency/integration checks, duplicate-event handling, and
order-state update have all been verified. Never place merchant secrets in
frontend code or distribute them in this package.

## Production deployment

- Use HTTPS and set `APP_ENV=production` and `COOKIE_SECURE=1`.
- Use a strong unique `SECRET_KEY` and administrator credentials/hash.
- Use a persistent storage volume for SQLite; do not use SQLite on ephemeral or
  network-shared storage. For multi-instance production, migrate to PostgreSQL.
- Configure backups and test restoration.
- Configure trusted proxy handling and shared rate limiting before multi-worker
  deployment; the current admin rate limiter is process-local.
- Review privacy, cookie, consumer, tax, and payment obligations for your market.
- Run the complete automated test suite and a manual acceptance test on the
  target hosting provider.

## License

One purchase grants one regular single-website license. Read
`LICENSE_REGULAR.txt` before use. The marketplace's final license terms and
applicable law take precedence where required. Third-party components retain
separate licenses.

## Included documentation

- `START_HERE_AR.txt` — Arabic local setup
- `DEPLOYMENT_CHECKLIST_AR.txt` — Arabic deployment checklist
- `PAYMOB_SANDBOX_AR.md` — Paymob sandbox setup and verification notes
- `docs/CUSTOMIZATION_GUIDE_EN.md` — buyer customization guide
- `docs/TEST_REPORT_AR.md` — checks performed for this package
- `LICENSE_REGULAR.txt` — draft regular single-site license
