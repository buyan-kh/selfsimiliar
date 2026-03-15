"""Bridge between the-similarity-data package and the API."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

_DATA_ROOT = Path(
    os.getenv(
        "THE_SIMILARITY_DATA_ROOT",
        str(Path(__file__).resolve().parent.parent.parent / "the-similarity-data"),
    )
)

_DATASET_ID_RE = re.compile(r"^[a-z_]+/[a-z0-9_]+/[a-z0-9]+$")


def _catalog_path() -> Path:
    return _DATA_ROOT / "manifests" / "catalog.json"


def load_catalog() -> list[dict]:
    """Read catalog.json and return the list of dataset metadata dicts."""
    path = _catalog_path()
    if not path.exists():
        logger.warning("Catalog file not found at %s", path)
        return []
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        return data.get("datasets", [])
    except (json.JSONDecodeError, KeyError):
        logger.exception("Corrupt catalog JSON at %s", path)
        return []


def validate_dataset_id(dataset_id: str) -> Path:
    """Validate *dataset_id* against the catalog whitelist.

    Returns the absolute Path to the parquet file.
    Raises ``ValueError`` on any validation failure.
    """
    if not _DATASET_ID_RE.match(dataset_id):
        raise ValueError(
            f"Invalid dataset_id format: '{dataset_id}'. "
            "Expected '{asset_class}/{symbol}/{timeframe}'."
        )

    catalog = load_catalog()
    valid_ids = {
        f"{d['asset_class']}/{d['symbol']}/{d['timeframe']}": d.get("path")
        for d in catalog
    }

    if dataset_id not in valid_ids:
        raise ValueError(f"Dataset '{dataset_id}' not found in catalog.")

    parquet_path = _DATA_ROOT / valid_ids[dataset_id]
    if not parquet_path.exists():
        raise ValueError(
            f"Parquet file for '{dataset_id}' not found at {parquet_path}."
        )

    return parquet_path


def load_series(
    dataset_id: str,
    column: str = "close",
    start_date: str | None = None,
    end_date: str | None = None,
    max_points: int = 10_000,
) -> tuple[list[float], list[str]]:
    """Load a single column from a dataset parquet file.

    Returns ``(values, dates)`` where *values* is a list of floats and
    *dates* is a list of ISO-formatted timestamp strings.
    """
    parquet_path = validate_dataset_id(dataset_id)
    df = pd.read_parquet(parquet_path)

    # Identify the timestamp column (first datetime-like column or 'timestamp')
    ts_col: str | None = None
    for candidate in ("timestamp", "date", "datetime"):
        if candidate in df.columns:
            ts_col = candidate
            break
    if ts_col is None:
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                ts_col = col
                break
    if ts_col is None:
        raise ValueError(f"No timestamp column found in '{dataset_id}'.")

    if column not in df.columns:
        raise ValueError(
            f"Column '{column}' not found in '{dataset_id}'. "
            f"Available: {list(df.columns)}"
        )

    df[ts_col] = pd.to_datetime(df[ts_col])
    df = df.sort_values(ts_col)

    if start_date is not None:
        df = df[df[ts_col] >= pd.Timestamp(start_date)]
    if end_date is not None:
        df = df[df[ts_col] <= pd.Timestamp(end_date)]

    # Cap at max_points (keep most recent)
    if len(df) > max_points:
        df = df.tail(max_points)

    values = df[column].astype(float).tolist()
    dates = df[ts_col].dt.strftime("%Y-%m-%dT%H:%M:%S").tolist()

    return values, dates
