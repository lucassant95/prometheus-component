"""Prometheus metrics component: owns a registry, create-or-get collectors, /metrics route."""

from collections.abc import Sequence

from fastapi import APIRouter, FastAPI, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_fastapi_instrumentator import Instrumentator
from python_components import Component

_Collector = Counter | Gauge | Histogram


class Metrics(Component):
    """Owns a private Prometheus registry and hands out create-or-get collectors.

    Counters should be requested with the ``_total`` suffix (e.g. ``"foo_total"``):
    ``prometheus_client`` strips and re-appends the suffix internally, so a second,
    differently-named registration that aliases to the same sample name (e.g.
    ``"foo"`` after ``"foo_total"`` was already registered) raises ``ValueError``
    from the underlying registry itself, not from this component. Repeated
    ``histogram()`` calls for a name that already exists return the FIRST
    registration; a later call with different ``buckets`` silently reuses the
    original buckets rather than raising or replacing them. The same "first call
    wins" rule applies to ``labelnames``/``documentation`` on a cache hit: they
    are NOT compared against the existing collector, so a second call site that
    requests the same name with different ``labelnames`` silently gets back the
    first collector and only fails later, at ``.labels()`` time, with a
    ``ValueError`` about the label mismatch.
    """

    def __init__(self, namespace: str = ""):
        """Initialize an empty, private collector registry.

        Args:
            namespace: Optional prefix applied to every collector's sample name.
        """
        super().__init__()
        self.namespace = namespace
        self.registry = CollectorRegistry()
        self._collectors: dict[str, _Collector] = {}
        self._instrumented = False

    def start(self) -> None:  # lifecycle no-op: all state is built in __init__
        """No-op: the registry and collectors are already live after __init__."""

    def shutdown(self) -> None:
        """No-op: the registry holds no external resources to release."""

    def counter(
        self, name: str, documentation: str, labelnames: Sequence[str] = ()
    ) -> Counter:
        """Create or fetch a `Counter`. See class docstring for the `_total` suffix note."""
        return self._get_or_create(Counter, name, documentation, labelnames)

    def gauge(
        self, name: str, documentation: str, labelnames: Sequence[str] = ()
    ) -> Gauge:
        """Create or fetch a `Gauge` with the given name and labels."""
        return self._get_or_create(Gauge, name, documentation, labelnames)

    def histogram(
        self,
        name: str,
        documentation: str,
        labelnames: Sequence[str] = (),
        buckets: Sequence[float] | None = None,
    ) -> Histogram:
        """Create or fetch a `Histogram`.

        See class docstring: an existing registration wins over a later, different
        `buckets` argument — the first call's buckets are what stick.
        """
        kwargs = {} if buckets is None else {"buckets": buckets}
        return self._get_or_create(Histogram, name, documentation, labelnames, **kwargs)

    def _get_or_create(
        self,
        cls: type[_Collector],
        name: str,
        documentation: str,
        labelnames: Sequence[str],
        **kwargs,
    ) -> _Collector:
        """Return the cached collector for `name`, creating it on first use.

        Raises:
            TypeError: If a collector already exists under `name` but is an
                instance of a different class than `cls`.
        """
        existing = self._collectors.get(name)
        if existing is not None:
            if not isinstance(existing, cls):
                raise TypeError(
                    f"collector '{name}' already registered as "
                    f"{type(existing).__name__}, requested as {cls.__name__}"
                )
            return existing

        collector = cls(
            name,
            documentation,
            labelnames=labelnames,
            namespace=self.namespace,
            registry=self.registry,
            **kwargs,
        )
        self._collectors[name] = collector
        return collector

    def instrument(self, app: FastAPI) -> None:
        """Add HTTP metrics middleware to `app`.

        Build-time only: middleware cannot be added after the app has started
        handling requests. Call at most once per `Metrics` instance.

        A second call is always broken with a shared registry: `Instrumentator`
        catches the duplicated-timeseries `ValueError` from re-registering the
        default HTTP metrics internally, so it does NOT raise — it silently
        installs a middleware on the second app that records nothing. That
        failure mode is invisible (no exception, no log), so this method
        guards against it explicitly instead of relying on the library's
        swallowed error.

        Raises:
            RuntimeError: If called more than once on the same instance.
        """
        if self._instrumented:
            raise RuntimeError(
                "Metrics.instrument() was already called on this instance; a second "
                "call would share this registry with another app and silently record "
                "nothing for it (prometheus-fastapi-instrumentator swallows the "
                "duplicated-timeseries error). Use a separate Metrics instance per app."
            )
        Instrumentator(
            registry=self.registry, excluded_handlers=["/metrics"]
        ).instrument(app)
        # NO .expose() — the /metrics route is owned by routes() below.
        self._instrumented = True

    def routes(self) -> APIRouter:
        """RouteProvider hook (fastapi-component auto-includes this); pre-start safe."""
        router = APIRouter(tags=["metrics"])

        @router.get("/metrics")
        def serve_metrics() -> Response:
            return Response(
                content=generate_latest(self.registry), media_type=CONTENT_TYPE_LATEST
            )

        return router

    def get_status(self) -> dict:
        """Return a status snapshot: namespace and the sorted collector names."""
        return {"namespace": self.namespace, "collectors": sorted(self._collectors)}
