"""Radar, satélite e nowcasting 0–120 min em CPU (Etapa 07 — pure stdlib Python).

Regras físicas e causais:
- Nunca converte dBZ em mm/h por relação Z–R automática.
- Nunca trata brilho infravermelho (K→°C) como chuva medida no solo.
- Vetor de movimento indica PARA ONDE o eco se desloca.
- Deslocamento de grade NÃO usa bordas periódicas (fora da grade = None).
- Causalidade estrita: apenas quadros com `available_at_utc <= decision_utc`.
"""

from __future__ import annotations

import json
import math
import uuid
from datetime import datetime, timedelta
from typing import Any

from buri_tempo.config import POINTS
from buri_tempo.storage import Repository
from buri_tempo.time_utils import format_utc, parse_utc, utc_now

LEAD_HORIZONS = (15, 30, 45, 60, 90, 120)
ALLOWED_RADII_KM = (5, 10, 25, 50, 100)
ALLOWED_METHODS = ("persistence", "translation", "local_blocks")
MAX_FRAME_AGE_MINUTES = 45.0


class RemoteValidationError(ValueError):
    """Entrada inválida de sensoriamento remoto (HTTP 422)."""


def shift_grid_no_wrap(grid: list[list[float | None]], dx: int, dy: int) -> list[list[float | None]]:
    """Translada grade 2D SEM bordas periódicas (células externas viram None)."""
    h = len(grid)
    w = len(grid[0]) if h > 0 else 0
    out: list[list[float | None]] = [[None for _ in range(w)] for _ in range(h)]
    for y in range(h):
        for x in range(w):
            sx = x - dx
            sy = y - dy
            if 0 <= sy < h and 0 <= sx < w:
                out[y][x] = grid[sy][sx]
    return out


def estimate_translation_shift(
    prev_grid: list[list[float | None]],
    curr_grid: list[list[float | None]],
    max_shift: int = 3,
) -> tuple[int, int] | None:
    """Estima deslocamento (dx, dy) PARA ONDE o sinal se move via menor erro quadrático."""
    h = len(curr_grid)
    w = len(curr_grid[0]) if h > 0 else 0
    if h == 0 or w == 0:
        return None
    best_key: tuple[float, int] | None = None
    best_shift: tuple[int, int] | None = None
    for dy in range(-max_shift, max_shift + 1):
        for dx in range(-max_shift, max_shift + 1):
            shifted = shift_grid_no_wrap(prev_grid, dx, dy)
            sq_sum = 0.0
            dot_sum = 0.0
            cnt = 0
            for y in range(h):
                for x in range(w):
                    a = shifted[y][x]
                    b = curr_grid[y][x]
                    if a is not None and b is not None:
                        diff = a - b
                        sq_sum += diff * diff
                        dot_sum += a * b
                        cnt += 1
            if cnt == 0:
                continue
            mse = sq_sum / cnt
            # Prioriza menor MSE, exigindo maior sobreposição de sinal positivo em empate
            key = (mse, -cnt if dot_sum > 0 else 0)
            if dot_sum <= 0:
                key = (mse + 1e9, 0)
            if best_key is None or key < best_key:
                best_key = key
                best_shift = (dx, dy)
    return best_shift


def vector_to_bearing_deg(dx: float, dy: float) -> float | None:
    """Direção em graus (0=N, 90=L, 180=S, 270=O) PARA ONDE o eco se desloca."""
    if dx == 0.0 and dy == 0.0:
        return None
    # Convenção grade: +x = Leste, +y = Sul -> Norte é -y
    angle = math.degrees(math.atan2(dx, -dy)) % 360.0
    return round(angle, 1)


def compute_fss(
    forecast_grid: list[list[float | None]],
    observed_grid: list[list[float | None]],
    threshold: float,
    radius_cells: int = 1,
) -> float | None:
    """Fractions Skill Score (0..1) comparando frações vizinhas acima do limiar."""
    h = len(observed_grid)
    w = len(observed_grid[0]) if h > 0 else 0
    if h == 0 or w == 0:
        return None
    num = 0.0
    den = 0.0
    count = 0
    for y in range(h):
        for x in range(w):
            fc_hit = fc_tot = ob_hit = ob_tot = 0
            for ny in range(max(0, y - radius_cells), min(h, y + radius_cells + 1)):
                for nx in range(max(0, x - radius_cells), min(w, x + radius_cells + 1)):
                    fv = forecast_grid[ny][nx]
                    ov = observed_grid[ny][nx]
                    if fv is not None:
                        fc_tot += 1
                        if fv >= threshold:
                            fc_hit += 1
                    if ov is not None:
                        ob_tot += 1
                        if ov >= threshold:
                            ob_hit += 1
            if fc_tot == 0 or ob_tot == 0:
                continue
            pf = fc_hit / fc_tot
            po = ob_hit / ob_tot
            num += (pf - po) ** 2
            den += pf * pf + po * po
            count += 1
    if count == 0 or den == 0.0:
        return None
    return round(1.0 - (num / den), 4)


def compute_grid_scores(
    forecast_grid: list[list[float | None]],
    observed_grid: list[list[float | None]],
    threshold: float,
) -> dict[str, Any]:
    h = len(observed_grid)
    w = len(observed_grid[0]) if h > 0 else 0
    hits = fa = miss = cn = 0
    abs_errs: list[float] = []
    for y in range(h):
        for x in range(w):
            fv = forecast_grid[y][x]
            ov = observed_grid[y][x]
            if fv is None or ov is None:
                continue
            abs_errs.append(abs(fv - ov))
            fy = fv >= threshold
            oy = ov >= threshold
            if fy and oy:
                hits += 1
            elif fy and not oy:
                fa += 1
            elif not fy and oy:
                miss += 1
            else:
                cn += 1
    pod = round(hits / (hits + miss), 4) if (hits + miss) > 0 else None
    far = round(fa / (hits + fa), 4) if (hits + fa) > 0 else None
    csi = round(hits / (hits + fa + miss), 4) if (hits + fa + miss) > 0 else None
    mae = round(sum(abs_errs) / len(abs_errs), 4) if abs_errs else None
    fss = compute_fss(forecast_grid, observed_grid, threshold=threshold, radius_cells=1)
    return {
        "sampleCount": len(abs_errs),
        "hits": hits,
        "falseAlarms": fa,
        "misses": miss,
        "correctNegatives": cn,
        "pod": pod,
        "far": far,
        "csi": csi,
        "mae": mae,
        "fss": fss,
    }


def _grid_stats(grid: list[list[float | None]], threshold: float) -> tuple[float | None, float | None, float]:
    vals = [v for row in grid for v in row if v is not None]
    if not vals:
        return None, None, 0.0
    above = sum(1 for v in vals if v >= threshold)
    return max(vals), round(sum(vals) / len(vals), 3), round(above / len(vals), 4)


def _is_ir_product(product: str, unit: str) -> bool:
    p = product.lower()
    u = unit.lower()
    return ("cmipf" in p or "ir" in p or u in ("k", "°c", "c"))


class RemoteService:
    """Serviço de consulta de radar, satélite e nowcasting 0–120 min (somente leitura)."""

    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def get_sources(self) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            rows = conn.execute("SELECT * FROM remote_sources ORDER BY id").fetchall()
            return {
                "items": [
                    {
                        "id": str(r["id"]),
                        "name": str(r["name"]),
                        "productType": str(r["product_type"]),
                        "url": str(r["url"]),
                        "license": str(r["license"]),
                        "capabilities": json.loads(r["capabilities_json"]),
                        "status": str(r["status"]),
                        "attribution": str(r["attribution"]),
                    }
                    for r in rows
                ]
            }
        finally:
            conn.close()

    def store_frame(
        self,
        source_id: str,
        product: str,
        observed_at_utc: str,
        available_at_utc: str,
        unit: str,
        grid: list[list[float | None]],
    ) -> str:
        """Armazena quadro com grade local (uso por ingestão ou fixtures de teste)."""
        self.repo.migrate()
        frame_id = f"rfrm-{uuid.uuid4().hex[:12]}"
        h = len(grid)
        w = len(grid[0]) if h > 0 else 0
        vals = [v for row in grid for v in row if v is not None]
        v_min = min(vals) if vals else None
        v_max = max(vals) if vals else None
        state = "ok" if vals else "sem_cobertura"
        conn = self.repo.connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO remote_frames (
                        id, source_id, product, observed_at_utc, available_at_utc,
                        unit, width, height, min_value, max_value, state
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (frame_id, source_id, product, observed_at_utc, available_at_utc, unit, w, h, v_min, v_max, state),
                )
                conn.execute(
                    "INSERT INTO remote_grids (frame_id, grid_json) VALUES (?, ?)",
                    (frame_id, json.dumps(grid)),
                )
            return frame_id
        finally:
            conn.close()

    def _get_causal_frames(self, decision_utc: datetime | None = None, limit: int = 12) -> list[dict[str, Any]]:
        conn = self.repo.connect()
        try:
            if decision_utc is not None:
                rows = conn.execute(
                    "SELECT * FROM remote_frames WHERE available_at_utc <= ? ORDER BY observed_at_utc DESC LIMIT ?",
                    (format_utc(decision_utc), limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM remote_frames ORDER BY observed_at_utc DESC LIMIT ?", (limit,)
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def _load_grid(self, frame_id: str) -> list[list[float | None]]:
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT grid_json FROM remote_grids WHERE frame_id = ?", (frame_id,)).fetchone()
            return json.loads(r["grid_json"]) if r else []
        finally:
            conn.close()

    def get_status(self, point_id: str = "buri-sede", now_utc: datetime | None = None) -> dict[str, Any]:
        self.repo.migrate()
        if point_id not in POINTS:
            raise RemoteValidationError(f"Ponto inválido: {point_id}")
        now = now_utc or utc_now()
        sources = self.get_sources()["items"]
        frames = self._get_causal_frames(decision_utc=now, limit=5)
        if not frames:
            return {
                "pointId": point_id,
                "state": "sem_cobertura",
                "lastFrameAtUtc": None,
                "ageMinutes": None,
                "sourcesCount": len(sources),
                "activeFramesCount": 0,
                "note": "Sem quadros de radar ou satélite ingeridos ainda. Modo catálogo experimental ativo.",
            }
        latest = frames[0]
        obs_dt = parse_utc(str(latest["observed_at_utc"]))
        age_min = round(max(0.0, (now - obs_dt).total_seconds() / 60.0), 1)
        state = "dados_antigos" if age_min > MAX_FRAME_AGE_MINUTES else "ok"
        return {
            "pointId": point_id,
            "state": state,
            "lastFrameAtUtc": str(latest["observed_at_utc"]),
            "ageMinutes": age_min,
            "sourcesCount": len(sources),
            "activeFramesCount": len(frames),
            "note": (
                "Último quadro excedeu o limite de frescor (45 min)."
                if state == "dados_antigos"
                else "Quadros recentes disponíveis para acompanhamento experimental."
            ),
        }

    def list_frames(self, source_id: str | None = None, limit: int = 20) -> dict[str, Any]:
        self.repo.migrate()
        clauses = ["source_id = ?"] if source_id else []
        params: list[Any] = [source_id] if source_id else []
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM remote_frames {where} ORDER BY observed_at_utc DESC LIMIT ?",
                (*params, max(1, min(100, int(limit)))),
            ).fetchall()
            return {
                "items": [
                    {
                        "id": str(r["id"]),
                        "sourceId": str(r["source_id"]),
                        "product": str(r["product"]),
                        "observedAtUtc": str(r["observed_at_utc"]),
                        "availableAtUtc": str(r["available_at_utc"]),
                        "unit": str(r["unit"]),
                        "width": int(r["width"]),
                        "height": int(r["height"]),
                        "minValue": r["min_value"],
                        "maxValue": r["max_value"],
                        "state": str(r["state"]),
                    }
                    for r in rows
                ]
            }
        finally:
            conn.close()

    def get_sample(self, frame_id: str, point_id: str = "buri-sede", radius_km: float = 25.0, threshold: float = 20.0) -> dict[str, Any]:
        self.repo.migrate()
        if point_id not in POINTS:
            raise RemoteValidationError(f"Ponto inválido: {point_id}")
        grid = self._load_grid(frame_id)
        if not grid:
            return {
                "frameId": frame_id, "pointId": point_id, "radiusKm": radius_km,
                "state": "sem_cobertura", "unit": "", "valueMax": None, "valueMean": None,
                "fractionAboveThreshold": None, "threshold": threshold,
                "note": "Quadro ausente ou sem grade local.",
            }
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT product, unit FROM remote_frames WHERE id = ?", (frame_id,)).fetchone()
            prod = str(r["product"]) if r else ""
            unit = str(r["unit"]) if r else ""
        finally:
            conn.close()
        vmax, vmean, frac = _grid_stats(grid, threshold)
        is_ir = _is_ir_product(prod, unit)
        state = "sem_sinal_acima_limiar" if (vmax is not None and frac == 0.0 and not is_ir) else "ok"
        note = (
            "Canal infravermelho (temperatura de brilho); não equivale a chuva no solo."
            if is_ir
            else "Refletividade/sinal em unidade nativa; não convertido automaticamente em mm/h."
        )
        return {
            "frameId": frame_id, "pointId": point_id, "radiusKm": radius_km,
            "state": state, "unit": unit, "valueMax": vmax, "valueMean": vmean,
            "fractionAboveThreshold": frac, "threshold": threshold, "note": note,
        }

    def get_timeline(self, point_id: str = "buri-sede", radius_km: float = 25.0, limit: int = 12, threshold: float = 20.0) -> dict[str, Any]:
        self.repo.migrate()
        frames = list(reversed(self._get_causal_frames(limit=limit)))
        if not frames:
            return {"pointId": point_id, "radiusKm": radius_km, "state": "sem_cobertura", "items": []}
        items = []
        for f in frames:
            grid = self._load_grid(str(f["id"]))
            vmax, _, frac = _grid_stats(grid, threshold)
            items.append(
                {
                    "frameId": str(f["id"]),
                    "sourceId": str(f["source_id"]),
                    "observedAtUtc": str(f["observed_at_utc"]),
                    "valueMax": vmax,
                    "fractionAboveThreshold": frac,
                    "unit": str(f["unit"]),
                }
            )
        return {"pointId": point_id, "radiusKm": radius_km, "state": "ok", "items": items}

    def get_nowcasts(
        self,
        point_id: str = "buri-sede",
        method: str = "translation",
        threshold: float = 20.0,
        decision_utc: datetime | None = None,
    ) -> dict[str, Any]:
        self.repo.migrate()
        if method not in ALLOWED_METHODS:
            raise RemoteValidationError(f"Método inválido: {method}")
        now = decision_utc or utc_now()
        frames = self._get_causal_frames(decision_utc=now, limit=2)
        if not frames:
            return {
                "pointId": point_id, "method": method, "state": "sem_cobertura",
                "directionToDeg": None, "speedKmH": None,
                "horizons": [],
            }
        curr_f = frames[0]
        curr_grid = self._load_grid(str(curr_f["id"]))
        unit = str(curr_f["unit"])
        is_ir = _is_ir_product(str(curr_f["product"]), unit)
        base_dt = parse_utc(str(curr_f["observed_at_utc"]))

        shift = None
        if method in ("translation", "local_blocks") and len(frames) >= 2:
            prev_grid = self._load_grid(str(frames[1]["id"]))
            shift = estimate_translation_shift(prev_grid, curr_grid)

        if method != "persistence" and shift is None:
            overall_state = "movimento_indeterminado"
            direction_deg = None
            speed_kmh = None
        else:
            overall_state = "ok"
            dx, dy = shift if shift else (0, 0)
            direction_deg = vector_to_bearing_deg(dx, dy)
            speed_kmh = round(math.hypot(dx, dy) * 8.0, 1) if shift else 0.0

        horizons = []
        for lead_min in LEAD_HORIZONS:
            steps = max(1, round(lead_min / 15))
            if method == "persistence" or shift is None:
                proj = curr_grid
            else:
                proj = shift_grid_no_wrap(curr_grid, shift[0] * steps, shift[1] * steps)
            vmax, _, frac = _grid_stats(proj, threshold)
            detected = (not is_ir) and frac > 0.0
            h_state = "movimento_indeterminado" if (method != "persistence" and shift is None) else ("ok" if detected else "sem_sinal_acima_limiar")
            horizons.append(
                {
                    "leadMinutes": lead_min,
                    "validAtUtc": format_utc(base_dt + timedelta(minutes=lead_min)),
                    "state": h_state,
                    "signalDetected": detected,
                    "valueMax": vmax,
                    "fractionAboveThreshold": frac,
                    "unit": unit,
                    "note": (
                        "Canal IR: não interpretado como chuva no solo."
                        if is_ir
                        else ("Projeção sem bordas periódicas." if detected else "Sem sinal acima do limiar.")
                    ),
                }
            )
        return {
            "pointId": point_id,
            "method": method,
            "state": overall_state,
            "directionToDeg": direction_deg,
            "speedKmH": speed_kmh,
            "horizons": horizons,
        }

    def get_arrival(self, point_id: str = "buri-sede", radius_km: float = 10.0, decision_utc: datetime | None = None) -> dict[str, Any]:
        nc = self.get_nowcasts(point_id=point_id, method="translation", decision_utc=decision_utc)
        if nc["state"] in ("sem_cobertura", "movimento_indeterminado"):
            return {
                "pointId": point_id, "radiusKm": radius_km, "state": nc["state"],
                "estimatedArrivalMinutes": None, "directionToDeg": None, "speedKmH": None,
                "note": "Sem dados ou movimento suficiente para estimar janela de chegada.",
            }
        first_hit = next((h for h in nc["horizons"] if h["signalDetected"]), None)
        return {
            "pointId": point_id,
            "radiusKm": radius_km,
            "state": "ok" if first_hit else "sem_sinal_acima_limiar",
            "estimatedArrivalMinutes": first_hit["leadMinutes"] if first_hit else None,
            "directionToDeg": nc["directionToDeg"],
            "speedKmH": nc["speedKmH"],
            "note": (
                f"Sinal estimado em ~{first_hit['leadMinutes']} min (experimental)."
                if first_hit
                else "Nenhum sinal acima do limiar previsto nos próximos 120 min."
            ),
        }

    def get_verification(self, point_id: str = "buri-sede", method: str = "translation", threshold: float = 20.0) -> dict[str, Any]:
        self.repo.migrate()
        frames = self._get_causal_frames(limit=3)
        if len(frames) < 3:
            return {
                "pointId": point_id, "method": method, "state": "sem_cobertura",
                "sampleCount": 0, "hits": 0, "falseAlarms": 0, "misses": 0, "correctNegatives": 0,
                "pod": None, "far": None, "csi": None, "mae": None, "fss": None,
                "baselineCsi": None, "baselineFss": None,
                "note": "São necessários ao menos 3 quadros sequenciais para avaliar nowcasting contra persistência.",
            }
        g_obs = self._load_grid(str(frames[0]["id"]))
        g_curr = self._load_grid(str(frames[1]["id"]))
        g_prev = self._load_grid(str(frames[2]["id"]))

        base_sc = compute_grid_scores(g_curr, g_obs, threshold)
        shift = estimate_translation_shift(g_prev, g_curr)
        if method == "persistence" or shift is None:
            cand_sc = base_sc
        else:
            cand_sc = compute_grid_scores(shift_grid_no_wrap(g_curr, shift[0], shift[1]), g_obs, threshold)
        return {
            "pointId": point_id, "method": method, "state": "ok",
            **cand_sc,
            "baselineCsi": base_sc["csi"],
            "baselineFss": base_sc["fss"],
            "note": "Avaliação causal sobre quadros locais comparando método selecionado vs persistência.",
        }
