"""IA meteorológica local em CPU (Etapa 06) — biblioteca padrão Python, zero `pickle`.

Garantias:
- Artefatos estritamente em JSON com verificação SHA-256 antes de cada inferência.
- Separação estrita entre `buri-sede` e `aracacu`.
- Rejeita reanálise como alvo; usa apenas `prospective_live` + observações `valid`.
- Validação cronológica em janela crescente (`>= 3` dobras), zero vazamento temporal.
- Portão de ativação rigoroso: ganho relativo >= 2%, IC 95% bootstrap em blocos > 0,
  e autorização explícita (`authorized: true`). Nunca promove automaticamente.
- 3 falhas técnicas consecutivas ou corrupção SHA-256 suspendem imediatamente e
  ativam fallback para a referência.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import sqlite3
import uuid
from typing import Any

from buri_tempo.config import MODEL_PRODUCTS, POINTS, VARIABLES
from buri_tempo.storage import Repository, load_hourly_observations
from buri_tempo.time_utils import format_utc, latest_causal_availability, utc_now

DEFAULT_MIN_PAIRS = 40
ACTIVATION_MIN_RELATIVE_GAIN_PCT = 2.0
MAX_CONSECUTIVE_FAILURES = 3


class MlValidationError(ValueError):
    """Entrada inválida de ML (HTTP 422)."""


class MlConflictError(RuntimeError):
    """Conflito de estado/elegibilidade de ML (HTTP 409)."""


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sigmoid(z: float) -> float:
    zc = max(-35.0, min(35.0, z))
    return 1.0 / (1.0 + math.exp(-zc))


# ---------- Solvers numéricos puros em Python (CPU) ----------


def fit_ridge(X: list[list[float]], y: list[float], alpha: float = 1.0) -> tuple[float, list[float]]:
    """Regressão Ridge com intercepto via eliminação gaussiana com pivotamento parcial."""
    n = len(X)
    if n == 0:
        return 0.0, []
    p = len(X[0])
    # Centraliza y para intercepto não regularizado
    y_mean = sum(y) / n
    yc = [yi - y_mean for yi in y]
    x_means = [sum(X[i][j] for i in range(n)) / n for j in range(p)]
    Xc = [[X[i][j] - x_means[j] for j in range(p)] for i in range(n)]

    # (X^T X + alpha * I) w = X^T y
    A = [[0.0] * p for _ in range(p)]
    b = [0.0] * p
    for j in range(p):
        for k in range(p):
            s = sum(Xc[i][j] * Xc[i][k] for i in range(n))
            if j == k:
                s += alpha
            A[j][k] = s
        b[j] = sum(Xc[i][j] * yc[i] for i in range(n))

    # Eliminação gaussiana com pivotamento parcial
    for col in range(p):
        pivot_row = max(range(col, p), key=lambda r: abs(A[r][col]))
        A[col], A[pivot_row] = A[pivot_row], A[col]
        b[col], b[pivot_row] = b[pivot_row], b[col]
        piv = A[col][col]
        if abs(piv) < 1e-12:
            continue
        for r in range(col + 1, p):
            factor = A[r][col] / piv
            for c in range(col, p):
                A[r][c] -= factor * A[col][c]
            b[r] -= factor * b[col]

    weights = [0.0] * p
    for r in range(p - 1, -1, -1):
        piv = A[r][r]
        if abs(piv) < 1e-12:
            weights[r] = 0.0
            continue
        s = sum(A[r][c] * weights[c] for c in range(r + 1, p))
        weights[r] = (b[r] - s) / piv

    intercept = y_mean - sum(weights[j] * x_means[j] for j in range(p))
    return intercept, weights


def fit_convex_blend(
    model_matrix: list[list[float]], y: list[float], steps: int = 200, lr: float = 0.05
) -> list[float]:
    """Combinação linear convexa: pesos w >= 0 e sum(w) == 1 (projeção simplex)."""
    n = len(model_matrix)
    if n == 0:
        return []
    k = len(model_matrix[0])
    w = [1.0 / k] * k

    def _project_simplex(vec: list[float]) -> list[float]:
        u = sorted(vec, reverse=True)
        cssv = 0.0
        rho = -1
        for i, ui in enumerate(u):
            cssv += ui
            if ui - (cssv - 1.0) / (i + 1) > 0:
                rho = i
        if rho < 0:
            return [1.0 / len(vec)] * len(vec)
        theta = (sum(u[: rho + 1]) - 1.0) / (rho + 1)
        return [max(0.0, vi - theta) for vi in vec]

    for _ in range(steps):
        grads = [0.0] * k
        for i in range(n):
            pred = sum(w[j] * model_matrix[i][j] for j in range(k))
            err = pred - y[i]
            for j in range(k):
                grads[j] += (2.0 / n) * err * model_matrix[i][j]
        w = _project_simplex([w[j] - lr * grads[j] for j in range(k)])
    return w


def fit_logistic_l2(
    X: list[list[float]], y: list[float], l2: float = 0.5, lr: float = 0.1, steps: int = 300
) -> tuple[float, list[float]]:
    """Regressão logística regularizada L2 em CPU (saída estritamente em [0, 1])."""
    n = len(X)
    if n == 0:
        return 0.0, []
    p = len(X[0])
    w = [0.0] * p
    b = 0.0
    for _ in range(steps):
        grad_w = [l2 * w[j] / n for j in range(p)]
        grad_b = 0.0
        for i in range(n):
            z = b + sum(w[j] * X[i][j] for j in range(p))
            prob = _sigmoid(z)
            diff = prob - y[i]
            grad_b += diff / n
            for j in range(p):
                grad_w[j] += (diff * X[i][j]) / n
        b -= lr * grad_b
        w = [w[j] - lr * grad_w[j] for j in range(p)]
    return b, w


def block_bootstrap_ci95(
    gains: list[float], seed: int = 42, iterations: int = 300, block_size: int = 3
) -> tuple[float, float]:
    """Bootstrap pareado em blocos determinístico para IC 95% de (perda_ref - perda_cand)."""
    n = len(gains)
    if n == 0:
        return 0.0, 0.0
    if n == 1:
        return gains[0], gains[0]
    rng = random.Random(seed)
    bs = max(1, min(block_size, n))
    means: list[float] = []
    for _ in range(iterations):
        sample: list[float] = []
        while len(sample) < n:
            start = rng.randint(0, n - bs)
            sample.extend(gains[start : start + bs])
        sample = sample[:n]
        means.append(sum(sample) / n)
    means.sort()
    lo_idx = int(0.025 * (len(means) - 1))
    hi_idx = int(0.975 * (len(means) - 1))
    return round(means[lo_idx], 6), round(means[hi_idx], 6)


def predict_from_artifact(artifact: dict[str, Any], features: dict[str, Any]) -> float:
    """Executa inferência determinística a partir de artefato JSON validado."""
    mtype = artifact["modelType"]
    if mtype == "ridge_residual":
        ref = float(features["baseline"])
        vec = [float(features["values"][k]) for k in artifact["featureKeys"]]
        residual = float(artifact["intercept"]) + sum(
            float(w) * x for w, x in zip(artifact["weights"], vec)
        )
        pred = ref + residual
    elif mtype == "convex_blend":
        vec = [float(features["values"][k]) for k in artifact["featureKeys"]]
        pred = sum(float(w) * x for w, x in zip(artifact["weights"], vec))
    elif mtype == "logistic_l2":
        vec = [float(features["values"][k]) for k in artifact["featureKeys"]]
        z = float(artifact["intercept"]) + sum(
            float(w) * x for w, x in zip(artifact["weights"], vec)
        )
        pred = _sigmoid(z)
        if not (0.0 <= pred <= 1.0):
            raise ValueError("Probabilidade fora de [0, 1].")
    else:
        raise ValueError(f"Tipo de modelo não suportado: {mtype}")

    if not math.isfinite(pred):
        raise ValueError("Previsão não finita (NaN/Inf).")
    if artifact.get("variable") == "precipitation" and pred < 0.0:
        raise ValueError("Previsão de chuva negativa.")
    return pred


class MlService:
    """Orquestrador de prontidão, experimentos, shadow, ativação, monitoramento e rollback."""

    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def _default_station(self, point_id: str) -> str:
        return "sp-aguas-e5-051" if point_id == "buri-sede" else "sp-aguas-e5-074"

    def _collect_eligible_rows(
        self, point_id: str, variable: str, station_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Coleta pares cronológicos `prospective_live` + observação `valid` (anti-vazamento)."""
        st_id = station_id or self._default_station(point_id)
        obs_var = "precipitation" if variable == "precipitation_probability" else variable
        conn = self.repo.connect()
        try:
            obs_map = load_hourly_observations(conn, st_id, obs_var)
            if not obs_map:
                return []
            # Previsão emitida depois do início do período previsto vazaria o resultado
            latest_allowed = {
                t: latest_causal_availability(t, VARIABLES[variable].temporal_meaning) for t in obs_map
            }

            if variable == "precipitation_probability":
                fc_rows = conn.execute(
                    """
                    SELECT fh.valid_at_utc, p.available_at_utc, fh.precipitation_probability AS fval
                    FROM forecast_hours fh
                    JOIN snapshots s ON s.id = fh.snapshot_id
                    JOIN publications p ON p.cycle_id = s.cycle_id AND p.point_id = s.point_id
                    WHERE p.point_id = ? AND s.product = 'auto' AND fh.precipitation_probability IS NOT NULL
                    ORDER BY p.available_at_utc DESC
                    """,
                    (point_id,),
                ).fetchall()
                seen: set[str] = set()
                out: list[dict[str, Any]] = []
                for r in fc_rows:
                    vt = str(r["valid_at_utc"])
                    if vt not in obs_map or vt in seen:
                        continue
                    if str(r["available_at_utc"]) > latest_allowed[vt]:
                        continue
                    seen.add(vt)
                    prob01 = max(0.0, min(1.0, float(r["fval"]) / 100.0))
                    out.append(
                        {
                            "validAtUtc": vt,
                            "availableAtUtc": str(r["available_at_utc"]),
                            "baseline": prob01,
                            "values": {"auto_prob": prob01},
                            "target": 1.0 if obs_map[vt] >= 0.1 else 0.0,
                        }
                    )
                out.sort(key=lambda x: x["validAtUtc"])
                return out

            # Variável escalar dos 4 modelos
            fc_rows = conn.execute(
                f"""
                SELECT fh.valid_at_utc, p.available_at_utc, s.product, fh.{variable} AS fval
                FROM forecast_hours fh
                JOIN snapshots s ON s.id = fh.snapshot_id
                JOIN publications p ON p.cycle_id = s.cycle_id AND p.point_id = s.point_id
                WHERE p.point_id = ? AND s.product IN ('ecmwf_ifs', 'gfs_global', 'icon_global', 'gem_global')
                  AND fh.{variable} IS NOT NULL
                ORDER BY p.available_at_utc DESC
                """,
                (point_id,),
            ).fetchall()
            grouped: dict[str, dict[str, float]] = {}
            avail_map: dict[str, str] = {}
            for r in fc_rows:
                vt = str(r["valid_at_utc"])
                if vt not in obs_map or str(r["available_at_utc"]) > latest_allowed[vt]:
                    continue
                prod = str(r["product"])
                grouped.setdefault(vt, {})
                if prod not in grouped[vt]:
                    grouped[vt][prod] = float(r["fval"])
                    avail_map[vt] = str(r["available_at_utc"])
            out = []
            for vt in sorted(grouped):
                vals = grouped[vt]
                if len(vals) < 4:
                    continue
                ordered = sorted(vals[m] for m in MODEL_PRODUCTS)
                med = (ordered[1] + ordered[2]) / 2.0
                out.append(
                    {
                        "validAtUtc": vt,
                        "availableAtUtc": avail_map[vt],
                        "baseline": med,
                        "values": {m: vals[m] for m in MODEL_PRODUCTS},
                        "target": obs_map[vt],
                    }
                )
            return out
        finally:
            conn.close()

    def get_readiness(self, point_id: str = "buri-sede", min_pairs: int = DEFAULT_MIN_PAIRS) -> dict[str, Any]:
        self.repo.migrate()
        if point_id not in POINTS:
            raise MlValidationError(f"Ponto inválido: {point_id}")
        items = []
        for var in ("temperature_2m", "precipitation_probability"):
            rows = self._collect_eligible_rows(point_id, var)
            n = len(rows)
            ready = n >= min_pairs
            items.append(
                {
                    "pointId": point_id,
                    "variable": var,
                    "eligiblePairs": n,
                    "minRequiredPairs": min_pairs,
                    "status": "pronto" if ready else "amostra_insuficiente",
                    "note": (
                        "Volume suficiente para experimento controlado em CPU."
                        if ready
                        else f"Coleta prospectiva e medições válidas insuficientes ({n}/{min_pairs})."
                    ),
                }
            )
        return {"pointId": point_id, "items": items}

    def run_experiment(self, spec: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
        self.repo.migrate()
        point_id = str(spec.get("pointId") or "buri-sede").strip()
        if point_id not in POINTS:
            raise MlValidationError(f"Ponto inválido: {point_id}")
        variable = str(spec.get("variable") or "temperature_2m").strip()
        if variable not in ("temperature_2m", "precipitation_probability"):
            raise MlValidationError("Variável suportada nesta etapa: 'temperature_2m' ou 'precipitation_probability'.")
        seed = int(spec.get("seed", 42))
        min_pairs = max(12, int(spec.get("minPairs", DEFAULT_MIN_PAIRS)))
        req_type = str(spec.get("candidateType") or "auto").strip()
        if req_type == "auto":
            model_type = "logistic_l2" if variable == "precipitation_probability" else "ridge_residual"
        else:
            model_type = req_type
        if model_type not in ("ridge_residual", "convex_blend", "logistic_l2"):
            raise MlValidationError(f"Tipo de candidato inválido: {model_type}")

        rows = self._collect_eligible_rows(point_id, variable, station_id=spec.get("stationId"))
        now_str = format_utc(utc_now())
        exp_id = f"mlexp-{uuid.uuid4().hex[:12]}"

        conn = self.repo.connect()
        try:
            if len(rows) < min_pairs:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO ml_experiments (
                            id, point_id, variable, candidate_type, status, seed, folds,
                            pair_count, summary_json, created_at_utc
                        ) VALUES (?, ?, ?, ?, 'amostra_insuficiente', ?, 3, ?, ?, ?)
                        """,
                        (
                            exp_id, point_id, variable, model_type, seed, len(rows),
                            json.dumps({"note": f"Pares elegíveis ({len(rows)}) abaixo do mínimo ({min_pairs})."}),
                            now_str,
                        ),
                    )
                exp_row = conn.execute("SELECT * FROM ml_experiments WHERE id = ?", (exp_id,)).fetchone()
                return self._format_experiment(exp_row), None

            # Validação cronológica em janela crescente (3 dobras)
            n = len(rows)
            folds = 3
            fold_size = max(1, n // (folds + 1))
            feature_keys = ["auto_prob"] if variable == "precipitation_probability" else list(MODEL_PRODUCTS)
            base_losses: list[float] = []
            cand_losses: list[float] = []
            fold_records: list[tuple[int, int, int, float, float]] = []

            for f_idx in range(1, folds + 1):
                split = f_idx * fold_size
                train = rows[:split]
                val = rows[split : split + fold_size]
                if not train or not val:
                    continue
                X_tr = [[r["values"][k] for k in feature_keys] for r in train]
                if model_type == "ridge_residual":
                    y_res = [r["target"] - r["baseline"] for r in train]
                    intercept, weights = fit_ridge(X_tr, y_res, alpha=1.0)
                    art = {"modelType": model_type, "variable": variable, "featureKeys": feature_keys, "intercept": intercept, "weights": weights}
                elif model_type == "convex_blend":
                    y_tr = [r["target"] for r in train]
                    weights = fit_convex_blend(X_tr, y_tr)
                    art = {"modelType": model_type, "variable": variable, "featureKeys": feature_keys, "weights": weights}
                else:
                    y_bin = [r["target"] for r in train]
                    intercept, weights = fit_logistic_l2(X_tr, y_bin)
                    art = {"modelType": model_type, "variable": variable, "featureKeys": feature_keys, "intercept": intercept, "weights": weights}

                f_base: list[float] = []
                f_cand: list[float] = []
                for vr in val:
                    pred = predict_from_artifact(art, vr)
                    if variable == "precipitation_probability":
                        bl = (vr["baseline"] - vr["target"]) ** 2
                        cl = (pred - vr["target"]) ** 2
                    else:
                        bl = abs(vr["baseline"] - vr["target"])
                        cl = abs(pred - vr["target"])
                    f_base.append(bl)
                    f_cand.append(cl)
                    base_losses.append(bl)
                    cand_losses.append(cl)
                fold_records.append((f_idx, len(train), len(val), sum(f_base) / len(f_base), sum(f_cand) / len(f_cand)))

            # Treina artefato final em todos os pares elegíveis
            X_all = [[r["values"][k] for k in feature_keys] for r in rows]
            if model_type == "ridge_residual":
                intercept, weights = fit_ridge(X_all, [r["target"] - r["baseline"] for r in rows], alpha=1.0)
                final_art = {"modelType": model_type, "variable": variable, "featureKeys": feature_keys, "intercept": intercept, "weights": weights}
            elif model_type == "convex_blend":
                weights = fit_convex_blend(X_all, [r["target"] for r in rows])
                final_art = {"modelType": model_type, "variable": variable, "featureKeys": feature_keys, "weights": weights}
            else:
                intercept, weights = fit_logistic_l2(X_all, [r["target"] for r in rows])
                final_art = {"modelType": model_type, "variable": variable, "featureKeys": feature_keys, "intercept": intercept, "weights": weights}

            art_json = json.dumps(final_art, sort_keys=True, ensure_ascii=False)
            art_sha = _sha256_text(art_json)

            base_mean = sum(base_losses) / len(base_losses) if base_losses else 0.0
            cand_mean = sum(cand_losses) / len(cand_losses) if cand_losses else 0.0
            gains = [bl - cl for bl, cl in zip(base_losses, cand_losses)]
            rel_gain = ((base_mean - cand_mean) / base_mean * 100.0) if base_mean > 0 else 0.0
            ci_lo, ci_hi = block_bootstrap_ci95(gains, seed=seed)
            metric_name = "Brier" if variable == "precipitation_probability" else "MAE"

            eligible = (
                base_mean > 0.0
                and rel_gain >= ACTIVATION_MIN_RELATIVE_GAIN_PCT
                and ci_lo > 0.0
            )
            reason = (
                f"Elegível: ganho relativo de {rel_gain:.2f}% >= 2,00% e IC 95% bootstrap ({ci_lo:.4f}, {ci_hi:.4f}) > 0."
                if eligible
                else f"Inelegível: ganho={rel_gain:.2f}% (mín. 2,00%), IC 95% bootstrap=({ci_lo:.4f}, {ci_hi:.4f})."
            )
            model_id = f"mlmod-{uuid.uuid4().hex[:12]}"

            with conn:
                conn.execute(
                    """
                    INSERT INTO ml_experiments (
                        id, point_id, variable, candidate_type, status, seed, folds,
                        pair_count, summary_json, created_at_utc
                    ) VALUES (?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?)
                    """,
                    (
                        exp_id, point_id, variable, model_type, seed, len(fold_records), len(rows),
                        json.dumps({"relativeGainPct": round(rel_gain, 4), "eligible": eligible}),
                        now_str,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO ml_models (
                        id, experiment_id, point_id, variable, model_type,
                        artifact_json, artifact_sha256, status, eligible_for_activation,
                        metric_name, baseline_metric, candidate_metric, relative_gain_pct,
                        bootstrap_ci95_low, bootstrap_ci95_high, sample_count, reason, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'candidate', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        model_id, exp_id, point_id, variable, model_type,
                        art_json, art_sha, 1 if eligible else 0, metric_name,
                        round(base_mean, 6), round(cand_mean, 6), round(rel_gain, 4),
                        ci_lo, ci_hi, len(base_losses), reason, now_str,
                    ),
                )
                for fn, tr_n, va_n, bm, cm in fold_records:
                    conn.execute(
                        """
                        INSERT INTO ml_evaluations (
                            model_id, fold_number, train_size, val_size, baseline_metric, candidate_metric
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (model_id, fn, tr_n, va_n, round(bm, 6), round(cm, 6)),
                    )

            exp_row = conn.execute("SELECT * FROM ml_experiments WHERE id = ?", (exp_id,)).fetchone()
            mod_row = conn.execute("SELECT * FROM ml_models WHERE id = ?", (model_id,)).fetchone()
            return self._format_experiment(exp_row), self._format_model(mod_row)
        finally:
            conn.close()

    def _format_experiment(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "pointId": str(r["point_id"]),
            "variable": str(r["variable"]),
            "candidateType": str(r["candidate_type"]),
            "status": str(r["status"]),
            "seed": int(r["seed"]),
            "folds": int(r["folds"]),
            "pairCount": int(r["pair_count"]),
            "summary": json.loads(r["summary_json"]),
            "createdAtUtc": str(r["created_at_utc"]),
        }

    def _format_model(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "experimentId": str(r["experiment_id"]),
            "pointId": str(r["point_id"]),
            "variable": str(r["variable"]),
            "modelType": str(r["model_type"]),
            "artifactSha256": str(r["artifact_sha256"]),
            "status": str(r["status"]),
            "eligibleForActivation": bool(r["eligible_for_activation"]),
            "metricName": str(r["metric_name"]),
            "baselineMetric": r["baseline_metric"],
            "candidateMetric": r["candidate_metric"],
            "relativeGainPct": r["relative_gain_pct"],
            "bootstrapCi95Low": r["bootstrap_ci95_low"],
            "bootstrapCi95High": r["bootstrap_ci95_high"],
            "sampleCount": int(r["sample_count"]),
            "reason": str(r["reason"]),
            "createdAtUtc": str(r["created_at_utc"]),
        }

    def _format_deployment(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "modelId": str(r["model_id"]),
            "pointId": str(r["point_id"]),
            "variable": str(r["variable"]),
            "mode": str(r["mode"]),
            "status": str(r["status"]),
            "consecutiveFailures": int(r["consecutive_failures"]),
            "authorized": bool(r["authorized"]),
            "createdAtUtc": str(r["created_at_utc"]),
            "updatedAtUtc": str(r["updated_at_utc"]),
        }

    def list_experiments(self, limit: int = 25) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            total = int(conn.execute("SELECT COUNT(*) FROM ml_experiments").fetchone()[0])
            rows = conn.execute(
                "SELECT * FROM ml_experiments ORDER BY created_at_utc DESC LIMIT ?",
                (max(1, min(100, int(limit))),),
            ).fetchall()
            return {"items": [self._format_experiment(r) for r in rows], "totalCount": total}
        finally:
            conn.close()

    def get_experiment(self, exp_id: str) -> dict[str, Any] | None:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT * FROM ml_experiments WHERE id = ?", (exp_id,)).fetchone()
            return self._format_experiment(r) if r else None
        finally:
            conn.close()

    def list_models(self, point_id: str | None = None, variable: str | None = None) -> dict[str, Any]:
        self.repo.migrate()
        clauses: list[str] = []
        params: list[Any] = []
        if point_id:
            clauses.append("point_id = ?")
            params.append(point_id)
        if variable:
            clauses.append("variable = ?")
            params.append(variable)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM ml_models {where} ORDER BY created_at_utc DESC", params
            ).fetchall()
            return {"items": [self._format_model(r) for r in rows]}
        finally:
            conn.close()

    def get_model(self, model_id: str) -> dict[str, Any] | None:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT * FROM ml_models WHERE id = ?", (model_id,)).fetchone()
            if r is None:
                return None
            out = self._format_model(r)
            out["evaluations"] = [
                dict(e)
                for e in conn.execute(
                    "SELECT fold_number, train_size, val_size, baseline_metric, candidate_metric FROM ml_evaluations WHERE model_id = ? ORDER BY fold_number",
                    (model_id,),
                ).fetchall()
            ]
            dep = conn.execute(
                "SELECT * FROM ml_deployments WHERE model_id = ? ORDER BY updated_at_utc DESC LIMIT 1",
                (model_id,),
            ).fetchone()
            out["deployment"] = self._format_deployment(dep) if dep else None
            return out
        finally:
            conn.close()

    def start_shadow(self, model_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        self.repo.migrate()
        now_str = format_utc(utc_now())
        dep_id = f"mldep-{uuid.uuid4().hex[:12]}"
        conn = self.repo.connect()
        try:
            m = conn.execute("SELECT * FROM ml_models WHERE id = ?", (model_id,)).fetchone()
            if m is None:
                raise MlValidationError("Modelo não encontrado.")
            with conn:
                conn.execute("UPDATE ml_models SET status = 'shadow' WHERE id = ?", (model_id,))
                conn.execute(
                    """
                    INSERT INTO ml_deployments (
                        id, model_id, point_id, variable, mode, status,
                        consecutive_failures, authorized, created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, 'shadow', 'running', 0, 0, ?, ?)
                    """,
                    (dep_id, model_id, str(m["point_id"]), str(m["variable"]), now_str, now_str),
                )
                conn.execute(
                    """
                    INSERT INTO ml_monitoring_events (deployment_id, model_id, event_type, severity, message, created_at_utc)
                    VALUES (?, ?, 'shadow_started', 'info', 'Modelo colocado em modo sombra (não altera previsão oficial).', ?)
                    """,
                    (dep_id, model_id, now_str),
                )
            dep_r = conn.execute("SELECT * FROM ml_deployments WHERE id = ?", (dep_id,)).fetchone()
            mod_r = conn.execute("SELECT * FROM ml_models WHERE id = ?", (model_id,)).fetchone()
            return self._format_deployment(dep_r), self._format_model(mod_r)
        finally:
            conn.close()

    def activate_model(
        self, model_id: str, authorized: bool, note: str | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not authorized:
            raise MlValidationError("Ativação exige autorização explícita ('authorized: true').")
        self.repo.migrate()
        now_str = format_utc(utc_now())
        dep_id = f"mldep-{uuid.uuid4().hex[:12]}"
        conn = self.repo.connect()
        try:
            m = conn.execute("SELECT * FROM ml_models WHERE id = ?", (model_id,)).fetchone()
            if m is None:
                raise MlValidationError("Modelo não encontrado.")
            if not bool(m["eligible_for_activation"]):
                raise MlConflictError(
                    "Modelo inelegível para ativação (não atingiu ganho >= 2% e/ou IC 95% bootstrap > 0)."
                )
            with conn:
                conn.execute("UPDATE ml_models SET status = 'active' WHERE id = ?", (model_id,))
                conn.execute(
                    """
                    INSERT INTO ml_deployments (
                        id, model_id, point_id, variable, mode, status,
                        consecutive_failures, authorized, authorization_note, created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, 'active', 'running', 0, 1, ?, ?, ?)
                    """,
                    (dep_id, model_id, str(m["point_id"]), str(m["variable"]), note, now_str, now_str),
                )
                conn.execute(
                    """
                    INSERT INTO ml_monitoring_events (deployment_id, model_id, event_type, severity, message, created_at_utc)
                    VALUES (?, ?, 'activated', 'info', 'Modelo ativado com autorização explícita.', ?)
                    """,
                    (dep_id, model_id, now_str),
                )
            dep_r = conn.execute("SELECT * FROM ml_deployments WHERE id = ?", (dep_id,)).fetchone()
            mod_r = conn.execute("SELECT * FROM ml_models WHERE id = ?", (model_id,)).fetchone()
            return self._format_deployment(dep_r), self._format_model(mod_r)
        finally:
            conn.close()

    def rollback_deployment(self, deployment_id: str, reason: str = "Reversão solicitada pelo operador.") -> tuple[dict[str, Any], dict[str, Any]]:
        self.repo.migrate()
        now_str = format_utc(utc_now())
        conn = self.repo.connect()
        try:
            dep = conn.execute("SELECT * FROM ml_deployments WHERE id = ?", (deployment_id,)).fetchone()
            if dep is None:
                raise MlValidationError("Deployment não encontrado.")
            model_id = str(dep["model_id"])
            with conn:
                conn.execute(
                    "UPDATE ml_deployments SET status = 'rolled_back', updated_at_utc = ? WHERE id = ?",
                    (now_str, deployment_id),
                )
                conn.execute("UPDATE ml_models SET status = 'rolled_back' WHERE id = ?", (model_id,))
                conn.execute(
                    """
                    INSERT INTO ml_monitoring_events (deployment_id, model_id, event_type, severity, message, created_at_utc)
                    VALUES (?, ?, 'rollback', 'warning', ?, ?)
                    """,
                    (deployment_id, model_id, reason, now_str),
                )
            dep_r = conn.execute("SELECT * FROM ml_deployments WHERE id = ?", (deployment_id,)).fetchone()
            mod_r = conn.execute("SELECT * FROM ml_models WHERE id = ?", (model_id,)).fetchone()
            return self._format_deployment(dep_r), self._format_model(mod_r)
        finally:
            conn.close()

    def predict_with_guard(
        self,
        deployment_id: str,
        valid_at_utc: str,
        features: dict[str, Any],
    ) -> dict[str, Any]:
        """Executa inferência verificando SHA-256 e aplicando fallback + suspensão após 3 falhas."""
        now_str = format_utc(utc_now())
        ref_val = float(features["baseline"])
        conn = self.repo.connect()
        try:
            dep = conn.execute("SELECT * FROM ml_deployments WHERE id = ?", (deployment_id,)).fetchone()
            if dep is None:
                raise MlValidationError("Deployment não encontrado.")
            model = conn.execute("SELECT * FROM ml_models WHERE id = ?", (str(dep["model_id"]),)).fetchone()
            if model is None:
                raise MlValidationError("Modelo não encontrado.")

            art_json = str(model["artifact_json"])
            expected_sha = str(model["artifact_sha256"])
            actual_sha = _sha256_text(art_json)

            # Integridade SHA-256 comprometida -> suspensão IMEDIATA
            if actual_sha != expected_sha:
                with conn:
                    conn.execute(
                        "UPDATE ml_deployments SET status = 'suspended', updated_at_utc = ? WHERE id = ?",
                        (now_str, deployment_id),
                    )
                    conn.execute("UPDATE ml_models SET status = 'suspended' WHERE id = ?", (str(model["id"]),))
                    conn.execute(
                        """
                        INSERT INTO ml_predictions (
                            model_id, deployment_id, mode, point_id, variable, valid_at_utc,
                            reference_value, predicted_value, fallback_used, error_reason, created_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 'sha256_mismatch', ?)
                        """,
                        (str(model["id"]), deployment_id, str(dep["mode"]), str(dep["point_id"]), str(dep["variable"]), valid_at_utc, ref_val, ref_val, now_str),
                    )
                    conn.execute(
                        """
                        INSERT INTO ml_monitoring_events (deployment_id, model_id, event_type, severity, message, created_at_utc)
                        VALUES (?, ?, 'integrity_failure', 'critical', 'Hash SHA-256 do artefato não confere; modelo suspenso e fallback acionado.', ?)
                        """,
                        (deployment_id, str(model["id"]), now_str),
                    )
                return {"value": ref_val, "fallbackUsed": True, "suspended": True, "errorReason": "sha256_mismatch"}

            try:
                artifact = json.loads(art_json)
                pred = predict_from_artifact(artifact, features)
                with conn:
                    conn.execute(
                        "UPDATE ml_deployments SET consecutive_failures = 0, updated_at_utc = ? WHERE id = ?",
                        (now_str, deployment_id),
                    )
                    conn.execute(
                        """
                        INSERT INTO ml_predictions (
                            model_id, deployment_id, mode, point_id, variable, valid_at_utc,
                            reference_value, predicted_value, fallback_used, error_reason, created_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?)
                        """,
                        (str(model["id"]), deployment_id, str(dep["mode"]), str(dep["point_id"]), str(dep["variable"]), valid_at_utc, ref_val, round(pred, 4), now_str),
                    )
                return {"value": round(pred, 4), "fallbackUsed": False, "suspended": False, "errorReason": None}
            except Exception as exc:
                new_fails = int(dep["consecutive_failures"]) + 1
                should_suspend = new_fails >= MAX_CONSECUTIVE_FAILURES
                with conn:
                    conn.execute(
                        """
                        UPDATE ml_deployments
                        SET consecutive_failures = ?, status = ?, updated_at_utc = ?
                        WHERE id = ?
                        """,
                        (new_fails, "suspended" if should_suspend else str(dep["status"]), now_str, deployment_id),
                    )
                    if should_suspend:
                        conn.execute("UPDATE ml_models SET status = 'suspended' WHERE id = ?", (str(model["id"]),))
                        conn.execute(
                            """
                            INSERT INTO ml_monitoring_events (deployment_id, model_id, event_type, severity, message, created_at_utc)
                            VALUES (?, ?, 'auto_suspended', 'critical', '3 falhas técnicas consecutivas; deployment suspenso e fallback acionado.', ?)
                            """,
                            (deployment_id, str(model["id"]), now_str),
                        )
                    conn.execute(
                        """
                        INSERT INTO ml_predictions (
                            model_id, deployment_id, mode, point_id, variable, valid_at_utc,
                            reference_value, predicted_value, fallback_used, error_reason, created_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                        """,
                        (str(model["id"]), deployment_id, str(dep["mode"]), str(dep["point_id"]), str(dep["variable"]), valid_at_utc, ref_val, ref_val, str(exc)[:200], now_str),
                    )
                return {"value": ref_val, "fallbackUsed": True, "suspended": should_suspend, "errorReason": str(exc)}
        finally:
            conn.close()

    def list_predictions(self, model_id: str | None = None, limit: int = 50) -> dict[str, Any]:
        self.repo.migrate()
        clauses = ["model_id = ?"] if model_id else []
        params: list[Any] = [model_id] if model_id else []
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM ml_predictions {where} ORDER BY id DESC LIMIT ?",
                (*params, max(1, min(200, int(limit)))),
            ).fetchall()
            return {
                "items": [
                    {
                        "id": int(r["id"]),
                        "modelId": str(r["model_id"]),
                        "deploymentId": r["deployment_id"],
                        "mode": str(r["mode"]),
                        "pointId": str(r["point_id"]),
                        "variable": str(r["variable"]),
                        "validAtUtc": str(r["valid_at_utc"]),
                        "referenceValue": r["reference_value"],
                        "predictedValue": r["predicted_value"],
                        "fallbackUsed": bool(r["fallback_used"]),
                        "errorReason": r["error_reason"],
                        "createdAtUtc": str(r["created_at_utc"]),
                    }
                    for r in rows
                ]
            }
        finally:
            conn.close()

    def get_monitoring(self, limit: int = 50) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            deps = conn.execute("SELECT * FROM ml_deployments ORDER BY updated_at_utc DESC LIMIT 50").fetchall()
            evts = conn.execute(
                "SELECT * FROM ml_monitoring_events ORDER BY id DESC LIMIT ?",
                (max(1, min(200, int(limit))),),
            ).fetchall()
            return {
                "deployments": [self._format_deployment(d) for d in deps],
                "events": [
                    {
                        "id": int(e["id"]),
                        "deploymentId": e["deployment_id"],
                        "modelId": e["model_id"],
                        "eventType": str(e["event_type"]),
                        "severity": str(e["severity"]),
                        "message": str(e["message"]),
                        "createdAtUtc": str(e["created_at_utc"]),
                    }
                    for e in evts
                ],
            }
        finally:
            conn.close()
