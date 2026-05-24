"""The query engine.

Compiles a structured `QuerySpec` into a parameterized SQLAlchemy aggregation
over the partitioned events table, executes it, and shapes the result. Results
are cached in Redis for a short TTL. Because the spec is structured and every
value is bound as a parameter, there is no SQL-injection surface.
"""

import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Numeric, Select, case, cast, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.exceptions import ValidationError
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.models.event import Event
from app.schemas.query import (
    FilterOperator,
    Measure,
    QueryDataPoint,
    QueryFilter,
    QueryResult,
    QuerySpec,
    TimeRange,
)

log = get_logger("app.query_engine")

# Only values matching this pattern are cast to numeric, so a stray
# non-numeric property value can never abort an aggregation.
_NUMERIC_RE = r"^-?[0-9]+(\.[0-9]+)?$"

_CACHE_PREFIX = "query"
_CACHE_TTL_SECONDS = 60

_RELATIVE_WINDOWS: dict[TimeRange, timedelta] = {
    TimeRange.LAST_24H: timedelta(hours=24),
    TimeRange.LAST_7D: timedelta(days=7),
    TimeRange.LAST_30D: timedelta(days=30),
    TimeRange.LAST_90D: timedelta(days=90),
}


class QueryEngine:
    """Compiles, caches, and runs structured analytics queries."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run(
        self, organization_id: UUID, spec: QuerySpec
    ) -> QueryResult:
        """Execute a query, returning a cached result when one is fresh."""
        cache_key = self._cache_key(organization_id, spec)
        cached = await self._cache_get(cache_key)
        if cached is not None:
            return cached

        statement = self._compile(organization_id, spec)
        rows = (await self.session.execute(statement)).all()
        result = QueryResult(
            points=self._shape(rows, spec),
            cached=False,
            generated_at=datetime.now(UTC),
        )
        await self._cache_set(cache_key, result)
        return result

    # --- compilation -------------------------------------------------------
    def _compile(self, organization_id: UUID, spec: QuerySpec) -> Select[Any]:
        start, end = self._resolve_window(spec)
        conditions: list[ColumnElement[bool]] = [
            Event.organization_id == organization_id,
            Event.timestamp >= start,
            Event.timestamp < end,
        ]
        if spec.event_name:
            conditions.append(Event.event_name == spec.event_name)
        conditions.extend(self._filter_condition(f) for f in spec.filters)

        selections: list[ColumnElement[Any]] = []
        groupings: list[ColumnElement[Any]] = []
        if spec.interval is not None:
            bucket = func.date_trunc(
                spec.interval.value, Event.timestamp
            ).label("bucket")
            selections.append(bucket)
            groupings.append(bucket)
        if spec.breakdown is not None:
            group = Event.properties[spec.breakdown].astext.label("group")
            selections.append(group)
            groupings.append(group)
        selections.append(self._measure_expr(spec).label("value"))

        statement = select(*selections).where(*conditions)
        if groupings:
            statement = statement.group_by(*groupings).order_by(*groupings)
        return statement

    def _measure_expr(self, spec: QuerySpec) -> ColumnElement[Any]:
        if spec.measure is Measure.COUNT:
            return func.count()
        if spec.measure is Measure.UNIQUE:
            return func.count(distinct(Event.distinct_id))
        # sum / avg over a numeric property (measure_property is validated)
        numeric = self._numeric(
            Event.properties[spec.measure_property].astext
        )
        if spec.measure is Measure.SUM:
            return func.coalesce(func.sum(numeric), 0.0)
        return func.coalesce(func.avg(numeric), 0.0)

    def _filter_condition(self, f: QueryFilter) -> ColumnElement[bool]:
        prop = Event.properties[f.property].astext
        if f.operator is FilterOperator.EQ:
            return prop == str(f.value)
        if f.operator is FilterOperator.NE:
            return prop != str(f.value)
        if f.operator is FilterOperator.CONTAINS:
            return prop.ilike(f"%{f.value}%")

        # Numeric comparisons.
        try:
            value = float(f.value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(
                f"Filter on '{f.property}' with operator "
                f"'{f.operator.value}' needs a numeric value."
            ) from exc
        numeric = self._numeric(prop)
        if f.operator is FilterOperator.GT:
            return numeric > value
        if f.operator is FilterOperator.GTE:
            return numeric >= value
        if f.operator is FilterOperator.LT:
            return numeric < value
        return numeric <= value  # LTE

    @staticmethod
    def _numeric(text_expr: ColumnElement[Any]) -> ColumnElement[Any]:
        """Cast a JSON text value to numeric, yielding NULL if non-numeric."""
        return case(
            (text_expr.op("~")(_NUMERIC_RE), cast(text_expr, Numeric)),
        )

    @staticmethod
    def _resolve_window(spec: QuerySpec) -> tuple[datetime, datetime]:
        if spec.time_range is TimeRange.CUSTOM:
            assert spec.start is not None and spec.end is not None  # validated
            return spec.start, spec.end
        now = datetime.now(UTC)
        return now - _RELATIVE_WINDOWS[spec.time_range], now

    @staticmethod
    def _shape(
        rows: Sequence[Any], spec: QuerySpec
    ) -> list[QueryDataPoint]:
        points: list[QueryDataPoint] = []
        for row in rows:
            mapping = row._mapping
            group = None
            if spec.breakdown is not None and mapping["group"] is not None:
                group = str(mapping["group"])
            raw_value = mapping["value"]
            points.append(
                QueryDataPoint(
                    bucket=mapping["bucket"] if spec.interval else None,
                    group=group,
                    value=float(raw_value) if raw_value is not None else 0.0,
                )
            )
        return points

    # --- caching (best-effort) --------------------------------------------
    @staticmethod
    def _cache_key(organization_id: UUID, spec: QuerySpec) -> str:
        digest = hashlib.sha256(spec.model_dump_json().encode()).hexdigest()
        return f"{_CACHE_PREFIX}:{organization_id}:{digest}"

    async def _cache_get(self, key: str) -> QueryResult | None:
        try:
            raw = await get_redis().get(key)
        except Exception:  # noqa: BLE001 — cache is best-effort
            log.warning("query_cache_read_failed", exc_info=True)
            return None
        if raw is None:
            return None
        result = QueryResult.model_validate_json(raw)
        result.cached = True
        return result

    async def _cache_set(self, key: str, result: QueryResult) -> None:
        try:
            await get_redis().set(
                key, result.model_dump_json(), ex=_CACHE_TTL_SECONDS
            )
        except Exception:  # noqa: BLE001 — cache is best-effort
            log.warning("query_cache_write_failed", exc_info=True)
