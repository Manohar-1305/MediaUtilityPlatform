import hashlib
import json
import logging
import os

import redis


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


redis_client = redis.Redis(
    host=os.getenv("REDIS_HOST", "redis"),
    port=int(os.getenv("REDIS_PORT", "6379")),
    db=int(os.getenv("REDIS_DB", "0")),
    password=os.getenv("REDIS_PASSWORD") or None,
    decode_responses=False,
    socket_connect_timeout=5,
    socket_timeout=10,
    health_check_interval=30,
)

CACHE_TTL = int(os.getenv("REDIS_CACHE_TTL", "3600"))

# Default maximum cached output: 500 MB
CACHE_MAX_BYTES = int(
    os.getenv("REDIS_CACHE_MAX_BYTES", "524288000")
)


def cache_key(service, file_bytes, settings=None):
    digest = hashlib.sha256()

    digest.update(service.encode("utf-8"))
    digest.update(b"\0")
    digest.update(file_bytes)
    digest.update(b"\0")
    digest.update(
        json.dumps(
            settings or {},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )

    return f"media-tools:{service}:conversion:{digest.hexdigest()}"


def cache_get(key):
    try:
        cached_data = redis_client.get(key)

        if cached_data is not None:
            logger.info("Redis cache HIT: %s", key)
        else:
            logger.info("Redis cache MISS: %s", key)

        return cached_data

    except redis.RedisError:
        logger.exception("Redis cache read failed")
        return None


def cache_set(key, output_bytes):
    output_size = len(output_bytes)

    if output_size > CACHE_MAX_BYTES:
        logger.warning(
            "Redis cache skipped: output size %s bytes exceeds limit %s bytes",
            output_size,
            CACHE_MAX_BYTES,
        )
        return False

    try:
        redis_client.setex(
            key,
            CACHE_TTL,
            output_bytes,
        )

        logger.info(
            "Redis cache stored: %s (%s bytes, TTL %s seconds)",
            key,
            output_size,
            CACHE_TTL,
        )

        return True

    except redis.RedisError:
        logger.exception("Redis cache write failed")
        return False


def cache_delete(key):
    try:
        redis_client.delete(key)
        return True

    except redis.RedisError:
        logger.exception("Redis cache delete failed")
        return False


def redis_health():
    try:
        redis_client.ping()
        return True

    except redis.RedisError:
        logger.exception("Redis connection failed")
        return False
