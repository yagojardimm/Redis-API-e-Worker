import asyncio
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from app.config import (
    CACHE_TTL_SECONDS,
    QUEUE_NAME,
    RATE_LIMIT_MAX_REQUESTS,
    RATE_LIMIT_WINDOW_SECONDS,
    REDIS_URL,
)


redis: Redis | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    for attempt in range(10):
        try:
            await redis.ping()
            break
        except Exception:
            if attempt == 9:
                raise
            await asyncio.sleep(1)
    yield
    await redis.aclose()


app = FastAPI(
    title="Redis Async API & Worker",
    description="Cache, fila, contador e rate limiting usando Redis.",
    lifespan=lifespan,
)


def get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def redis_metrics_and_rate_limit(request: Request, call_next):
    if redis is None:
        return JSONResponse(status_code=503, content={"detail": "Redis indisponivel"})

    ip = get_client_ip(request)
    rate_key = f"rate:{ip}"

    pipe = redis.pipeline()
    pipe.incr("counter:requests:total")
    pipe.incr(f"counter:requests:path:{request.url.path}")
    pipe.incr(rate_key)
    total_requests, path_requests, ip_requests = await pipe.execute()

    if ip_requests == 1:
        await redis.expire(rate_key, RATE_LIMIT_WINDOW_SECONDS)

    remaining = max(RATE_LIMIT_MAX_REQUESTS - ip_requests, 0)

    if ip_requests > RATE_LIMIT_MAX_REQUESTS:
        ttl = await redis.ttl(rate_key)
        return JSONResponse(
            status_code=429,
            content={
                "detail": "Rate limit excedido",
                "limit": RATE_LIMIT_MAX_REQUESTS,
                "window_seconds": RATE_LIMIT_WINDOW_SECONDS,
                "retry_after_seconds": max(ttl, 0),
            },
            headers={
                "X-RateLimit-Limit": str(RATE_LIMIT_MAX_REQUESTS),
                "X-RateLimit-Remaining": "0",
                "Retry-After": str(max(ttl, 0)),
            },
        )

    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(RATE_LIMIT_MAX_REQUESTS)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    response.headers["X-Request-Count"] = str(total_requests)
    response.headers["X-Path-Request-Count"] = str(path_requests)
    return response


async def expensive_lookup(product_id: int) -> dict:
    await asyncio.sleep(1.5)
    return {
        "product_id": product_id,
        "name": f"Produto {product_id}",
        "price": round(19.9 + product_id * 3.17, 2),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/products/{product_id}")
async def get_product(product_id: int, response: Response):
    if redis is None:
        return JSONResponse(status_code=503, content={"detail": "Redis indisponivel"})

    cache_key = f"cache:product:{product_id}"
    started = time.perf_counter()
    cached = await redis.get(cache_key)

    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        payload = json.loads(cached)
    else:
        response.headers["X-Cache"] = "MISS"
        payload = await expensive_lookup(product_id)
        await redis.set(cache_key, json.dumps(payload), ex=CACHE_TTL_SECONDS)

    payload["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
    payload["cache_ttl_seconds"] = CACHE_TTL_SECONDS
    return payload


@app.post("/orders")
async def create_order(order: dict):
    if redis is None:
        return JSONResponse(status_code=503, content={"detail": "Redis indisponivel"})

    order_id = str(uuid4())
    job = {
        "id": order_id,
        "payload": order,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    await redis.lpush(QUEUE_NAME, json.dumps(job))
    await redis.hset(
        f"order:{order_id}",
        mapping={
            "status": "queued",
            "created_at": job["created_at"],
            "payload": json.dumps(order),
        },
    )

    queue_size = await redis.llen(QUEUE_NAME)
    return {"order_id": order_id, "status": "queued", "queue_size": queue_size}


@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    if redis is None:
        return JSONResponse(status_code=503, content={"detail": "Redis indisponivel"})

    order = await redis.hgetall(f"order:{order_id}")
    if not order:
        return JSONResponse(status_code=404, content={"detail": "Pedido nao encontrado"})

    if "payload" in order:
        order["payload"] = json.loads(order["payload"])
    return {"order_id": order_id, **order}


@app.get("/stats")
async def stats():
    if redis is None:
        return JSONResponse(status_code=503, content={"detail": "Redis indisponivel"})

    keys = await redis.keys("counter:requests:path:*")
    path_counts = {}
    if keys:
        values = await redis.mget(keys)
        path_counts = {
            key.replace("counter:requests:path:", "", 1): int(value or 0)
            for key, value in zip(keys, values, strict=False)
        }

    total = await redis.get("counter:requests:total")
    processed_orders = await redis.get("counter:orders:processed")
    queue_size = await redis.llen(QUEUE_NAME)
    return {
        "total_requests": int(total or 0),
        "processed_orders": int(processed_orders or 0),
        "requests_by_path": path_counts,
        "queue_size": queue_size,
        "rate_limit": {
            "max_requests": RATE_LIMIT_MAX_REQUESTS,
            "window_seconds": RATE_LIMIT_WINDOW_SECONDS,
        },
    }
