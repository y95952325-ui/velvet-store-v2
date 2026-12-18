# Project memory

## Product intent & audience

- Velvet is a luxury clothing e-commerce store. Categories: Women, Men, Kids, Sale; products also carry a department field (Women/Men/Kids/Accessories) so category links filter correctly.
- Audience: shoppers expecting a premium, high-end fashion retail experience; storefront aims for "agency-level" polish.
- Store runs on its own local database wired through every page (not the connected Supabase service); switching data layers was explicitly ruled out.
- Full pages: Home, Shop, Product Details, Cart, Favorites, About, Contact; checkout, order tracking, and admin dashboard all functional with the clothing catalog.

## Brand personality & voice

- Luxury, refined, minimal; premium fashion-brand tone.

## Visual design & UX direction

- Elegant dark-and-cream luxury palette; clean/refined typography; smooth entrance animations and subtle motion throughout.
- Sticky top nav with Men/Women/Kids/Sale links plus functional Search, Favorites (Wishlist), and Cart icons with live item counters.
- Full-width hero with high-res fashion imagery and prominent "Shop Now" CTA; hero image and icon font must point at valid local assets (dead external links caused blank rendering before).
- Responsive product grid: hover reveals alternative photo; card shows price, sale badge, quick-add, and size picker (S, M, L, XL; kids sizes for kids items).
- Dynamic filters (sidebar/top): size, color, price range, category; plus quick-access search.
- Product Details: photo gallery, size and color pickers (required before add-to-bag), related pieces. Cart is a sliding drawer with quantity controls, removal, subtotal, and free-shipping progress.
- Full mobile/tablet responsiveness; zero console errors is a quality bar.

## Decisions, constraints & rationale

- Currency: staying with EGP — confirmed by user.
- Catalog: 42 luxury clothing pieces (~13 on sale) with real licensed fashion photography, fabrics, care details, stock. Schema: clothing sizes, color names, second photo per product, "compare at" price for was/now sale display, department field for category filtering.
- Cart and orders persist the chosen size (and color) through checkout so the owner knows what to ship.
- Cart/wishlist engine was previously missing/truncated and was rebuilt as a shared Store module (`getCart`, `setCart`, `toast`, `fmt`) that checkout depends on — keep this module intact.
- Cart drawer open state uses `.shade.open` (not `.show`) in JS/CSS.
- Admin dashboard manages the new fields (sizes, colors, sale prices).
- Fixed: unused Docker dependency, Python cache hygiene, sample-image fallbacks.
- Supabase connection exists but is intentionally unused; local DB is the proven setup.
- A script bug once wiped the catalog (database was empty again); it was fully restored — guard against destructive scripts touching the DB.
- Test orders placed during verification are removed afterward to leave the store clean; full test suite (23 checks) is the verification bar.

## Open questions & assumptions

- Assumed sale pricing via "compare at" field is sufficient; no dedicated campaign/promo system requested yet.
- Assumed size/color selection required before add-to-bag is acceptable UX.