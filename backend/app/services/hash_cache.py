import json
from typing import Any
import xxhash
from redis.asyncio import Redis


def compute_payload_hash(task_type: str, payload: dict[str, Any]) -> str:
    """Genera un hash determinístico ultrarrápido (xxh64) para caché y deduplicación O(1)."""
    canonical = json.dumps(
        {"task_type": task_type, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return xxhash.xxh64(canonical.encode("utf-8")).hexdigest()


async def get_cached_result(redis: Redis, cache_key: str) -> dict[str, Any] | None:
    raw = await redis.get(f"cache:{cache_key}")
    if not raw:
        return None
    return json.loads(raw)


async def set_cached_result(
    redis: Redis,
    cache_key: str,
    result: dict[str, Any],
    ttl_seconds: int = 3600,
) -> None:
    await redis.set(f"cache:{cache_key}", json.dumps(result, default=str), ex=ttl_seconds)
