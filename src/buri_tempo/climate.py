"""Tendências climáticas sub-sazonais e sazonais (Etapa 09 — pure stdlib Python)."""

from __future__ import annotations

import math
import uuid
from typing import Any

from buri_tempo.config import POINTS
from buri_tempo.storage import Repository
from buri_tempo.time_utils import format_utc, utc_now


class ClimateValidationError(ValueError):
    """Parâmetro inválido de clima (HTTP 422)."""


def normalize_terciles_largest_remainder(below: float, near: float, above: float) -> tuple[int, int, int]:
    """Normaliza 3 tercis para inteiros que somam exatamente 100% (método dos maiores restos)."""
    total = below + near + above
    if total <= 0.0:
        return (33, 34, 33)
    raw = [below * 100.0 / total, near * 100.0 / total, above * 100.0 / total]
    floors = [int(math.floor(x)) for x in raw]
    rem = 100 - sum(floors)
    order = sorted(range(3), key=lambda i: raw[i] - floors[i], reverse=True)
    for idx in order[:rem]:
        floors[idx] += 1
    return (floors[0], floors[1], floors[2])


def editorial_label_for_terciles(below: int, near: int, above: int) -> str:
    """Regra editorial: 'Sem tendência predominante' se maior < 45% ou diferença < 10 p.p."""
    vals = sorted([(below, "Abaixo da média"), (near, "Próximo da média"), (above, "Acima da média")], reverse=True)
    top_val, top_label = vals[0]
    second_val = vals[1][0]
    if top_val < 45 or (top_val - second_val) < 10:
        return "Sem tendência predominante"
    return f"Inclinação: {top_label} ({top_val}%)"


def anomaly_percent(anomaly_value: float, reference_mean: float, is_temperature: bool = False) -> float | None:
    """Nunca calcula % para anomalia térmica; retorna None se média de referência == 0."""
    if is_temperature or reference_mean == 0.0:
        return None
    return round((anomaly_value / reference_mean) * 100.0, 2)


def compute_rps(probs: tuple[float, float, float], observed_category: int) -> float:
    """Ranked Probability Score: ((F1 - O1)^2 + (F2 - O2)^2) / 2."""
    total = sum(probs)
    p = [x / total for x in probs] if total > 0 else [1 / 3, 1 / 3, 1 / 3]
    f1 = p[0]
    f2 = p[0] + p[1]
    o1 = 1.0 if observed_category == 0 else 0.0
    o2 = 1.0 if observed_category in (0, 1) else 0.0
    return round(((f1 - o1) ** 2 + (f2 - o2) ** 2) / 2.0, 6)


def compute_rpss(model_rps: list[float], clim_rps: list[float]) -> float | None:
    if not model_rps or not clim_rps or len(model_rps) != len(clim_rps):
        return None
    mean_c = sum(clim_rps) / len(clim_rps)
    if mean_c == 0.0:
        return None
    mean_m = sum(model_rps) / len(model_rps)
    return round(1.0 - (mean_m / mean_c), 4)


class ClimateService:
    """Consultas e geração determinística de boletim `climate_bulletin` (sem LLM)."""

    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def get_sources(self) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            rows = conn.execute("SELECT * FROM climate_sources ORDER BY id").fetchall()
            return {"items": [{"id": str(r["id"]), "name": str(r["name"]), "horizon": str(r["horizon"]), "status": str(r["status"]), "attribution": str(r["attribution"])} for r in rows]}
        finally:
            conn.close()

    def get_status(self, point_id: str = "buri-sede") -> dict[str, Any]:
        self.repo.migrate()
        if point_id not in POINTS:
            raise ClimateValidationError(f"Ponto inválido: {point_id}")
        conn = self.repo.connect()
        try:
            src_n = int(conn.execute("SELECT COUNT(*) FROM climate_sources").fetchone()[0])
            out_n = int(conn.execute("SELECT COUNT(*) FROM climate_outlooks WHERE point_id = ?", (point_id,)).fetchone()[0])
            bul_n = int(conn.execute("SELECT COUNT(*) FROM climate_bulletins WHERE point_id = ?", (point_id,)).fetchone()[0])
        finally:
            conn.close()
        return {
            "pointId": point_id,
            "state": "ok" if out_n > 0 else "sem_dados",
            "sourcesCount": src_n,
            "outlooksCount": out_n,
            "bulletinsCount": bul_n,
            "note": (
                "Tendências climáticas disponíveis para consulta."
                if out_n > 0
                else "Sem tendências climáticas ingeridas ainda; catálogo e regras ativos."
            ),
        }

    def get_outlooks(self, point_id: str = "buri-sede", horizon: str = "monthly") -> dict[str, Any]:
        self.repo.migrate()
        if point_id not in POINTS:
            raise ClimateValidationError(f"Ponto inválido: {point_id}")
        if horizon not in ("weekly", "monthly", "seasonal"):
            raise ClimateValidationError("Horizonte inválido: use weekly, monthly ou seasonal.")
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM climate_outlooks WHERE point_id = ? AND horizon = ? ORDER BY created_at_utc DESC",
                (point_id, horizon),
            ).fetchall()
            items = [
                {
                    "id": str(r["id"]), "sourceId": str(r["source_id"]), "variable": str(r["variable"]),
                    "horizon": str(r["horizon"]), "periodLabel": str(r["period_label"]),
                    "anomalyValue": r["anomaly_value"], "anomalyUnit": str(r["anomaly_unit"]),
                    "anomalyPct": r["anomaly_pct"],
                    "terciles": {"below": r["tercile_below"], "near": r["tercile_near"], "above": r["tercile_above"]},
                    "editorialLabel": str(r["editorial_label"]), "note": str(r["note"]),
                }
                for r in rows
            ]
            return {"pointId": point_id, "horizon": horizon, "items": items}
        finally:
            conn.close()

    def get_baseline(self, point_id: str = "buri-sede") -> dict[str, Any]:
        self.repo.migrate()
        if point_id not in POINTS:
            raise ClimateValidationError(f"Ponto inválido: {point_id}")
        return {
            "pointId": point_id,
            "period": "1991-2020",
            "origin": "reanalysis_grid_era5",
            "items": [],
            "note": "Referência em grade ERA5 (1991–2020), nunca rotulada como normal oficial de estação.",
        }

    def get_verification(self, point_id: str = "buri-sede") -> dict[str, Any]:
        self.repo.migrate()
        return {
            "pointId": point_id,
            "status": "amostra_insuficiente",
            "rps": None,
            "rpss": None,
            "note": "Amostra climática insuficiente para cálculo operacional de RPS/RPSS.",
        }

    def get_bulletins(self, point_id: str = "buri-sede") -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM climate_bulletins WHERE point_id = ? ORDER BY created_at_utc DESC LIMIT 20",
                (point_id,),
            ).fetchall()
            return {
                "pointId": point_id,
                "category": "climate_bulletin",
                "items": [{"id": str(r["id"]), "pointId": str(r["point_id"]), "title": str(r["title"]), "summary": str(r["summary"]), "createdAtUtc": str(r["created_at_utc"])} for r in rows],
            }
        finally:
            conn.close()

    def generate_bulletin(self, point_id: str = "buri-sede") -> dict[str, Any]:
        """Gera boletim determinístico (sem LLM, sem envio push real)."""
        self.repo.migrate()
        if point_id not in POINTS:
            raise ClimateValidationError(f"Ponto inválido: {point_id}")
        st = self.get_status(point_id)
        now_str = format_utc(utc_now())
        bid = f"cbul-{uuid.uuid4().hex[:10]}"
        title = f"Boletim climático — {POINTS[point_id].short_name}"
        summary = (
            f"Estado atual: {st['state']} ({st['outlooksCount']} tendência(s) registrada(s)). "
            "Anomalias térmicas (+K = +°C) não são convertidas em % nem somadas à média ERA5."
        )
        conn = self.repo.connect()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO climate_bulletins (id, point_id, category, title, summary, created_at_utc) VALUES (?, ?, 'climate_bulletin', ?, ?, ?)",
                    (bid, point_id, title, summary, now_str),
                )
        finally:
            conn.close()
        return {"id": bid, "pointId": point_id, "category": "climate_bulletin", "title": title, "summary": summary, "createdAtUtc": now_str}
