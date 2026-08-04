"""Prometheus metrics component for python-components.

A ``Metrics`` component that owns a private ``CollectorRegistry``, hands out
create-or-get ``Counter``/``Gauge``/``Histogram`` collectors, serves the
registry on a ``/metrics`` route via ``routes()`` (auto-included by
fastapi-component's RouteProvider discovery), and instruments a FastAPI
app's HTTP traffic via prometheus-fastapi-instrumentator.
"""

from prometheus_component.metrics import Metrics

__version__ = "0.1.0"

__all__ = ["Metrics"]
