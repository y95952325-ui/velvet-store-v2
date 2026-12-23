# Buyer Customization Guide

## 1. Store identity
Edit the `.env` file:

- `STORE_NAME`
- `STORE_TAGLINE`
- `CURRENCY_SYMBOL` and `CURRENCY_CODE`
- `SUPPORT_PHONE`, `SUPPORT_EMAIL`, `WHATSAPP_NUMBER`
- `ANNOUNCEMENT`
- `SITE_URL`

Restart the Flask process after changing environment settings.

## 2. Shipping and promotions

- `FREE_SHIPPING_THRESHOLD`: order subtotal at which shipping becomes free.
- `SHIPPING_FEE`: standard shipping charge.
- `PROMO_CODES`: comma-separated `CODE:PERCENT` entries, e.g. `WELCOME10:10`.

Confirm the currency and prices are consistent throughout the catalog and checkout.

## 3. Product catalog

The included `store.db` is a demonstration catalog, not a verified live inventory.
Update products through the admin dashboard after configuring administrator access.
Check each product's name, description, category, price, stock, and image rights.
Do not use images unless you own them or have permission to use them commercially.

## 4. Visual styling

- Storefront styles: `static/css/style.css`, `static/css/store.css`,
  `static/css/premium-motion.css`.
- Admin styles: `static/css/admin.css`.
- Browser behavior: files in `static/js/`.
- Page templates: files in `templates/`.

Keep a backup before editing. Re-run JavaScript syntax checks and the full pytest
suite after customization.

## 5. Administrator setup

Set a unique `ADMIN_EMAIL` and a strong `ADMIN_PASSWORD`, or configure
`ADMIN_PASSWORD_HASH` using Werkzeug's password hashing utilities. Do not ship
an administrator password in a public repository or product archive.

## 6. Paymob

Paymob is an optional Egypt/EGP integration. Follow `PAYMOB_SANDBOX_AR.md` and
use credentials from your own merchant account. Each buyer must supply their own
merchant credentials. Never reuse the template author's credentials.

## 7. Before launch

Run `py -m pytest -q`, verify the storefront and admin dashboard in a browser,
complete a sandbox payment and webhook test, verify backups, and review the
privacy/terms content for the buyer's jurisdiction.
