"""Cálculos de domínio meteorológico (consenso por mediana, vento por modelo, resumos)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from buri_tempo.config import MODEL_PRODUCTS, MODEL_VARIABLES
from buri_tempo.time_utils import (
    classify_temporal_relation,
    format_utc,
    local_date_key,
    local_interval_label,
    local_time_label,
    parse_utc,
)

WIND_SECTORS = ("N", "NE", "L", "SE", "S", "SO", "O", "NO")


def wind_sector(degrees: float | None) -> str | None:
    if degrees is None or not math.isfinite(degrees):
        return None
    normalized = degrees % 360.0
    index = int(((normalized + 22.5) % 360.0) // 45.0)
    return WIND_SECTORS[index]


def median_exact(values: list[float]) -> float | None:
    """Mediana escalar exata sem arredondamento intermediário."""
    clean = sorted(v for v in values if v is not None and math.isfinite(v))
    if not clean:
        return None
    n = len(clean)
    mid = n // 2
    if n % 2 == 1:
        return float(clean[mid])
    return float((clean[mid - 1] + clean[mid]) / 2.0)


def _coverage_label(count: int) -> str:
    if count >= 4:
        return "full"
    if count >= 2:
        return "partial"
    if count == 1:
        return "single"
    return "unavailable"


def compute_hourly_consensus(
    valid_at_utc: str,
    model_rows: dict[str, dict[str, float | None]],
    auto_row: dict[str, float | None] | None,
    reference_utc: datetime,
    is_first_ongoing_window: bool = False,
) -> dict[str, Any]:
    """Calcula consenso de uma hora a partir APENAS dos snapshots do mesmo ciclo.

    - `auto` nunca entra na mediana dos 4 modelos.
    - Direção do vento (`wind_direction_10m`) nunca usa mediana angular.
    - `null` nunca é convertido para `0`.
    """
    valid_dt = parse_utc(valid_at_utc)
    scalars: dict[str, dict[str, Any]] = {}
    precip_detail: dict[str, Any] = {}

    for var in MODEL_VARIABLES:
        if var == "wind_direction_10m":
            continue
        values_by_model: dict[str, float | None] = {}
        available: list[float] = []
        participants: list[str] = []
        for product in MODEL_PRODUCTS:
            row = model_rows.get(product)
            raw = row.get(var) if row else None
            val = float(raw) if raw is not None and math.isfinite(raw) else None
            values_by_model[product] = val
            if val is not None:
                available.append(val)
                participants.append(product)

        med = median_exact(available)
        entry: dict[str, Any] = {
            "variable": var,
            "median": med,
            "min": min(available) if available else None,
            "max": max(available) if available else None,
            "count": len(available),
            "participants": participants,
            "coverage": _coverage_label(len(available)),
            "valuesByModel": values_by_model,
        }
        if var == "precipitation":
            wet_models = [
                p for p in MODEL_PRODUCTS if values_by_model[p] is not None and values_by_model[p] > 0.0
            ]
            entry["wetModelsCount"] = len(wet_models)
            entry["wetModels"] = wet_models
            entry["medianIsZeroWithWetModel"] = med == 0.0 and len(wet_models) > 0
            precip_detail = entry
        else:
            scalars[var] = entry

    # Direção do vento por modelo (sem mediana angular)
    wind_entries: list[dict[str, Any]] = []
    avail_wind = 0
    all_calm = True
    for product in MODEL_PRODUCTS:
        row = model_rows.get(product)
        deg_raw = row.get("wind_direction_10m") if row else None
        spd_raw = row.get("wind_speed_10m") if row else None
        deg = float(deg_raw) if deg_raw is not None and math.isfinite(deg_raw) else None
        spd = float(spd_raw) if spd_raw is not None and math.isfinite(spd_raw) else None
        is_calm = spd is not None and spd < 1.0
        if deg is not None:
            avail_wind += 1
        if not is_calm:
            all_calm = False
        wind_entries.append(
            {
                "product": product,
                "degrees": deg,
                "sector": wind_sector(deg),
                "speedKmh": spd,
                "isCalm": is_calm,
            }
        )

    # Probabilidade automática isolada
    prob_raw = auto_row.get("precipitation_probability") if auto_row else None
    prob_val = float(prob_raw) if prob_raw is not None and math.isfinite(prob_raw) else None

    interval_start = format_utc(valid_dt.replace(microsecond=0) - _ONE_HOUR)
    temporal_instant = classify_temporal_relation(valid_dt, reference_utc, False)
    temporal_interval = classify_temporal_relation(valid_dt, reference_utc, True)

    return {
        "validAtUtc": format_utc(valid_dt),
        "intervalStartUtc": interval_start,
        "intervalEndUtc": format_utc(valid_dt),
        "localDateKey": local_date_key(valid_dt, is_precipitation_end=False),
        "precipLocalDateKey": local_date_key(valid_dt, is_precipitation_end=True),
        "localTimeLabel": local_time_label(valid_dt),
        "intervalLabel": local_interval_label(valid_dt),
        "isFirstOngoingWindow": is_first_ongoing_window,
        "temporalRelation": temporal_instant,
        "precipTemporalRelation": temporal_interval,
        "precipitation": precip_detail,
        "precipitationProbability": {
            "value": prob_val,
            "source": "auto",
            "status": "ok" if prob_val is not None else "unavailable",
        },
        "scalars": scalars,
        "windDirection": {
            "variable": "wind_direction_10m",
            "entries": wind_entries,
            "availableCount": avail_wind,
            "allCalm": avail_wind > 0 and all_calm,
            "note": "Direção exibida por modelo; mediana angular não é calculada.",
        },
    }


from datetime import timedelta as _timedelta  # noqa: E402

_ONE_HOUR = _timedelta(hours=1)


def compute_publication_summary(hours: list[dict[str, Any]]) -> dict[str, Any]:
    """Resumo compacto salvo na publicação para listagem rápida e reprodutibilidade."""
    if not hours:
        return {
            "hoursCount": 0,
            "tempMinMedian": None,
            "tempMaxMedian": None,
            "precipTotalMedianMm": None,
            "maxProbabilityPct": None,
            "firstValidAtUtc": None,
            "lastValidAtUtc": None,
            "hasPartialWindow": False,
        }

    temps = [
        h["scalars"]["temperature_2m"]["median"]
        for h in hours
        if h.get("scalars", {}).get("temperature_2m", {}).get("median") is not None
    ]
    precip_vals = [
        h["precipitation"]["median"]
        for h in hours
        if h.get("precipitation", {}).get("median") is not None
    ]
    probs = [
        h["precipitationProbability"]["value"]
        for h in hours
        if h.get("precipitationProbability", {}).get("value") is not None
    ]
    has_partial = any(h.get("precipTemporalRelation") == "ongoing" for h in hours)

    return {
        "hoursCount": len(hours),
        "tempMinMedian": min(temps) if temps else None,
        "tempMaxMedian": max(temps) if temps else None,
        "precipTotalMedianMm": sum(precip_vals) if precip_vals else None,
        "maxProbabilityPct": max(probs) if probs else None,
        "firstValidAtUtc": hours[0]["validAtUtc"],
        "lastValidAtUtc": hours[-1]["validAtUtc"],
        "hasPartialWindow": has_partial,
    }
