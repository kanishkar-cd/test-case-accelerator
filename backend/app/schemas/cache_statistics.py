"""API response schemas for Redis cache observability."""

from pydantic import BaseModel


class StageCacheStatistics(BaseModel):
    """Cache counters and calculated latency for one pipeline stage."""

    cache_hits: int
    cache_misses: int
    cache_hit_ratio: float
    cache_writes: int
    cache_deletes: int
    cache_errors: int
    cache_evictions: int
    average_read_latency_ms: float
    average_write_latency_ms: float


class RedisDiagnostics(BaseModel):
    """Sanitized Redis connection and optional server information."""

    connected: bool
    ping_latency_ms: float | None
    server_version: str | None
    memory_usage_bytes: int | None
    connected_clients: int | None
    error: str | None


class CacheStatisticsResponse(BaseModel):
    """Stage-specific cache metrics and aggregate Redis diagnostics."""

    stage3: StageCacheStatistics
    stage4: StageCacheStatistics
    stage5: StageCacheStatistics
    stage6: StageCacheStatistics
    overall_hit_ratio: float
    cache_evictions: int
    redis: RedisDiagnostics
