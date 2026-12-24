"""Diário de chuva: leitura manual do pluviômetro comparada com os modelos.

Regras:
- Uma leitura por dia e ponto, às 7h locais, referente às 24 h anteriores.
- A leitura fica em `observations` (24 h), com revisões imutáveis; nada é dividido em horas.
- A previsão comparada já estava disponível quando o período começou, e há no máximo 24 h.
- Modelo sem as 24 horas completas fica sem total (`None`), nunca com zero.
- O ranking usa só os dias em que os 4 modelos têm total, para todos enfrentarem os mesmos dias.
"""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, time, timedelta
from statistics import median
from typing import Any

from buri_tempo.config import MODEL_PRODUCTS, POINTS
from buri_tempo.storage import Repository
from buri_tempo.time_utils import LOCAL_TZ, format_utc, parse_utc, utc_now
from buri_tempo.verification import compute_metrics_from_pairs

SOURCE_ID = "diario-manual"
READING_TIME_LOCAL = time(7, 0)
PERIOD = timedelta(hours=24)
MAX_FORECAST_AGE = timedelta(hours=24)
MAX_DAILY_MM = 500.0
RAIN_DAY_MM = 1.0
MIN_COMPARED_DAYS = 20


class RainDiaryValidationError(ValueError):
    """Leitura inválida (HTTP 422)."""


def _period_for(date_iso: str) -> tuple[datetime, datetime]:
    try:
        day = datetime.strptime(date_iso, "%Y-%m-%d").date()
    except (TypeError, ValueError) as exc:
        raise RainDiaryValidationError("Data inválida. Use AAAA-MM-DD.") from exc
    end = datetime.combine(day, READING_TIME_LOCAL, tzinfo=LOCAL_TZ)
    return end - PERIOD, end


def _parse_mm(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
        raise RainDiaryValidationError("Informe a chuva em milímetros, como número.")
    if not 0 <= raw <= MAX_DAILY_MM:
        raise RainDiaryValidationError(f"A chuva deve estar entre 0 e {MAX_DAILY_MM:.0f} mm.")
    return float(raw)


class RainDiaryService:
    """Registra leituras e compara cada uma com o total previsto por modelo."""

    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def save_reading(
        self, point_id: str, date_iso: str, mm: float | None, now_utc: datetime | None = None
    ) -> dict[str, Any]:
        """Cria ou corrige a leitura do dia; `mm=None` a remove, preservando o histórico."""
        self._require_point(point_id)
        value = _parse_mm(mm)
        start, end = _period_for(date_iso)
        now = now_utc or utc_now()
        if end > now:
            raise RainDiaryValidationError("O período desta leitura ainda não terminou (fecha às 7h).")

        self.repo.migrate()
        now_str = format_utc(now)
        quality = "missing" if value is None else "valid"
        raw = None if value is None else str(mm)
        station_id = self._station_id(point_id)
        key = f"{SOURCE_ID}|{point_id}|{date_iso}"
        conn = self.repo.connect()
        try:
            with conn:
                existing = conn.execute(
                    "SELECT id, value, current_revision FROM observations WHERE logical_key = ?", (key,)
                ).fetchone()
                if value is None and (existing is None or existing["value"] is None):
                    raise RainDiaryValidationError("Não há leitura nessa data para remover.")
                if existing is None:
                    self._ensure_station(conn, point_id, now_str)
                    revision = 1
                    obs_id = conn.execute(
                        """
                        INSERT INTO observations (
                            logical_key, station_id, variable, observed_at_utc,
                            interval_start_utc, interval_end_utc, value, unit,
                            raw_value, raw_unit, quality, current_revision, imported_at_utc
                        ) VALUES (?, ?, 'precipitation', ?, ?, ?, ?, 'mm', ?, 'mm', ?, 1, ?)
                        """,
                        (
                            key, station_id, format_utc(end), format_utc(start), format_utc(end),
                            value, raw, quality, now_str,
                        ),
                    ).lastrowid
                elif existing["value"] == value:
                    return self._diary(conn, point_id)
                else:
                    obs_id = existing["id"]
                    revision = int(existing["current_revision"]) + 1
                    conn.execute(
                        """
                        UPDATE observations
                        SET value = ?, raw_value = ?, quality = ?, current_revision = ?, imported_at_utc = ?
                        WHERE id = ?
                        """,
                        (value, raw, quality, revision, now_str, obs_id),
                    )
                conn.execute(
                    """
                    INSERT INTO observation_revisions (
                        observation_id, revision, value, raw_value, quality, change_reason, recorded_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obs_id, revision, value, raw, quality,
                        "manual_entry" if revision == 1 else
                        "manual_removal" if value is None else "manual_correction",
                        now_str,
                    ),
                )
            return self._diary(conn, point_id)
        finally:
            conn.close()

    def get_diary(self, point_id: str) -> dict[str, Any]:
        self._require_point(point_id)
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            return self._diary(conn, point_id)
        finally:
            conn.close()

    @staticmethod
    def _require_point(point_id: str) -> None:
        if point_id not in POINTS:
            raise RainDiaryValidationError(f"Ponto inválido: {point_id}")

    @staticmethod
    def _station_id(point_id: str) -> str:
        return f"{SOURCE_ID}-{point_id}"

    def _ensure_station(self, conn: sqlite3.Connection, point_id: str, now_str: str) -> None:
        """Cadastra o pluviômetro só quando há leitura; sem coordenadas, pois não foram informadas."""
        conn.execute(
            """
            INSERT OR IGNORE INTO station_sources (
                id, name, short_name, url, license, capabilities_json, status_note, last_verified_date
            ) VALUES (?, 'Diário de chuva (leitura manual)', 'Diário', '', 'Dados próprios', ?, ?, ?)
            """,
            (
                SOURCE_ID,
                json.dumps({"manualEntry": "implementada"}),
                "Leituras diárias às 7h digitadas no aplicativo.",
                now_str[:10],
            ),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO stations (
                id, source_id, external_code, name, municipality, status, station_type,
                adapter_status, variables_json, created_at_utc, updated_at_utc
            ) VALUES (?, ?, ?, ?, 'Buri', 'active', 'pluviometric', 'manual', '["precipitation"]', ?, ?)
            """,
            (
                self._station_id(point_id), SOURCE_ID, point_id,
                f"Diário de chuva — {POINTS[point_id].short_name}", now_str, now_str,
            ),
        )

    def _forecast_totals(
        self, conn: sqlite3.Connection, point_id: str, start: datetime, end: datetime
    ) -> dict[str, float | None]:
        """Total de 24 h por modelo, da publicação mais recente que o cobre por inteiro."""
        totals: dict[str, float | None] = {m: None for m in MODEL_PRODUCTS}
        publications = conn.execute(
            """
            SELECT cycle_id FROM publications
            WHERE point_id = ? AND available_at_utc <= ? AND available_at_utc >= ?
            ORDER BY available_at_utc DESC
            """,
            (point_id, format_utc(start), format_utc(start - MAX_FORECAST_AGE)),
        ).fetchall()
        for pub in publications:
            rows = conn.execute(
                """
                SELECT s.product, SUM(fh.precipitation) AS total
                FROM snapshots s
                JOIN forecast_hours fh ON fh.snapshot_id = s.id
                WHERE s.cycle_id = ? AND s.point_id = ?
                  AND fh.valid_at_utc > ? AND fh.valid_at_utc <= ?
                GROUP BY s.product
                HAVING COUNT(fh.precipitation) = 24
                """,
                (pub["cycle_id"], point_id, format_utc(start), format_utc(end)),
            ).fetchall()
            for r in rows:
                if r["product"] in totals and totals[r["product"]] is None:
                    totals[r["product"]] = round(float(r["total"]), 2)
            if None not in totals.values():
                break
        complete = [v for v in totals.values() if v is not None]
        totals["median"] = round(median(complete), 2) if len(complete) == len(MODEL_PRODUCTS) else None
        return totals

    def _diary(self, conn: sqlite3.Connection, point_id: str) -> dict[str, Any]:
        rows = conn.execute(
            """
            SELECT interval_start_utc, interval_end_utc, value, current_revision, imported_at_utc
            FROM observations
            WHERE station_id = ? AND variable = 'precipitation' AND value IS NOT NULL
            ORDER BY interval_end_utc DESC
            """,
            (self._station_id(point_id),),
        ).fetchall()
        items = []
        for r in rows:
            start, end = parse_utc(r["interval_start_utc"]), parse_utc(r["interval_end_utc"])
            items.append(
                {
                    "date": end.astimezone(LOCAL_TZ).strftime("%Y-%m-%d"),
                    "mm": float(r["value"]),
                    "revision": int(r["current_revision"]),
                    "updatedAtUtc": str(r["imported_at_utc"]),
                    "periodStartUtc": format_utc(start),
                    "periodEndUtc": format_utc(end),
                    "forecastMm": self._forecast_totals(conn, point_id, start, end),
                }
            )
        return {"pointId": point_id, "items": items, "comparison": self._compare(items)}

    @staticmethod
    def _compare(items: list[dict[str, Any]]) -> dict[str, Any]:
        days = [i for i in items if i["forecastMm"]["median"] is not None]
        ranking = []
        for model in (*MODEL_PRODUCTS, "median") if days else ():
            m = compute_metrics_from_pairs(
                [{"forecastValue": d["forecastMm"][model], "observedValue": d["mm"]} for d in days],
                "precipitation", threshold_mm=RAIN_DAY_MM, min_sample_size=MIN_COMPARED_DAYS,
            )
            ranking.append(
                {
                    "model": model,
                    "mae": m["mae"],
                    "bias": m["bias"],
                    "rainDaysRight": m["hits"] + m["correctNegatives"],
                    "falseAlarms": m["falseAlarms"],
                    "misses": m["misses"],
                }
            )
        ranking.sort(key=lambda r: r["mae"])
        enough = len(days) >= MIN_COMPARED_DAYS
        return {
            "comparedDays": len(days),
            "minDays": MIN_COMPARED_DAYS,
            "rainDayMm": RAIN_DAY_MM,
            "status": "ok" if enough else "amostra_insuficiente",
            "bestModel": next(r["model"] for r in ranking if r["model"] != "median") if enough else None,
            "items": ranking,
        }
