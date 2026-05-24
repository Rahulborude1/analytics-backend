"""Query specification and result schemas — the structured query language.

A `QuerySpec` is a JSON description of an analytics query. The query engine
compiles it into parameterized SQLAlchemy, so dashboards never run raw SQL and
there is no injection surface.
"""

import enum
from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class Measure(enum.StrEnum):
    """What a query computes."""

    COUNT = "count"    # number of matching events
    UNIQUE = "unique"  # distinct `distinct_id` count
    SUM = "sum"        # sum of a numeric property
    AVG = "avg"        # average of a numeric property


class FilterOperator(enum.StrEnum):
    """Comparison operators available to a query filter."""

    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    CONTAINS = "contains"


class Interval(enum.StrEnum):
    """Time-bucket granularity for a time-series query."""

    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class TimeRange(enum.StrEnum):
    """The query window — a relative preset or an explicit custom range."""

    LAST_24H = "last_24h"
    LAST_7D = "last_7d"
    LAST_30D = "last_30d"
    LAST_90D = "last_90d"
    CUSTOM = "custom"


class QueryFilter(BaseModel):
    """A single filter on an event property."""

    property: str = Field(min_length=1, max_length=255)
    operator: FilterOperator
    value: bool | int | float | str


class QuerySpec(BaseModel):
    """A complete, structured analytics query over the events table."""

    measure: Measure = Measure.COUNT
    measure_property: str | None = Field(default=None, max_length=255)
    event_name: str | None = Field(default=None, max_length=255)
    filters: list[QueryFilter] = Field(default_factory=list, max_length=20)
    breakdown: str | None = Field(default=None, max_length=255)
    interval: Interval | None = None
    time_range: TimeRange = TimeRange.LAST_7D
    start: datetime | None = None
    end: datetime | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "QuerySpec":
        if self.measure in (Measure.SUM, Measure.AVG) and not self.measure_property:
            raise ValueError(
                "measure_property is required for 'sum' and 'avg' measures"
            )
        if self.time_range == TimeRange.CUSTOM and (
            self.start is None or self.end is None
        ):
            raise ValueError(
                "start and end are required when time_range is 'custom'"
            )
        if self.start and self.end and self.start >= self.end:
            raise ValueError("start must be before end")
        return self


class QueryDataPoint(BaseModel):
    """One point of a query result."""

    bucket: datetime | None = None  # set when the spec has an interval
    group: str | None = None        # set when the spec has a breakdown
    value: float


class QueryResult(BaseModel):
    """The outcome of executing a QuerySpec."""

    points: list[QueryDataPoint]
    cached: bool = False
    generated_at: datetime
