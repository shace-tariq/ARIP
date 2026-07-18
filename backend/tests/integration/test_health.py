"""Integration tests for the walking-skeleton HTTP surface."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]
    # Trace-ID middleware must stamp the response header.
    assert response.headers.get("X-Trace-ID")


def test_health_honours_inbound_trace_id(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "abc123"})

    assert response.headers.get("X-Trace-ID") == "abc123"
    assert response.json()["trace_id"] == "abc123"


def test_ready_reports_declared_checks(client: TestClient) -> None:
    response = client.get("/ready")

    assert response.status_code == 200
    assert "database" in response.json()["checks"]


def test_metrics_endpoint_exposed(client: TestClient) -> None:
    response = client.get("/metrics")

    assert response.status_code == 200
    assert "tip_" in response.text or "python_info" in response.text
