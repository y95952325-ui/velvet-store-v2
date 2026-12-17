# NEXUS Commercial Package — Release Candidate

## Packaging changes
- Added a regular single-website license draft.
- Added buyer customization guide and Arabic test report.
- Rewrote the main README for commercial template buyers.
- Expanded ignore rules for secrets, caches, local environments, and runtime DB files.
- Removed Python bytecode and pytest cache artifacts from the distribution.
- Retained the sample catalog database; it contains 44 demo products and no orders/subscribers at packaging time.

## Not represented as completed
- Full pytest execution (environment lacked Flask/Werkzeug and network access).
- Real Paymob sandbox transaction and public webhook verification.
- Production hosting, load, backup restoration, and browser acceptance tests.
