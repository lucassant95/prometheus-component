# Changelog

## 0.1.0 (2026-08-03)

Initial release, extracted from the Valley application.

- `Metrics` component: private `CollectorRegistry` per instance; create-or-get
  `counter()` / `gauge()` / `histogram()` with namespace support and a
  `TypeError` guard on collector-type mismatch.
- `routes()` — `/metrics` router; compatible with fastapi-component's
  `RouteProvider` auto-inclusion.
- `instrument(app)` — HTTP metrics via prometheus-fastapi-instrumentator into
  the private registry, `/metrics` excluded; a second call raises
  `RuntimeError`.
- `get_status()` — namespace + sorted collector names.
