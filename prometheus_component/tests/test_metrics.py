"""Tests for the Metrics component — collector registry, /metrics route, instrumentation."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from prometheus_component import Metrics


class TestCollectors:
    def test_counter_registers_in_the_components_own_registry(self):
        metrics = Metrics()

        metrics.counter("foo_total", "doc").inc()

        assert metrics.registry.get_sample_value("foo_total") == 1

    def test_same_name_twice_returns_the_identical_object(self):
        metrics = Metrics()

        first = metrics.counter("foo_total", "doc")
        second = metrics.counter("foo_total", "doc")

        assert first is second

    def test_type_mismatch_for_an_existing_name_raises_type_error(self):
        metrics = Metrics()
        metrics.counter("x", "d")

        with pytest.raises(TypeError):
            metrics.gauge("x", "d")

    def test_namespace_prefixes_the_sample_name(self):
        metrics = Metrics(namespace="myapp")

        metrics.counter("foo_total", "doc").inc()

        assert metrics.registry.get_sample_value("myapp_foo_total") == 1

    def test_histogram_honors_custom_buckets(self):
        metrics = Metrics()

        metrics.histogram("x", "doc", buckets=(1, 10)).observe(5)

        assert metrics.registry.get_sample_value("x_bucket", {"le": "10.0"}) == 1
        assert metrics.registry.get_sample_value("x_bucket", {"le": "1.0"}) == 0

    def test_two_instances_have_isolated_registries(self):
        first = Metrics()
        second = Metrics()

        first.counter("foo_total", "doc").inc(3)
        second.counter("foo_total", "doc").inc(7)

        assert first.registry.get_sample_value("foo_total") == 3
        assert second.registry.get_sample_value("foo_total") == 7

    def test_labeled_counter_works_end_to_end(self):
        metrics = Metrics()

        metrics.counter("foo_total", "doc", labelnames=["env"]).labels(env="prod").inc()

        assert metrics.registry.get_sample_value("foo_total", {"env": "prod"}) == 1


class TestRoutes:
    def test_metrics_endpoint_reflects_collectors_created_after_include_router(self):
        metrics = Metrics()
        app = FastAPI()
        app.include_router(metrics.routes())
        metrics.counter("foo_total", "doc").inc()

        response = TestClient(app).get("/metrics")

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/plain")
        assert "foo_total 1.0" in response.text

    def test_routes_works_on_a_never_started_instance(self):
        metrics = Metrics()  # start() never called

        router = metrics.routes()

        assert any(route.path == "/metrics" for route in router.routes)


class TestInstrument:
    def test_instrument_pins_per_handler_labels_in_metrics_output(self):
        metrics = Metrics()
        app = FastAPI()

        @app.get("/dummy")
        def dummy():
            return {"ok": True}

        metrics.instrument(app)
        app.include_router(metrics.routes())
        client = TestClient(app)

        client.get("/dummy")
        response = client.get("/metrics")

        assert 'http_requests_total{handler="/dummy"' in response.text

    def test_second_instrument_call_raises_runtime_error(self):
        metrics = Metrics()
        app = FastAPI()

        metrics.instrument(app)

        with pytest.raises(RuntimeError):
            metrics.instrument(app)

    def test_metrics_endpoint_is_excluded_from_its_own_http_instrumentation(self):
        metrics = Metrics()
        app = FastAPI()

        @app.get("/dummy")
        def dummy():
            return {"ok": True}

        metrics.instrument(app)
        app.include_router(metrics.routes())
        client = TestClient(app)

        client.get("/dummy")
        client.get("/metrics")
        response = client.get("/metrics")

        assert 'handler="/dummy"' in response.text
        assert 'handler="/metrics"' not in response.text


class TestLifecycle:
    def test_start_and_shutdown_are_callable_no_ops(self):
        metrics = Metrics()

        assert metrics.start() is None
        assert metrics.shutdown() is None

    def test_get_status_returns_namespace_and_sorted_collector_names(self):
        metrics = Metrics(namespace="myapp")
        metrics.gauge("b_gauge", "doc")
        metrics.counter("a_total", "doc")

        status = metrics.get_status()

        assert status == {"namespace": "myapp", "collectors": ["a_total", "b_gauge"]}
