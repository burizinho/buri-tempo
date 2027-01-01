"""Central de avisos e Web Push (Etapa 08 — estritamente `dry_run`, `PUSH_ENABLED=false`)."""

from __future__ import annotations

import hashlib
import os
import urllib.parse
import uuid
from datetime import datetime, timedelta
from typing import Any

from buri_tempo.config import POINTS, POINT_IDS, TIMEZONE_LOCAL
from buri_tempo.storage import Repository
from buri_tempo.time_utils import LOCAL_TZ, format_utc, parse_utc, utc_now

# Mesmo limite de "dados antigos" da interface (LIMITS.STALE_DATA_MINUTES)
MAX_PUBLICATION_AGE = timedelta(minutes=360)
FORECAST_HORIZON = timedelta(hours=24)

SEVERITY_ORDER = {"info": 0, "aviso": 1, "alerta": 2, "critico": 3}


class AlertValidationError(ValueError):
    """Entrada inválida de avisos/push (HTTP 422)."""


def mask_endpoint(endpoint: str) -> str:
    """Mascara URL de endpoint Web Push (nunca expõe o token completo)."""
    parsed = urllib.parse.urlsplit(endpoint.strip())
    host = parsed.netloc or "endpoint"
    digest = hashlib.sha256(endpoint.encode("utf-8")).hexdigest()[:8]
    return f"{parsed.scheme or 'https'}://{host}/...{digest}"


def is_in_quiet_hours(now_utc: datetime, quiet_start: str, quiet_end: str) -> bool:
    local_hm = now_utc.astimezone(LOCAL_TZ).strftime("%H:%M")
    if quiet_start <= quiet_end:
        return quiet_start <= local_hm < quiet_end
    return local_hm >= quiet_start or local_hm < quiet_end


def _compare(value: float, op: str, threshold: float) -> bool:
    if op == ">=":
        return value >= threshold
    if op == ">":
        return value > threshold
    if op == "<=":
        return value <= threshold
    if op == "<":
        return value < threshold
    return False


class AlertsService:
    """Avalia regras determinísticas, aplica deduplicação e horário de silêncio em modo `dry_run`."""

    def __init__(self, repo: Repository) -> None:
        self.repo = repo
        self.transport = "dry_run"
        self.push_enabled = False

    def get_rules(self) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            rows = conn.execute("SELECT * FROM alert_rules ORDER BY category, threshold").fetchall()
            return {
                "items": [
                    {
                        "id": str(r["id"]),
                        "name": str(r["name"]),
                        "category": str(r["category"]),
                        "variable": str(r["variable"]),
                        "operator": str(r["operator"]),
                        "threshold": float(r["threshold"]),
                        "severity": str(r["severity"]),
                        "cooldownMinutes": int(r["cooldown_minutes"]),
                        "enabled": bool(r["enabled"]),
                    }
                    for r in rows
                ]
            }
        finally:
            conn.close()

    def get_preferences(self) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT * FROM alert_preferences WHERE id = 1").fetchone()
            return {
                "quietStartLocal": str(r["quiet_start_local"]),
                "quietEndLocal": str(r["quiet_end_local"]),
                "minSeverity": str(r["min_severity"]),
                "enabled": bool(r["enabled"]),
                "timezone": TIMEZONE_LOCAL,
                "updatedAtUtc": str(r["updated_at_utc"]),
            }
        finally:
            conn.close()

    def update_preferences(self, spec: dict[str, Any]) -> dict[str, Any]:
        self.repo.migrate()
        cur = self.get_preferences()
        qs = str(spec.get("quietStartLocal") or cur["quietStartLocal"]).strip()
        qe = str(spec.get("quietEndLocal") or cur["quietEndLocal"]).strip()
        min_sev = str(spec.get("minSeverity") or cur["minSeverity"]).strip()
        if min_sev not in SEVERITY_ORDER:
            raise AlertValidationError("Severidade inválida. Use info, aviso, alerta ou critico.")
        enabled = bool(spec["enabled"]) if "enabled" in spec else cur["enabled"]
        now_str = format_utc(utc_now())
        conn = self.repo.connect()
        try:
            with conn:
                conn.execute(
                    "UPDATE alert_preferences SET quiet_start_local=?, quiet_end_local=?, min_severity=?, enabled=?, updated_at_utc=? WHERE id=1",
                    (qs, qe, min_sev, 1 if enabled else 0, now_str),
                )
        finally:
            conn.close()
        return self.get_preferences()

    def list_alerts(self, point_id: str | None = None, limit: int = 50) -> dict[str, Any]:
        self.repo.migrate()
        clauses = ["point_id = ?"] if point_id else []
        params: list[Any] = [point_id] if point_id else []
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM alert_events {where} ORDER BY triggered_at_utc DESC LIMIT ?",
                (*params, max(1, min(200, int(limit)))),
            ).fetchall()
            return {
                "items": [
                    {
                        "id": str(r["id"]),
                        "ruleId": str(r["rule_id"]),
                        "pointId": str(r["point_id"]),
                        "severity": str(r["severity"]),
                        "title": str(r["title"]),
                        "message": str(r["message"]),
                        "eventKey": str(r["event_key"]),
                        "transport": str(r["transport"]),
                        "quietHoursSuppressed": bool(r["quiet_hours_suppressed"]),
                        "triggeredAtUtc": str(r["triggered_at_utc"]),
                        "validAtUtc": str(r["valid_at_utc"]),
                    }
                    for r in rows
                ]
            }
        finally:
            conn.close()

    def evaluate(self, point_id: str | None = None, now_utc: datetime | None = None) -> dict[str, Any]:
        """Avalia as próximas 24 h da última publicação recente em modo `dry_run`."""
        self.repo.migrate()
        now = now_utc or utc_now()
        now_str = format_utc(now)
        prefs = self.get_preferences()
        in_quiet = is_in_quiet_hours(now, prefs["quietStartLocal"], prefs["quietEndLocal"])
        min_rank = SEVERITY_ORDER.get(prefs["minSeverity"], 0)
        targets = (point_id,) if point_id else POINT_IDS
        # O boletim climático tem geração própria; não é um limiar horário
        rules = [
            r for r in self.get_rules()["items"] if r["enabled"] and r["category"] != "climate_bulletin"
        ]
        horizon_end = format_utc(now + FORECAST_HORIZON)

        created: list[dict[str, Any]] = []
        dedup_count = 0
        quiet_count = 0
        stale_points: list[str] = []

        if not prefs["enabled"]:
            return {"evaluatedAtUtc": now_str, "transport": "dry_run", "createdCount": 0, "deduplicatedCount": 0, "suppressedQuietCount": 0, "stalePointIds": [], "items": []}

        conn = self.repo.connect()
        try:
            for pid in targets:
                if pid not in POINTS:
                    raise AlertValidationError(f"Ponto inválido: {pid}")
                pub = self.repo.get_latest_publication(pid)
                if not pub or not pub.get("hours"):
                    continue
                if now - parse_utc(pub["availableAtUtc"]) > MAX_PUBLICATION_AGE:
                    stale_points.append(pid)
                    continue
                upcoming = [h for h in pub["hours"] if now_str < h["validAtUtc"] <= horizon_end]
                for rule in rules:
                    if SEVERITY_ORDER.get(rule["severity"], 0) < min_rank:
                        continue
                    var = rule["variable"]
                    matched_hour = None
                    matched_val = None
                    for h in upcoming:
                        val = h["precipitation"]["median"] if var == "precipitation" else h.get("scalars", {}).get(var, {}).get("median")
                        if val is not None and _compare(float(val), rule["operator"], rule["threshold"]):
                            matched_hour = h["validAtUtc"]
                            matched_val = float(val)
                            break
                    if matched_hour is None or matched_val is None:
                        continue

                    event_key = f"{pid}|{rule['id']}|{matched_hour[:13]}"
                    suppressed = in_quiet and rule["severity"] != "critico"
                    existing = conn.execute(
                        "SELECT id, quiet_hours_suppressed FROM alert_events WHERE event_key = ?", (event_key,)
                    ).fetchone()
                    if existing is not None and (suppressed or not existing["quiet_hours_suppressed"]):
                        dedup_count += 1
                        continue

                    # Evento silenciado à noite não bloqueia o aviso quando o silêncio termina
                    recent = conn.execute(
                        """
                        SELECT 1 FROM alert_events
                        WHERE point_id = ? AND rule_id = ? AND triggered_at_utc > ?
                          AND quiet_hours_suppressed <= ?
                        LIMIT 1
                        """,
                        (
                            pid, rule["id"],
                            format_utc(now - timedelta(minutes=rule["cooldownMinutes"])),
                            1 if suppressed else 0,
                        ),
                    ).fetchone()
                    if recent is not None:
                        dedup_count += 1
                        continue
                    if suppressed:
                        quiet_count += 1
                    evt_id = str(existing["id"]) if existing is not None else f"alrt-{uuid.uuid4().hex[:12]}"
                    title = f"{rule['name']} — {POINTS[pid].short_name}"
                    msg = f"Previsto {matched_val:.1f} ({rule['operator']} {rule['threshold']:.1f}) em {matched_hour}. Transporte: dry_run."
                    with conn:
                        conn.execute(
                            """
                            INSERT INTO alert_events (
                                id, event_key, rule_id, point_id, severity, title, message,
                                transport, quiet_hours_suppressed, triggered_at_utc, valid_at_utc
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'dry_run', ?, ?, ?)
                            ON CONFLICT(event_key) DO UPDATE SET
                                message = excluded.message,
                                quiet_hours_suppressed = excluded.quiet_hours_suppressed,
                                triggered_at_utc = excluded.triggered_at_utc
                            """,
                            (evt_id, event_key, rule["id"], pid, rule["severity"], title, msg, 1 if suppressed else 0, now_str, matched_hour),
                        )
                        conn.execute(
                            "INSERT INTO alert_deliveries (event_id, channel, status, recorded_at_utc) VALUES (?, 'dry_run', ?, ?)",
                            (evt_id, "suppressed_quiet" if suppressed else "simulated_sent", now_str),
                        )
                    created.append(
                        {
                            "id": evt_id, "ruleId": rule["id"], "pointId": pid,
                            "severity": rule["severity"], "title": title, "message": msg,
                            "eventKey": event_key, "transport": "dry_run",
                            "quietHoursSuppressed": suppressed, "triggeredAtUtc": now_str,
                            "validAtUtc": matched_hour,
                            "variable": var, "value": matched_val,
                        }
                    )
        finally:
            conn.close()

        return {
            "evaluatedAtUtc": now_str,
            "transport": "dry_run",
            "createdCount": len(created),
            "deduplicatedCount": dedup_count,
            "suppressedQuietCount": quiet_count,
            "stalePointIds": stale_points,
            "items": created,
        }

    def record_deliveries(self, event_ids: list[str], channel: str, status: str, now_utc: datetime) -> None:
        """Registra o resultado de um envio real feito fora do modo `dry_run`."""
        conn = self.repo.connect()
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO alert_deliveries (event_id, channel, status, recorded_at_utc) VALUES (?, ?, ?, ?)",
                    [(event_id, channel, status, format_utc(now_utc)) for event_id in event_ids],
                )
        finally:
            conn.close()

    def get_push_status(self) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            cnt = int(conn.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0])
        finally:
            conn.close()
        return {
            "pushEnabled": False,
            "transport": "dry_run",
            "httpsRequiredForMobile": True,
            "subscriptionsCount": cnt,
            "note": "Web Push real desativado (PUSH_ENABLED=false, ALERT_TRANSPORT=dry_run). Nenhum envio externo ocorre.",
        }

    def list_push_subscriptions(self) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            rows = conn.execute("SELECT id, label, endpoint_masked, status, created_at_utc FROM push_subscriptions ORDER BY created_at_utc DESC").fetchall()
            return {
                "items": [
                    {
                        "id": str(r["id"]),
                        "label": str(r["label"]),
                        "endpointMasked": str(r["endpoint_masked"]),
                        "status": str(r["status"]),
                        "createdAtUtc": str(r["created_at_utc"]),
                    }
                    for r in rows
                ]
            }
        finally:
            conn.close()

    def register_push_subscription(self, endpoint: str, label: str = "Navegador local") -> dict[str, Any]:
        self.repo.migrate()
        ep = endpoint.strip()
        if not ep.startswith(("https://", "http://127.0.0.1", "http://localhost")):
            raise AlertValidationError("Endpoint Web Push deve usar HTTPS (ou loopback local).")
        ep_hash = hashlib.sha256(ep.encode("utf-8")).hexdigest()
        masked = mask_endpoint(ep)
        now_str = format_utc(utc_now())
        sub_id = f"psub-{uuid.uuid4().hex[:10]}"
        conn = self.repo.connect()
        try:
            existing = conn.execute("SELECT id, label, endpoint_masked, status, created_at_utc FROM push_subscriptions WHERE endpoint_hash = ?", (ep_hash,)).fetchone()
            if existing is not None:
                return {"id": str(existing["id"]), "label": str(existing["label"]), "endpointMasked": str(existing["endpoint_masked"]), "status": str(existing["status"]), "createdAtUtc": str(existing["created_at_utc"])}
            with conn:
                conn.execute(
                    "INSERT INTO push_subscriptions (id, label, endpoint_hash, endpoint_masked, status, created_at_utc) VALUES (?, ?, ?, ?, 'registered_dry_run', ?)",
                    (sub_id, label[:80], ep_hash, masked, now_str),
                )
            return {"id": sub_id, "label": label[:80], "endpointMasked": masked, "status": "registered_dry_run", "createdAtUtc": now_str}
        finally:
            conn.close()
