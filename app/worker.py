import json
import os
import signal
import time
from datetime import datetime, timezone

from redis import Redis

from app.config import QUEUE_NAME, REDIS_URL


running = True


def stop_worker(signum, frame):
    global running
    running = False


signal.signal(signal.SIGINT, stop_worker)
signal.signal(signal.SIGTERM, stop_worker)


def process_order(redis: Redis, raw_job: str) -> None:
    job = json.loads(raw_job)
    order_id = job["id"]

    redis.hset(
        f"order:{order_id}",
        mapping={
            "status": "processing",
            "started_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    print(f"[worker] processando pedido {order_id}: {job['payload']}", flush=True)
    time.sleep(3)

    redis.hset(
        f"order:{order_id}",
        mapping={
            "status": "done",
            "finished_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    redis.incr("counter:orders:processed")
    print(f"[worker] pedido {order_id} finalizado", flush=True)


def main() -> None:
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    for attempt in range(10):
        try:
            redis.ping()
            break
        except Exception:
            if attempt == 9:
                raise
            time.sleep(1)

    print(
        f"[worker] aguardando jobs em {QUEUE_NAME} "
        f"(pid={os.getpid()}, redis={REDIS_URL})",
        flush=True,
    )

    while running:
        item = redis.brpop(QUEUE_NAME, timeout=5)
        if item is None:
            continue

        _, raw_job = item
        try:
            process_order(redis, raw_job)
        except Exception as exc:
            print(f"[worker] erro ao processar job: {exc}", flush=True)

    print("[worker] encerrado", flush=True)
    redis.close()


if __name__ == "__main__":
    main()
