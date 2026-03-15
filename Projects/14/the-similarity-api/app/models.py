"""Pydantic models for data-integration endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class CatalogItem(BaseModel):
    asset_class: str
    symbol: str
    timeframe: str
    source: str
    path: str
    start_timestamp: str
    end_timestamp: str
    row_count: int
    last_updated_at: str


class CatalogResponse(BaseModel):
    datasets: list[CatalogItem]


class DatasetSeriesResponse(BaseModel):
    dataset_id: str
    column: str
    values: list[float]
    dates: list[str]
    row_count: int
