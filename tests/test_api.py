import os
import pytest
from fastapi.testclient import TestClient
from redis import Redis as SyncRedis

os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("RATE_LIMIT_MAX_REQUESTS", "10")
os.environ.setdefault("RATE_LIMIT_WINDOW_SECONDS", "60")

from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def flush_redis():
    client = SyncRedis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    client.flushdb()
    yield
    client.flushdb()
    client.close()


def test_health_check():
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json() == {"status": "ok"}
        assert "X-RateLimit-Limit" in res.headers


def test_cache_aside_miss_then_hit(monkeypatch):
    async def fast_lookup(product_id: int) -> dict:
        return {
            "product_id": product_id,
            "name": f"Produto {product_id}",
            "price": 23.07,
            "generated_at": "2026-01-01T00:00:00+00:00",
        }

    monkeypatch.setattr("app.main.expensive_lookup", fast_lookup)

    with TestClient(app) as client:
        first = client.get("/products/1")
        assert first.status_code == 200
        assert first.headers["X-Cache"] == "MISS"

        second = client.get("/products/1")
        assert second.status_code == 200
        assert second.headers["X-Cache"] == "HIT"
        assert second.json()["product_id"] == 1


def test_order_queue_and_lookup():
    with TestClient(app) as client:
        create_res = client.post(
            "/orders",
            json={"cliente": "Ana", "produto": "Livro", "quantidade": 2},
        )
        assert create_res.status_code == 200
        body = create_res.json()
        assert body["status"] == "queued"
        assert body["queue_size"] == 1

        order_id = body["order_id"]
        get_res = client.get(f"/orders/{order_id}")
        assert get_res.status_code == 200
        assert get_res.json()["status"] == "queued"
        assert get_res.json()["payload"]["produto"] == "Livro"


def test_rate_limit_exceeded_returns_429():
    with TestClient(app) as client:
        for _ in range(10):
            res = client.get("/health", headers={"X-Forwarded-For": "10.0.0.99"})
            assert res.status_code == 200

        blocked = client.get("/health", headers={"X-Forwarded-For": "10.0.0.99"})
        assert blocked.status_code == 429
        assert blocked.headers["X-RateLimit-Remaining"] == "0"
        assert "Retry-After" in blocked.headers


def test_stats_endpoint():
    with TestClient(app) as client:
        client.get("/health")
        res = client.get("/stats")
        assert res.status_code == 200
        data = res.json()
        assert data["total_requests"] >= 2
        assert "rate_limit" in data
