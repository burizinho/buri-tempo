"""Motor de avaliação da precisão das previsões (Etapa 05).

Garantias:
- Nunca mistura reanálise com medição local de estação.
- Nunca junta Buri Sede e Aracaçu sem filtro explícito.
- Respeita corte temporal `as-of` rigoroso (`available_at_utc <= cutoff_utc`).
- Previsão emitida depois do início do período previsto nunca é avaliada.
- Usa apenas observações com `quality = 'valid'` e duração horária (nunca totais diários).
- `Brier` sempre na escala `0–1` (converte `% / 100`).
- Guarda honesta de tamanho amostral: `amostra_insuficiente` quando `n < minSampleSize`.
"""

from __future__ import annotations

import csv
import io
import json
import math
import sqlite3
import uuid
from typing import Any

from buri_tempo import APP_VERSION, SCHEMA_VERSION
from buri_tempo.archive import sanitize_csv_cell
from buri_tempo.config import MODEL_PRODUCTS, POINTS, VARIABLES
from buri_tempo.storage import Repository, load_hourly_observations
from buri_tempo.time_utils import format_utc, latest_causal_availability, parse_utc, utc_now

ALLOWED_SOURCES = (
    "prospective_live",
    "fixed_lead_forecast",
    "single_run_forecast",
    "stitched_forecast",
)


class VerificationValidationError(ValueError):
    """Parâmetro inválido de verificação (HTTP 422)."""


def percentile_linear(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return float(s[0])
    pos = (pct / 100.0) * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(s[lo])
    frac = pos - lo
    return float(s[lo] + frac * (s[hi] - s[lo]))


def compute_metrics_from_pairs(
    pairs: list[dict[str, Any]],
    variable: str,
    threshold_mm: float = 0.1,
    min_sample_size: int = 20,
    probability_unit: str = "%",
) -> dict[str, Any]:
    """Calcula MAE, RMSE, viés (prev - obs), P90, contingência H/F/M/C, POD/FAR/CSI e Brier (0–1)."""
    n = len(pairs)
    status = "ok" if n >= min_sample_size else "amostra_insuficiente"
    if n == 0:
        return {
            "sampleCount": 0,
            "status": status,
            "mae": None,
            "rmse": None,
            "bias": None,
            "absErrorP90": None,
            "brier": None,
            "hits": 0,
            "falseAlarms": 0,
            "misses": 0,
            "correctNegatives": 0,
            "pod": None,
            "far": None,
            "csi": None,
        }

    is_prob = variable == "precipitation_probability"
    errors: list[float] = []
    abs_errors: list[float] = []
    brier_terms: list[float] = []
    h = f = m = c = 0

    for p in pairs:
        fv = float(p["forecastValue"])
        ov = float(p["observedValue"])
        if is_prob:
            # Conversão explícita pela unidade da série ('%' -> 0–1; nunca adivinhar por fv > 1.0!)
            scaled = (fv / 100.0) if probability_unit == "%" else fv
            prob01 = max(0.0, min(1.0, scaled))
            obs_bin = 1.0 if ov >= threshold_mm else 0.0
            brier_terms.append((prob01 - obs_bin) ** 2)
        else:
            err = fv - ov
            errors.append(err)
            abs_errors.append(abs(err))
            if variable == "precipitation":
                fc_yes = fv >= threshold_mm
                ob_yes = ov >= threshold_mm
                if fc_yes and ob_yes:
                    h += 1
                elif fc_yes and not ob_yes:
                    f += 1
                elif not fc_yes and ob_yes:
                    m += 1
                else:
                    c += 1

    mae = round(sum(abs_errors) / len(abs_errors), 4) if abs_errors else None
    rmse = round(math.sqrt(sum(e * e for e in errors) / len(errors)), 4) if errors else None
    bias = round(sum(errors) / len(errors), 4) if errors else None
    p90 = round(percentile_linear(abs_errors, 90.0), 4) if abs_errors else None
    brier = round(sum(brier_terms) / len(brier_terms), 4) if brier_terms else None

    pod = round(h / (h + m), 4) if (h + m) > 0 else None
    far = round(f / (h + f), 4) if (h + f) > 0 else None
    csi = round(h / (h + f + m), 4) if (h + f + m) > 0 else None

    return {
        "sampleCount": n,
        "status": status,
        "mae": mae,
        "rmse": rmse,
        "bias": bias,
        "absErrorP90": p90,
        "brier": brier,
        "hits": h,
        "falseAlarms": f,
        "misses": m,
        "correctNegatives": c,
        "pod": pod,
        "far": far,
        "csi": csi,
    }


def classify_contingency(forecast_val: float, observed_val: float, threshold_mm: float) -> str:
    fc_yes = forecast_val >= threshold_mm
    ob_yes = observed_val >= threshold_mm
    if fc_yes and ob_yes:
        return "H"
    if fc_yes and not ob_yes:
        return "F"
    if not fc_yes and ob_yes:
        return "M"
    return "C"


class VerificationService:
    """Executa avaliações locais (zero HTTP externo) e expõe métricas/ranking/exportação."""

    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def _default_station_for_point(self, point_id: str) -> str:
        return "sp-aguas-e5-051" if point_id == "buri-sede" else "sp-aguas-e5-074"

    def create_run(self, spec: dict[str, Any]) -> dict[str, Any]:
        self.repo.migrate()
        point_id = str(spec.get("pointId") or "buri-sede").strip()
        if point_id not in POINTS:
            raise VerificationValidationError(f"Ponto inválido: {point_id}")
        source = str(spec.get("source") or "prospective_live").strip()
        if source not in ALLOWED_SOURCES:
            raise VerificationValidationError(
                f"Origem inválida para verificação: '{source}'. Reanálise não pode ser usada como previsão."
            )
        station_id = str(spec.get("stationId") or self._default_station_for_point(point_id)).strip()
        variable = str(spec.get("variable") or "precipitation").strip()
        if variable not in VARIABLES:
            raise VerificationValidationError(f"Variável inválida para verificação: '{variable}'.")
        threshold_mm = float(spec.get("thresholdMm", 0.1))
        if threshold_mm < 0.0:
            raise VerificationValidationError("Limiar 'thresholdMm' não pode ser negativo.")
        min_sample_size = max(1, int(spec.get("minSampleSize", 20)))
        lead_hours = int(spec.get("leadHours", -1))
        cutoff_raw = str(spec.get("cutoffUtc") or "").strip() or None
        cutoff_str = format_utc(parse_utc(cutoff_raw)) if cutoff_raw else None
        from_date = str(spec.get("fromDate") or "").strip() or None
        to_date = str(spec.get("toDate") or "").strip() or None
        label = str(spec.get("label") or "").strip() or None

        obs_var = "precipitation" if variable == "precipitation_probability" else variable
        now_str = format_utc(utc_now())
        run_id = f"vrun-{uuid.uuid4().hex[:12]}"

        conn = self.repo.connect()
        try:
            obs_by_time = load_hourly_observations(conn, station_id, obs_var, from_date, to_date)

            pairs_to_insert: list[dict[str, Any]] = []
            if source == "prospective_live":
                # Usa APENAS publicações finalizadas com available_at_utc <= cutoff_utc (anti-vazamento)
                pub_clauses = ["p.point_id = ?"]
                pub_params: list[Any] = [point_id]
                if cutoff_str:
                    pub_clauses.append("p.available_at_utc <= ?")
                    pub_params.append(cutoff_str)
                col_name = variable
                sn_rows = conn.execute(
                    f"""
                    SELECT s.product AS model, p.available_at_utc, fh.valid_at_utc, fh.{col_name} AS fval
                    FROM forecast_hours fh
                    JOIN snapshots s ON s.id = fh.snapshot_id
                    JOIN publications p ON p.cycle_id = s.cycle_id AND p.point_id = s.point_id
                    WHERE {' AND '.join(pub_clauses)}
                      AND fh.{col_name} IS NOT NULL
                    ORDER BY p.available_at_utc DESC
                    """,
                    pub_params,
                ).fetchall()
                # Última previsão emitida antes do período previsto, com a antecedência mínima pedida
                latest_allowed = {
                    t: latest_causal_availability(
                        t, VARIABLES[variable].temporal_meaning, max(0, lead_hours)
                    )
                    for t in obs_by_time
                }
                seen_pair: set[tuple[str, str]] = set()
                for r in sn_rows:
                    model = str(r["model"])
                    valid_t = str(r["valid_at_utc"])
                    if valid_t not in obs_by_time:
                        continue
                    available_t = str(r["available_at_utc"])
                    if available_t > latest_allowed[valid_t]:
                        continue
                    key = (model, valid_t)
                    if key in seen_pair:
                        continue
                    seen_pair.add(key)
                    fv = float(r["fval"])
                    ov = obs_by_time[valid_t]
                    err = (fv - ov) if variable != "precipitation_probability" else None
                    abs_err = abs(err) if err is not None else None
                    cont = classify_contingency(fv, ov, threshold_mm) if variable == "precipitation" else None
                    pairs_to_insert.append(
                        {
                            "pairKey": f"{point_id}|{station_id}|{source}|{model}|{variable}|{valid_t}",
                            "pointId": point_id,
                            "stationId": station_id,
                            "source": source,
                            "model": model,
                            "variable": variable,
                            "validAtUtc": valid_t,
                            "forecastAvailableAtUtc": available_t,
                            "forecastValue": fv,
                            "observedValue": ov,
                            "error": round(err, 4) if err is not None else None,
                            "absError": round(abs_err, 4) if abs_err is not None else None,
                            "contingency": cont,
                            "observedQuality": "valid",
                            "leadHours": int(
                                (parse_utc(valid_t) - parse_utc(available_t)).total_seconds() // 3600
                            ),
                        }
                    )
            else:
                # Fonte histórica arquivada (Etapa 03)
                ar_clauses = ["s.point_id = ?", "s.source = ?", "s.variable = ?", "v.is_current = 1", "v.quality = 'ok'", "v.value IS NOT NULL"]
                ar_params: list[Any] = [point_id, source, variable]
                if lead_hours >= 0:
                    ar_clauses.append("s.nominal_lead_hours = ?")
                    ar_params.append(lead_hours)
                ar_rows = conn.execute(
                    f"""
                    SELECT s.model, s.nominal_lead_hours, v.valid_at_utc, v.value AS fval, v.imported_at_utc
                    FROM archive_values v
                    JOIN archive_series s ON s.id = v.series_id
                    WHERE {' AND '.join(ar_clauses)}
                    """,
                    ar_params,
                ).fetchall()
                seen_ar: set[tuple[str, str]] = set()
                for r in ar_rows:
                    model = str(r["model"])
                    valid_t = str(r["valid_at_utc"])
                    if valid_t not in obs_by_time:
                        continue
                    key = (model, valid_t)
                    if key in seen_ar:
                        continue
                    seen_ar.add(key)
                    fv = float(r["fval"])
                    ov = obs_by_time[valid_t]
                    err = (fv - ov) if variable != "precipitation_probability" else None
                    abs_err = abs(err) if err is not None else None
                    cont = classify_contingency(fv, ov, threshold_mm) if variable == "precipitation" else None
                    lh = int(r["nominal_lead_hours"]) if int(r["nominal_lead_hours"]) >= 0 else None
                    pairs_to_insert.append(
                        {
                            "pairKey": f"{point_id}|{station_id}|{source}|{model}|{variable}|{valid_t}",
                            "pointId": point_id,
                            "stationId": station_id,
                            "source": source,
                            "model": model,
                            "variable": variable,
                            "validAtUtc": valid_t,
                            "forecastAvailableAtUtc": str(r["imported_at_utc"]),
                            "forecastValue": fv,
                            "observedValue": ov,
                            "error": round(err, 4) if err is not None else None,
                            "absError": round(abs_err, 4) if abs_err is not None else None,
                            "contingency": cont,
                            "observedQuality": "valid",
                            "leadHours": lh,
                        }
                    )

            # Agrupa por modelo e calcula métricas
            by_model: dict[str, list[dict[str, Any]]] = {}
            for p in pairs_to_insert:
                by_model.setdefault(p["model"], []).append(p)

            overall_status = (
                "ok"
                if any(len(lst) >= min_sample_size for lst in by_model.values())
                else "amostra_insuficiente"
            )

            with conn:
                conn.execute(
                    """
                    INSERT INTO verification_runs (
                        id, point_id, station_id, source, variable, threshold_mm,
                        min_sample_size, lead_hours, cutoff_utc, from_date, to_date,
                        status, pair_count, label, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id, point_id, station_id, source, variable, threshold_mm,
                        min_sample_size, lead_hours, cutoff_str, from_date, to_date,
                        overall_status, len(pairs_to_insert), label, now_str,
                    ),
                )
                for p in pairs_to_insert:
                    conn.execute(
                        """
                        INSERT INTO verification_pairs (
                            run_id, pair_key, point_id, station_id, source, model, variable,
                            valid_at_utc, forecast_available_at_utc, forecast_value,
                            observed_value, error, abs_error, contingency, observed_quality, lead_hours
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_id, p["pairKey"], p["pointId"], p["stationId"], p["source"],
                            p["model"], p["variable"], p["validAtUtc"], p["forecastAvailableAtUtc"],
                            p["forecastValue"], p["observedValue"], p["error"], p["absError"],
                            p["contingency"], p["observedQuality"], p["leadHours"],
                        ),
                    )
                for model, lst in by_model.items():
                    m = compute_metrics_from_pairs(lst, variable, threshold_mm, min_sample_size)
                    conn.execute(
                        """
                        INSERT INTO verification_metrics (
                            run_id, point_id, model, variable, sample_count, status,
                            mae, rmse, bias, abs_error_p90, brier,
                            hits, false_alarms, misses, correct_negatives, pod, far, csi
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_id, point_id, model, variable, m["sampleCount"], m["status"],
                            m["mae"], m["rmse"], m["bias"], m["absErrorP90"], m["brier"],
                            m["hits"], m["falseAlarms"], m["misses"], m["correctNegatives"],
                            m["pod"], m["far"], m["csi"],
                        ),
                    )

            row = conn.execute("SELECT * FROM verification_runs WHERE id = ?", (run_id,)).fetchone()
            return self._format_run(row)
        finally:
            conn.close()

    def _format_run(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "pointId": str(r["point_id"]),
            "stationId": r["station_id"],
            "source": str(r["source"]),
            "variable": str(r["variable"]),
            "thresholdMm": float(r["threshold_mm"]),
            "minSampleSize": int(r["min_sample_size"]),
            "leadHours": int(r["lead_hours"]) if int(r["lead_hours"]) >= 0 else None,
            "cutoffUtc": r["cutoff_utc"],
            "fromDate": r["from_date"],
            "toDate": r["to_date"],
            "status": str(r["status"]),
            "pairCount": int(r["pair_count"]),
            "label": r["label"],
            "createdAtUtc": str(r["created_at_utc"]),
        }

    def list_runs(self, limit: int = 25) -> dict[str, Any]:
        self.repo.migrate()
        safe = max(1, min(100, int(limit)))
        conn = self.repo.connect()
        try:
            total = int(conn.execute("SELECT COUNT(*) FROM verification_runs").fetchone()[0])
            rows = conn.execute(
                "SELECT * FROM verification_runs ORDER BY created_at_utc DESC LIMIT ?", (safe,)
            ).fetchall()
            return {"items": [self._format_run(r) for r in rows], "totalCount": total}
        finally:
            conn.close()

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT * FROM verification_runs WHERE id = ?", (run_id,)).fetchone()
            return self._format_run(r) if r else None
        finally:
            conn.close()

    def get_metrics(self, run_id: str, point_id: str | None = None, variable: str | None = None) -> dict[str, Any]:
        run = self.get_run(run_id)
        if run is None:
            raise VerificationValidationError("Execução de verificação não encontrada.")
        clauses = ["run_id = ?"]
        params: list[Any] = [run_id]
        if point_id:
            clauses.append("point_id = ?")
            params.append(point_id)
        if variable:
            clauses.append("variable = ?")
            params.append(variable)
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM verification_metrics WHERE {' AND '.join(clauses)} ORDER BY model",
                params,
            ).fetchall()
            items = [
                {
                    "model": str(r["model"]),
                    "sampleCount": int(r["sample_count"]),
                    "status": str(r["status"]),
                    "mae": r["mae"],
                    "rmse": r["rmse"],
                    "bias": r["bias"],
                    "absErrorP90": r["abs_error_p90"],
                    "brier": r["brier"],
                    "hits": int(r["hits"]),
                    "falseAlarms": int(r["false_alarms"]),
                    "misses": int(r["misses"]),
                    "correctNegatives": int(r["correct_negatives"]),
                    "pod": r["pod"],
                    "far": r["far"],
                    "csi": r["csi"],
                }
                for r in rows
            ]
            return {
                "runId": run_id,
                "pointId": run["pointId"],
                "variable": run["variable"],
                "status": run["status"],
                "thresholdMm": run["thresholdMm"],
                "minSampleSize": run["minSampleSize"],
                "items": items,
            }
        finally:
            conn.close()

    def get_pairs(
        self,
        run_id: str,
        point_id: str | None = None,
        model: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        safe_lim = max(1, min(500, int(limit)))
        safe_off = max(0, int(offset))
        items, total = self._query_pairs(run_id, point_id, model, safe_lim, safe_off)
        return {"runId": run_id, "items": items, "totalCount": total, "limit": safe_lim, "offset": safe_off}

    def _query_pairs(
        self, run_id: str, point_id: str | None, model: str | None, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]:
        """Lê pares e o total; `limit=-1` traz todos (convenção do SQLite)."""
        self.repo.migrate()
        clauses = ["run_id = ?"]
        params: list[Any] = [run_id]
        if point_id:
            clauses.append("point_id = ?")
            params.append(point_id)
        if model:
            clauses.append("model = ?")
            params.append(model)
        where = " AND ".join(clauses)
        conn = self.repo.connect()
        try:
            total = int(conn.execute(f"SELECT COUNT(*) FROM verification_pairs WHERE {where}", params).fetchone()[0])
            rows = conn.execute(
                f"SELECT * FROM verification_pairs WHERE {where} ORDER BY valid_at_utc ASC, model ASC LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
            items = [
                {
                    "id": int(r["id"]),
                    "pointId": str(r["point_id"]),
                    "stationId": str(r["station_id"]),
                    "source": str(r["source"]),
                    "model": str(r["model"]),
                    "variable": str(r["variable"]),
                    "validAtUtc": str(r["valid_at_utc"]),
                    "forecastAvailableAtUtc": r["forecast_available_at_utc"],
                    "forecastValue": r["forecast_value"],
                    "observedValue": r["observed_value"],
                    "error": r["error"],
                    "absError": r["abs_error"],
                    "contingency": r["contingency"],
                    "observedQuality": str(r["observed_quality"]),
                    "leadHours": r["lead_hours"],
                }
                for r in rows
            ]
            return items, total
        finally:
            conn.close()

    def get_ranking(self, run_id: str, point_id: str | None = None, variable: str | None = None) -> dict[str, Any]:
        metrics = self.get_metrics(run_id, point_id=point_id, variable=variable)
        eligible = [m for m in metrics["items"] if m["status"] == "ok"]
        if not eligible:
            return {
                "runId": run_id,
                "pointId": metrics["pointId"],
                "variable": metrics["variable"],
                "status": "amostra_insuficiente",
                "minSampleSize": metrics["minSampleSize"],
                "rankingAllowed": False,
                "note": (
                    f"Amostra insuficiente (mínimo exigido: {metrics['minSampleSize']} pares válidos por modelo). "
                    "Nenhum vencedor é declarado."
                ),
                "items": [],
            }
        is_prob = metrics["variable"] == "precipitation_probability"
        if is_prob:
            eligible.sort(key=lambda m: m["brier"] if m["brier"] is not None else 999.0)
        else:
            eligible.sort(key=lambda m: m["mae"] if m["mae"] is not None else 999999.0)
        ranked = [
            {
                "rank": idx + 1,
                "model": m["model"],
                "sampleCount": m["sampleCount"],
                "mae": m["mae"],
                "rmse": m["rmse"],
                "csi": m["csi"],
                "brier": m["brier"],
            }
            for idx, m in enumerate(eligible)
        ]
        return {
            "runId": run_id,
            "pointId": metrics["pointId"],
            "variable": metrics["variable"],
            "status": "ok",
            "minSampleSize": metrics["minSampleSize"],
            "rankingAllowed": True,
            "note": "Ranking ordenado por Brier (probabilidade) ou MAE (variáveis escalares) apenas entre modelos com amostra suficiente.",
            "items": ranked,
        }

    def export_run(self, run_id: str, fmt: str = "json") -> tuple[str, str]:
        run = self.get_run(run_id)
        if run is None:
            raise VerificationValidationError("Execução de verificação não encontrada.")
        metrics = self.get_metrics(run_id)
        pairs, _ = self._query_pairs(run_id, None, None, limit=-1, offset=0)

        if fmt.lower() == "csv":
            buf = io.StringIO()
            fields = [
                "pointId", "stationId", "source", "model", "variable",
                "validAtUtc", "forecastAvailableAtUtc", "forecastValue",
                "observedValue", "error", "absError", "contingency", "observedQuality",
            ]
            writer = csv.DictWriter(buf, fieldnames=fields)
            writer.writeheader()
            for item in pairs:
                writer.writerow({k: sanitize_csv_cell(item[k]) for k in fields})
            return buf.getvalue(), "text/csv; charset=utf-8"

        payload = {
            "schemaVersion": SCHEMA_VERSION,
            "appVersion": APP_VERSION,
            "exportedAtUtc": format_utc(utc_now()),
            "run": run,
            "metrics": metrics["items"],
            "pairs": pairs,
        }
        return json.dumps(payload, indent=2, ensure_ascii=False), "application/json; charset=utf-8"
