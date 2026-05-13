import os


REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "30"))
QUEUE_NAME = os.getenv("QUEUE_NAME", "queue:orders")

RATE_LIMIT_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "10"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
