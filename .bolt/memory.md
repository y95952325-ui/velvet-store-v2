# Project memory

## Product intent & audience

- Velvet is a luxury clothing e-commerce store (originally a laptop store, now fully converted). Categories: Women, Men, Kids, Sale.
- Audience: shoppers expecting a premium, high-end fashion retail experience; storefront aims for "agency-level" polish.
- Store runs on its own local database wired through every page (not the connected Supabase service); switching data layers was explicitly ruled out.
- Full pages required: Home, Shop, Product Details, Cart, Favorites, About, Contact; checkout, order tracking, and admin dashboard must keep working with new product data.

## Brand personality & voice

- Luxury, refined, minimal; premium fashion-brand tone.
- Currency currently EGP — user was asked whether to keep or switch; unresolved.

## Visual design & UX direction

- Elegant dark-and-cream luxury palette; clean/refined typography; smooth entrance animations and subtle motion throughout.
- Sticky top nav with Men/Women/Kids/Sale links plus functional Search, Favorites (Wishlist), and Cart icons with live item counters.
- Full-width hero with high-res fashion imagery and prominent "Shop Now" CTA.
- Responsive product grid: hover reveals alternative product photo; card shows price, sale badge, quick-add, and size picker (S, M, L, XL; kids sizes for kids items).
- Dynamic filters (sidebar/top): size, color, price range, category; plus quick-access search.
- Product Details: photo gallery, size and color selection, related pieces. Cart as drawer.
- Full mobile/tablet responsiveness; zero console errors is a quality bar.

## Decisions, constraints & rationale

- Removed all laptop-era content: old SQL scripts (MacBook pricing), Arabic pricing notes, laptop images in uploads, stale docs/comments.
- Database was empty (0-byte); rebuilt and seeded with 40+ luxury clothing products (~1/3 on sale) with real licensed fashion photography, fabrics, care details, stock.
- Schema extended: clothing sizes, color names, second photo per product, "compare at" price for was/now sale display.
- Cart and orders persist the chosen size so the owner knows what to ship.
- Admin dashboard extended to manage the new fields (sizes, colors, sale prices).
- Fixed minor issues: unused Docker dependency, Python cache hygiene, sample-image fallback pointing to a clothing photo.
- Supabase connection exists but is intentionally unused; local DB is the proven setup.

## Open questions & assumptions

- Currency: stay with EGP or switch for luxury positioning — awaiting user decision.
- Assumed sale pricing via "compare at" field is sufficient; no dedicated campaign/promo system requested yet.