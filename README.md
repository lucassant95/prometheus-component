# prometheus-component

A Prometheus metrics component for [python-components](https://github.com/lucassant95/python-components):
each instance owns a private `CollectorRegistry`, hands out create-or-get
`counter()` / `gauge()` / `histogram()` collectors, serves its own `/metrics`
route, and can instrument a FastAPI app's HTTP traffic in one call.

No global state and no shared default registry: two `Metrics` instances never
see each other's collectors, so tests and multi-app setups stay isolated by
construction.

```bash
pip install prometheus-component
```

Requires Python >= 3.11, `fastapi >= 0.115`, `prometheus-client >= 0.8`,
`prometheus-fastapi-instrumentator >= 7.1` and `python-components >= 0.4, < 0.5`.

## Usage

### 1. Standalone FastAPI

```python
from fastapi import FastAPI
from prometheus_component import Metrics

metrics = Metrics(namespace="myapp")

app = FastAPI()
metrics.instrument(app)  # build time, before the app serves traffic
app.include_router(metrics.routes())

jobs_processed = metrics.counter(
    "jobs_processed_total", "Jobs processed", labelnames=["outcome"]
)
jobs_processed.labels(outcome="success").inc()
```

`GET /metrics` now serves both the domain counter
(`myapp_jobs_processed_total`) and the HTTP metrics
(`http_requests_total{handler=...}`) from the same private registry.

`instrument()` deliberately does NOT call the instrumentator's `.expose()` —
the `/metrics` route is owned by `routes()`, and `/metrics` itself is
excluded from HTTP instrumentation so scraping it doesn't pollute its own
request counts.

### 2. With fastapi-component

```python
from python_components import System
from fastapi_component import create_app
from prometheus_component import Metrics

system = System({"metrics": Metrics(namespace="myapp").using([])})

app = create_app(
    system,
    configure=lambda app: system.get_component("metrics").instrument(app),
)
```

`routes()` is auto-included via the duck-typed `RouteProvider` protocol
(`component_routes=True` by default) — no explicit `routers=` entry needed,
and [fastapi-component](https://github.com/lucassant95/fastapi-component) is
not a dependency of this package.

### 3. Create-or-get collectors

```python
from prometheus_component import Metrics

metrics = Metrics()

first = metrics.counter("foo_total", "doc")
second = metrics.counter("foo_total", "doc")
assert first is second
```

Repeated requests for the same name return the identical collector.
Requesting an existing name as a different type (e.g. `gauge("foo_total", ...)`
after a `counter()` call) raises `TypeError`. `namespace` prefixes every
sample name. `get_status()` returns `{"namespace": ..., "collectors": [...]}`
with the sorted collector names. Two `Metrics` instances have fully isolated
registries — nothing is shared between them.

## Semantics and caveats

- Request counters with the `_total` suffix (e.g. `"foo_total"`):
  `prometheus_client` strips/re-appends it internally, so a later
  differently-spelled registration aliasing the same sample name raises
  `ValueError` from the registry.
- First registration wins on a cache hit: later calls with different
  `buckets`, `labelnames` or `documentation` silently get the original
  collector; a label mismatch only surfaces later, at `.labels()` time.
- `instrument()` may be called at most once per instance — a second call
  raises `RuntimeError`, because the instrumentator otherwise silently
  swallows the duplicated-timeseries error and records nothing for the
  second app. Use one `Metrics` instance per app.
- Single-process only: the registry is in-process and there is no
  `prometheus_client` multiprocess-mode support — with multiple workers, each
  process exposes its own registry.

## Development

```bash
uv sync
uv run pytest
uv run ruff format --check . && uv run ruff check .
```

## License

MIT
