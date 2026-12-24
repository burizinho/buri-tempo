"""Camada de persistência SQLite WAL: lease atômico, payloads deduplicados, histórico e backup."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import shutil
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from buri_tempo import (
    ADAPTER_VERSION,
    ALGORITHM_VERSION,
    APP_VERSION,
    ORIGIN_PROSPECTIVE_LIVE,
    SCHEMA_VERSION,
)
from buri_tempo.config import ALL_VARIABLES, ATTRIBUTIONS, MODEL_PRODUCTS, POINTS, PRODUCTS, VARIABLES
from buri_tempo.domain import compute_hourly_consensus, compute_publication_summary
from buri_tempo.migrations import (
    LATEST_MIGRATION_VERSION,
    configure_connection,
    get_migration_version,
    run_migrations,
)
from buri_tempo.provider import ValidationResult
from buri_tempo.time_utils import (
    compute_due_slot_utc,
    compute_next_due_slot_utc,
    compute_operational_window,
    format_utc,
    is_lead_ahead_for_precipitation,
    parse_utc,
    utc_now,
)


def load_hourly_observations(
    conn: sqlite3.Connection,
    station_id: str,
    variable: str,
    from_date: str | None = None,
    to_date: str | None = None,
) -> dict[str, float]:
    """Observações `valid` com a mesma duração da previsão horária, por instante UTC.

    Totais diários (24 h) ficam de fora: não são comparáveis com o valor de uma hora.
    """
    duration = 0 if VARIABLES[variable].temporal_meaning == "instant" else 3600
    clauses = [
        "station_id = ?", "variable = ?", "quality = 'valid'", "value IS NOT NULL",
        "strftime('%s', interval_end_utc) - strftime('%s', interval_start_utc) = ?",
    ]
    params: list[Any] = [station_id, variable, duration]
    if from_date:
        clauses.append("observed_at_utc >= ?")
        params.append(f"{from_date}T00:00:00Z")
    if to_date:
        clauses.append("observed_at_utc <= ?")
        params.append(f"{to_date}T23:59:59Z")
    rows = conn.execute(
        f"SELECT observed_at_utc, value FROM observations WHERE {' AND '.join(clauses)}", params
    ).fetchall()
    return {str(r["observed_at_utc"]): float(r["value"]) for r in rows}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class StorageError(RuntimeError):
    """Erro operacional de armazenamento ou integridade."""


class LeaseLostError(StorageError):
    """Lançado quando um processo perde a propriedade da trava antes de gravar."""


class Repository:
    """Repositório SQLite com transações curtas e integridade referencial estrita."""

    def __init__(self, db_path: Path, min_free_bytes: int = 100 * 1024 * 1024) -> None:
        self.db_path = Path(db_path)
        self.min_free_bytes = min_free_bytes

    def _ensure_parent_dir(self) -> None:
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(
                f"Não foi possível criar/acessar diretório do banco: {exc}"
            ) from exc

    def check_disk_space(self) -> dict[str, Any]:
        self._ensure_parent_dir()
        usage = shutil.disk_usage(self.db_path.parent)
        ok = usage.free >= self.min_free_bytes
        return {
            "ok": ok,
            "freeBytes": int(usage.free),
            "totalBytes": int(usage.total),
            "minFreeBytes": int(self.min_free_bytes),
        }

    def connect(self) -> sqlite3.Connection:
        self._ensure_parent_dir()
        try:
            conn = sqlite3.connect(
                str(self.db_path),
                timeout=10.0,
                isolation_level=None,  # Controle explícito de transações
            )
            configure_connection(conn)
            return conn
        except sqlite3.Error as exc:
            raise StorageError(f"Falha ao abrir banco SQLite: {exc}") from exc

    def migrate(self) -> int:
        conn = self.connect()
        try:
            return run_migrations(conn)
        finally:
            conn.close()

    def db_info(self) -> dict[str, Any]:
        size_bytes = self.db_path.stat().st_size if self.db_path.exists() else 0
        wal_path = self.db_path.with_name(self.db_path.name + "-wal")
        wal_bytes = wal_path.stat().st_size if wal_path.exists() else 0
        conn = self.connect()
        try:
            mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
            mig = get_migration_version(conn)
            return {
                "ok": True,
                "engine": "sqlite",
                "walMode": str(mode).lower() == "wal",
                "foreignKeys": int(fk) == 1,
                "migrationVersion": mig,
                "latestMigrationVersion": LATEST_MIGRATION_VERSION,
                "sizeBytes": int(size_bytes),
                "walSizeBytes": int(wal_bytes),
            }
        finally:
            conn.close()

    # ---------- Trava exclusiva (lease atômico) ----------

    def acquire_lease(self, owner_id: str, ttl_seconds: int, now_utc: datetime) -> bool:
        now_str = format_utc(now_utc)
        expires_str = format_utc(now_utc + timedelta(seconds=ttl_seconds))
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                "SELECT owner_id, lease_expires_at_utc FROM scheduler_state WHERE id = 1"
            ).fetchone()
            if row is not None and row["owner_id"] and row["lease_expires_at_utc"]:
                current_owner = row["owner_id"]
                current_exp = parse_utc(row["lease_expires_at_utc"])
                if current_owner != owner_id and current_exp > now_utc:
                    conn.execute("ROLLBACK;")
                    return False
            conn.execute(
                """
                UPDATE scheduler_state
                SET owner_id = ?, lease_expires_at_utc = ?, heartbeat_at_utc = ?
                WHERE id = 1
                """,
                (owner_id, expires_str, now_str),
            )
            conn.execute("COMMIT;")
            return True
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def renew_lease(self, owner_id: str, ttl_seconds: int, now_utc: datetime) -> bool:
        now_str = format_utc(now_utc)
        expires_str = format_utc(now_utc + timedelta(seconds=ttl_seconds))
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.execute(
                """
                UPDATE scheduler_state
                SET lease_expires_at_utc = ?, heartbeat_at_utc = ?
                WHERE id = 1 AND owner_id = ?
                """,
                (expires_str, now_str, owner_id),
            )
            conn.execute("COMMIT;")
            return cur.rowcount == 1
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def assert_lease_owner(self, owner_id: str, now_utc: datetime) -> None:
        conn = self.connect()
        try:
            row = conn.execute(
                "SELECT owner_id, lease_expires_at_utc FROM scheduler_state WHERE id = 1"
            ).fetchone()
            if row is None or row["owner_id"] != owner_id:
                raise LeaseLostError("Trava pertence a outra execução.")
            if row["lease_expires_at_utc"] and parse_utc(row["lease_expires_at_utc"]) <= now_utc:
                raise LeaseLostError("Trava expirada antes da gravação.")
        finally:
            conn.close()

    def release_lease(self, owner_id: str) -> None:
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                UPDATE scheduler_state
                SET owner_id = NULL, lease_expires_at_utc = NULL
                WHERE id = 1 AND owner_id = ?
                """,
                (owner_id,),
            )
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def get_scheduler_state(self) -> dict[str, Any]:
        conn = self.connect()
        try:
            row = conn.execute("SELECT * FROM scheduler_state WHERE id = 1").fetchone()
            if row is None:
                return {}
            return dict(row)
        finally:
            conn.close()

    def set_quota_pause(
        self, paused_until_utc: datetime, reason: str, owner_id: str | None = None
    ) -> None:
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            if owner_id is not None:
                row = conn.execute(
                    "SELECT owner_id FROM scheduler_state WHERE id = 1"
                ).fetchone()
                if row and row["owner_id"] != owner_id:
                    conn.execute("ROLLBACK;")
                    raise LeaseLostError("Trava perdida ao gravar pausa por cota.")
            conn.execute(
                """
                UPDATE scheduler_state
                SET quota_paused_until_utc = ?, quota_pause_reason = ?
                WHERE id = 1
                """,
                (format_utc(paused_until_utc), reason[:300]),
            )
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def clear_quota_pause_if_expired(self, now_utc: datetime) -> None:
        conn = self.connect()
        try:
            row = conn.execute(
                "SELECT quota_paused_until_utc FROM scheduler_state WHERE id = 1"
            ).fetchone()
            if row and row["quota_paused_until_utc"]:
                if parse_utc(row["quota_paused_until_utc"]) <= now_utc:
                    with conn:
                        conn.execute(
                            """
                            UPDATE scheduler_state
                            SET quota_paused_until_utc = NULL, quota_pause_reason = NULL
                            WHERE id = 1
                            """
                        )
        finally:
            conn.close()

    # ---------- Orçamento de requisições ----------

    def get_budget_usage(self, now_utc: datetime) -> dict[str, int]:
        date_str = now_utc.strftime("%Y-%m-%d")
        month_str = now_utc.strftime("%Y-%m")
        conn = self.connect()
        try:
            daily = conn.execute(
                "SELECT COUNT(*) FROM budget_events WHERE date_utc = ?", (date_str,)
            ).fetchone()[0]
            monthly = conn.execute(
                "SELECT COUNT(*) FROM budget_events WHERE month_utc = ?", (month_str,)
            ).fetchone()[0]
            return {"dailyUsed": int(daily), "monthlyUsed": int(monthly)}
        finally:
            conn.close()

    def record_budget_event(
        self,
        at_utc: datetime,
        cycle_id: str,
        point_id: str,
        product: str,
        http_status: int | None,
    ) -> None:
        conn = self.connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO budget_events (
                        at_utc, date_utc, month_utc, cycle_id, point_id, product, http_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        format_utc(at_utc),
                        at_utc.strftime("%Y-%m-%d"),
                        at_utc.strftime("%Y-%m"),
                        cycle_id,
                        point_id,
                        product,
                        http_status,
                    ),
                )
        finally:
            conn.close()

    # ---------- Lacunas (gaps) ----------

    def record_gap(
        self, start_utc: datetime, end_utc: datetime, reason: str, detected_at_utc: datetime
    ) -> None:
        conn = self.connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO gaps (start_utc, end_utc, reason, detected_at_utc, status)
                    VALUES (?, ?, ?, ?, 'open')
                    """,
                    (
                        format_utc(start_utc),
                        format_utc(end_utc),
                        reason,
                        format_utc(detected_at_utc),
                    ),
                )
        finally:
            conn.close()

    # ---------- Ciclos e tentativas ----------

    def get_cycle_by_slot(
        self, slot_utc: datetime, origin: str = ORIGIN_PROSPECTIVE_LIVE
    ) -> dict[str, Any] | None:
        conn = self.connect()
        try:
            row = conn.execute(
                """
                SELECT * FROM cycles
                WHERE slot_utc = ? AND origin = ? AND trigger_type = 'scheduled'
                LIMIT 1
                """,
                (format_utc(slot_utc), origin),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_or_create_cycle(
        self,
        slot_utc: datetime,
        started_at_utc: datetime,
        trigger_type: str = "scheduled",
        origin: str = ORIGIN_PROSPECTIVE_LIVE,
        config_version: str = "2026-12-21.1",
    ) -> tuple[dict[str, Any], bool]:
        slot_str = format_utc(slot_utc)
        conn = self.connect()
        try:
            if trigger_type == "scheduled":
                existing = conn.execute(
                    """
                    SELECT * FROM cycles
                    WHERE slot_utc = ? AND origin = ? AND trigger_type = 'scheduled'
                    LIMIT 1
                    """,
                    (slot_str, origin),
                ).fetchone()
                if existing is not None:
                    return dict(existing), False

            cycle_id = f"cyc-{slot_utc.strftime('%Y%m%dT%H%MZ')}-{uuid.uuid4().hex[:8]}"
            with conn:
                conn.execute(
                    """
                    INSERT INTO cycles (
                        id, slot_utc, origin, trigger_type, status, started_at_utc,
                        collector_version, config_version
                    ) VALUES (?, ?, ?, ?, 'running', ?, ?, ?)
                    """,
                    (
                        cycle_id,
                        slot_str,
                        origin,
                        trigger_type,
                        format_utc(started_at_utc),
                        APP_VERSION,
                        config_version,
                    ),
                )
            row = conn.execute("SELECT * FROM cycles WHERE id = ?", (cycle_id,)).fetchone()
            return dict(row), True
        finally:
            conn.close()

    def update_cycle_summary(
        self,
        cycle_id: str,
        status: str,
        finished_at_utc: datetime,
        duration_ms: int,
        http_requests: int,
        succeeded_products: int,
        failed_products: int,
        bytes_raw: int,
        bytes_compressed: int,
        error_summary: str | None = None,
        slot_utc: str | None = None,
        owner_id: str | None = None,
    ) -> None:
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            if owner_id is not None:
                row = conn.execute(
                    "SELECT owner_id FROM scheduler_state WHERE id = 1"
                ).fetchone()
                if row and row["owner_id"] != owner_id:
                    conn.execute("ROLLBACK;")
                    raise LeaseLostError("Trava perdida ao finalizar ciclo.")
            conn.execute(
                """
                UPDATE cycles
                SET status = ?, finished_at_utc = ?, duration_ms = ?,
                    http_requests = http_requests + ?,
                    succeeded_products = ?, failed_products = ?,
                    bytes_raw = bytes_raw + ?, bytes_compressed = bytes_compressed + ?,
                    error_summary = ?
                WHERE id = ?
                """,
                (
                    status,
                    format_utc(finished_at_utc),
                    duration_ms,
                    http_requests,
                    succeeded_products,
                    failed_products,
                    bytes_raw,
                    bytes_compressed,
                    error_summary,
                    cycle_id,
                ),
            )
            conn.execute(
                """
                UPDATE scheduler_state
                SET last_cycle_id = ?,
                    last_slot_utc = COALESCE(?, last_slot_utc),
                    last_run_at_utc = ?
                WHERE id = 1
                """,
                (cycle_id, slot_utc, format_utc(finished_at_utc)),
            )
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def get_accepted_pairs_for_cycle(self, cycle_id: str) -> set[tuple[str, str]]:
        conn = self.connect()
        try:
            rows = conn.execute(
                "SELECT point_id, product FROM snapshots WHERE cycle_id = ?",
                (cycle_id,),
            ).fetchall()
            return {(str(r["point_id"]), str(r["product"])) for r in rows}
        finally:
            conn.close()

    def record_attempt(
        self,
        cycle_id: str,
        point_id: str,
        product: str,
        attempt_number: int,
        started_at_utc: datetime,
        finished_at_utc: datetime,
        http_status: int | None,
        duration_ms: int,
        status: str,
        sanitized_url: str,
        error_type: str | None = None,
        error_message: str | None = None,
        retry_after_seconds: int | None = None,
        next_retry_at_utc: datetime | None = None,
    ) -> int:
        conn = self.connect()
        try:
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO attempts (
                        cycle_id, point_id, product, attempt_number,
                        started_at_utc, finished_at_utc, http_status, duration_ms,
                        status, error_type, error_message, retry_after_seconds,
                        next_retry_at_utc, sanitized_url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cycle_id,
                        point_id,
                        product,
                        attempt_number,
                        format_utc(started_at_utc),
                        format_utc(finished_at_utc),
                        http_status,
                        duration_ms,
                        status,
                        error_type,
                        error_message[:500] if error_message else None,
                        retry_after_seconds,
                        format_utc(next_retry_at_utc) if next_retry_at_utc else None,
                        sanitized_url,
                    ),
                )
                return int(cur.lastrowid)
        finally:
            conn.close()

    # ---------- Persistência transacional por produto ----------

    def save_product_snapshot(
        self,
        cycle_id: str,
        point_id: str,
        product: str,
        attempt_id: int | None,
        raw_body: bytes,
        media_type: str,
        fetched_at_utc: datetime,
        validation: ValidationResult,
        owner_id: str | None = None,
        now_utc: datetime | None = None,
        _fail_before_hours: bool = False,
    ) -> tuple[str, str, int, int]:
        """Grava payload deduplicado, snapshot e forecast_hours em uma única transação.

        Em falha, realiza rollback completo sem deixar snapshot ou payload órfão.
        Retorna: (snapshot_id, payload_sha256, raw_bytes, compressed_bytes_added).
        """
        digest = sha256_bytes(raw_body)
        compressed = gzip.compress(raw_body, mtime=0)
        raw_len = len(raw_body)
        comp_len = len(compressed)
        snapshot_id = f"snp-{uuid.uuid4().hex[:16]}"
        pt = POINTS[point_id]
        fetched_str = format_utc(fetched_at_utc)

        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            if owner_id is not None:
                row = conn.execute(
                    "SELECT owner_id, lease_expires_at_utc FROM scheduler_state WHERE id = 1"
                ).fetchone()
                if row is None or row["owner_id"] != owner_id:
                    conn.execute("ROLLBACK;")
                    raise LeaseLostError("Trava perdida antes de salvar snapshot.")
                if row["lease_expires_at_utc"] and parse_utc(row["lease_expires_at_utc"]) <= (
                    now_utc or fetched_at_utc
                ):
                    conn.execute("ROLLBACK;")
                    raise LeaseLostError("Trava expirada antes de salvar snapshot.")

            existing_payload = conn.execute(
                "SELECT sha256 FROM payloads WHERE sha256 = ?", (digest,)
            ).fetchone()
            compressed_added = 0
            if existing_payload is None:
                conn.execute(
                    """
                    INSERT INTO payloads (
                        sha256, content_gzip, raw_bytes, compressed_bytes,
                        media_type, inserted_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (digest, compressed, raw_len, comp_len, media_type, fetched_str),
                )
                compressed_added = comp_len

            conn.execute(
                """
                INSERT INTO snapshots (
                    id, cycle_id, point_id, product, attempt_id, payload_sha256,
                    requested_lat, requested_lon, returned_lat, returned_lon,
                    elevation_m, units_json, fetched_at_utc, issued_at_utc,
                    adapter_version, status, issues_json, hours_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    cycle_id,
                    point_id,
                    product,
                    attempt_id,
                    digest,
                    pt.latitude,
                    pt.longitude,
                    validation.returned_lat,
                    validation.returned_lon,
                    validation.elevation_m,
                    json.dumps(validation.units, ensure_ascii=False),
                    fetched_str,
                    validation.issued_at_utc,  # Sempre None sem comprovação
                    ADAPTER_VERSION,
                    validation.status,
                    json.dumps(validation.issues, ensure_ascii=False),
                    len(validation.hours),
                ),
            )

            if _fail_before_hours:
                raise StorageError("Falha simulada entre gravação do payload/snapshot e horários.")

            hour_rows = []
            for h in validation.hours:
                vals = [h.values.get(v) for v in ALL_VARIABLES]
                hour_rows.append(
                    (
                        snapshot_id,
                        h.valid_at_utc,
                        h.temporal_relation,
                        *vals,
                        json.dumps(h.field_quality, ensure_ascii=False),
                    )
                )
            # Colunas derivadas da mesma lista que ordena os valores: nunca escrever a ordem à mão.
            columns = (
                "snapshot_id", "valid_at_utc", "temporal_relation", *ALL_VARIABLES, "field_quality_json",
            )
            conn.executemany(
                f"INSERT INTO forecast_hours ({', '.join(columns)}) "
                f"VALUES ({', '.join('?' for _ in columns)})",
                hour_rows,
            )
            conn.execute("COMMIT;")
            return snapshot_id, digest, raw_len, compressed_added
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    # ---------- Publicação imutável por ponto ----------

    def create_publication(
        self,
        cycle_id: str,
        point_id: str,
        available_at_utc: datetime,
        origin: str = ORIGIN_PROSPECTIVE_LIVE,
        supersedes_publication_id: str | None = None,
        owner_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Publica snapshots do MESMO ciclo para um ponto.

        - Nunca mistura snapshots de ciclos diferentes.
        - Nunca cria publicação se não houver nenhum snapshot aceito.
        - `available_at_utc` é sempre o instante efetivo após persistência.
        """
        conn = self.connect()
        try:
            snap_rows = conn.execute(
                "SELECT * FROM snapshots WHERE cycle_id = ? AND point_id = ? ORDER BY product",
                (cycle_id, point_id),
            ).fetchall()
            if not snap_rows:
                return None

            snapshot_ids = [str(r["id"]) for r in snap_rows]
            snap_by_product = {str(r["product"]): dict(r) for r in snap_rows}
            models_received = sum(1 for p in MODEL_PRODUCTS if p in snap_by_product)
            auto_received = 1 if "auto" in snap_by_product else 0

            if models_received == 0 and auto_received == 0:
                return None

            if models_received == 4 and auto_received == 1:
                pub_status = "complete"
            elif models_received == 0 and auto_received == 1:
                pub_status = "auto_only"
            else:
                pub_status = "partial"

            # Carrega horários dos snapshots DESTE ciclo
            placeholders = ",".join("?" for _ in snapshot_ids)
            hour_rows = conn.execute(
                f"SELECT * FROM forecast_hours WHERE snapshot_id IN ({placeholders}) ORDER BY valid_at_utc",
                snapshot_ids,
            ).fetchall()

            snap_id_to_product = {str(r["id"]): str(r["product"]) for r in snap_rows}
            by_valid: dict[str, dict[str, dict[str, float | None]]] = {}
            for hr in hour_rows:
                valid = str(hr["valid_at_utc"])
                prod = snap_id_to_product[str(hr["snapshot_id"])]
                by_valid.setdefault(valid, {})[prod] = {
                    v: hr[v] for v in ALL_VARIABLES
                }

            window_dt = compute_operational_window(available_at_utc)
            window_strs = [format_utc(dt) for dt in window_dt]
            selected_hours = [w for w in window_strs if w in by_valid]
            if not selected_hours:
                # Nenhum horizonte futuro utilizável: não cria publicação vazia
                return None

            consensus_hours = []
            for idx, valid_str in enumerate(selected_hours):
                prod_map = by_valid[valid_str]
                model_rows = {p: prod_map[p] for p in MODEL_PRODUCTS if p in prod_map}
                auto_row = prod_map.get("auto")
                consensus_hours.append(
                    compute_hourly_consensus(
                        valid_str,
                        model_rows,
                        auto_row,
                        reference_utc=available_at_utc,
                        is_first_ongoing_window=(idx == 0),
                    )
                )

            summary = compute_publication_summary(consensus_hours)
            window_start = selected_hours[0]
            window_end = selected_hours[-1]
            has_partial_warning = 1 if (pub_status != "complete" or summary.get("hasPartialWindow")) else 0
            pub_id = f"pub-{point_id}-{available_at_utc.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
            avail_str = format_utc(available_at_utc)

            conn.execute("BEGIN IMMEDIATE;")
            if owner_id is not None:
                row = conn.execute(
                    "SELECT owner_id FROM scheduler_state WHERE id = 1"
                ).fetchone()
                if row is None or row["owner_id"] != owner_id:
                    conn.execute("ROLLBACK;")
                    raise LeaseLostError("Trava perdida antes de publicar.")
            conn.execute(
                """
                INSERT INTO publications (
                    id, cycle_id, point_id, origin, available_at_utc, status,
                    supersedes_publication_id, snapshot_ids_json, algorithm_version,
                    window_start_utc, window_end_utc, models_received, models_expected,
                    auto_received, has_partial_warning, summary_json, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 4, ?, ?, ?, ?)
                """,
                (
                    pub_id,
                    cycle_id,
                    point_id,
                    origin,
                    avail_str,
                    pub_status,
                    supersedes_publication_id,
                    json.dumps(snapshot_ids, ensure_ascii=False),
                    ALGORITHM_VERSION,
                    window_start,
                    window_end,
                    models_received,
                    auto_received,
                    has_partial_warning,
                    json.dumps(summary, ensure_ascii=False),
                    json.dumps(
                        {
                            "schemaVersion": SCHEMA_VERSION,
                            "appVersion": APP_VERSION,
                            "windowHoursCount": len(selected_hours),
                        },
                        ensure_ascii=False,
                    ),
                ),
            )
            conn.execute("COMMIT;")
            return {
                "id": pub_id,
                "cycleId": cycle_id,
                "pointId": point_id,
                "origin": origin,
                "availableAtUtc": avail_str,
                "status": pub_status,
                "modelsReceived": models_received,
                "autoReceived": bool(auto_received),
                "windowStartUtc": window_start,
                "windowEndUtc": window_end,
            }
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    # ---------- Consultas da API (100% somente leitura) ----------

    def _hydrate_publication(
        self, conn: sqlite3.Connection, pub_row: sqlite3.Row, include_raw: bool = False
    ) -> dict[str, Any]:
        snapshot_ids: list[str] = json.loads(pub_row["snapshot_ids_json"])
        placeholders = ",".join("?" for _ in snapshot_ids)
        snap_rows = conn.execute(
            f"SELECT * FROM snapshots WHERE id IN ({placeholders}) ORDER BY product",
            snapshot_ids,
        ).fetchall()

        snap_id_to_product = {str(r["id"]): str(r["product"]) for r in snap_rows}
        hour_rows = conn.execute(
            f"SELECT * FROM forecast_hours WHERE snapshot_id IN ({placeholders}) ORDER BY valid_at_utc",
            snapshot_ids,
        ).fetchall()

        by_valid: dict[str, dict[str, dict[str, float | None]]] = {}
        hours_by_product: dict[str, list[dict[str, Any]]] = {
            str(r["product"]): [] for r in snap_rows
        }
        for hr in hour_rows:
            valid = str(hr["valid_at_utc"])
            prod = snap_id_to_product[str(hr["snapshot_id"])]
            vals = {v: hr[v] for v in PRODUCTS[prod].variables}
            by_valid.setdefault(valid, {})[prod] = {v: hr[v] for v in ALL_VARIABLES}
            hours_by_product[prod].append(
                {
                    "validAtUtc": valid,
                    "temporalRelation": str(hr["temporal_relation"]),
                    "values": vals,
                    "fieldQuality": json.loads(hr["field_quality_json"]),
                }
            )

        avail_dt = parse_utc(pub_row["available_at_utc"])
        w_start = pub_row["window_start_utc"]
        w_end = pub_row["window_end_utc"]
        valid_keys = sorted(
            k for k in by_valid if (not w_start or k >= w_start) and (not w_end or k <= w_end)
        )
        consensus_hours = []
        for idx, valid_str in enumerate(valid_keys):
            prod_map = by_valid[valid_str]
            model_rows = {p: prod_map[p] for p in MODEL_PRODUCTS if p in prod_map}
            auto_row = prod_map.get("auto")
            consensus_hours.append(
                compute_hourly_consensus(
                    valid_str,
                    model_rows,
                    auto_row,
                    reference_utc=avail_dt,
                    is_first_ongoing_window=(idx == 0),
                )
            )

        snapshots_out = []
        raw_by_product: dict[str, Any] = {}
        for r in snap_rows:
            prod = str(r["product"])
            snap_info: dict[str, Any] = {
                "id": str(r["id"]),
                "product": prod,
                "role": PRODUCTS[prod].role,
                "status": str(r["status"]),
                "requested": {"lat": r["requested_lat"], "lon": r["requested_lon"]},
                "returned": (
                    {
                        "lat": r["returned_lat"],
                        "lon": r["returned_lon"],
                        "elevationM": r["elevation_m"],
                    }
                    if r["returned_lat"] is not None and r["returned_lon"] is not None
                    else None
                ),
                "units": json.loads(r["units_json"]),
                "fetchedAtUtc": str(r["fetched_at_utc"]),
                "issuedAtUtc": r["issued_at_utc"],
                "payloadSha256": str(r["payload_sha256"]),
                "adapterVersion": str(r["adapter_version"]),
                "hoursCount": int(r["hours_count"]),
                "issues": json.loads(r["issues_json"]),
            }
            if include_raw:
                p_row = conn.execute(
                    "SELECT content_gzip, raw_bytes, compressed_bytes FROM payloads WHERE sha256 = ?",
                    (str(r["payload_sha256"]),),
                ).fetchone()
                raw_obj = None
                if p_row is not None:
                    raw_bytes = gzip.decompress(p_row["content_gzip"])
                    try:
                        raw_obj = json.loads(raw_bytes.decode("utf-8"))
                    except json.JSONDecodeError:
                        raw_obj = None
                    snap_info["rawBytes"] = int(p_row["raw_bytes"])
                    snap_info["compressedBytes"] = int(p_row["compressed_bytes"])
                snap_info["normalizedHours"] = hours_by_product.get(prod, [])
                snap_info["rawResponse"] = raw_obj
                raw_by_product[prod] = snap_info
            snapshots_out.append(snap_info)

        cycle_row = conn.execute(
            "SELECT slot_utc FROM cycles WHERE id = ?", (str(pub_row["cycle_id"]),)
        ).fetchone()
        slot_utc = str(cycle_row["slot_utc"]) if cycle_row else None

        result: dict[str, Any] = {
            "id": str(pub_row["id"]),
            "cycleId": str(pub_row["cycle_id"]),
            "slotUtc": slot_utc,
            "pointId": str(pub_row["point_id"]),
            "origin": str(pub_row["origin"]),
            "status": str(pub_row["status"]),
            "availableAtUtc": str(pub_row["available_at_utc"]),
            "supersedesPublicationId": pub_row["supersedes_publication_id"],
            "windowStartUtc": w_start,
            "windowEndUtc": w_end,
            "algorithmVersion": str(pub_row["algorithm_version"]),
            "modelsReceived": int(pub_row["models_received"]),
            "modelsExpected": int(pub_row["models_expected"]),
            "autoReceived": bool(pub_row["auto_received"]),
            "hasPartialWarning": bool(pub_row["has_partial_warning"]),
            "snapshotIds": snapshot_ids,
            "summary": json.loads(pub_row["summary_json"]),
            "metadata": json.loads(pub_row["metadata_json"]),
            "snapshots": snapshots_out,
            "hours": consensus_hours,
            "attributions": ATTRIBUTIONS,
        }
        if include_raw:
            result["products"] = raw_by_product
        return result

    def get_publication(self, pub_id: str, include_raw: bool = False) -> dict[str, Any] | None:
        conn = self.connect()
        try:
            row = conn.execute("SELECT * FROM publications WHERE id = ?", (pub_id,)).fetchone()
            if row is None:
                return None
            return self._hydrate_publication(conn, row, include_raw=include_raw)
        finally:
            conn.close()

    def get_latest_publication(self, point_id: str) -> dict[str, Any] | None:
        conn = self.connect()
        try:
            row = conn.execute(
                """
                SELECT * FROM publications
                WHERE point_id = ?
                ORDER BY available_at_utc DESC, rowid DESC
                LIMIT 1
                """,
                (point_id,),
            ).fetchone()
            if row is None:
                return None
            return self._hydrate_publication(conn, row, include_raw=False)
        finally:
            conn.close()

    def get_publication_as_of(self, point_id: str, at_utc: datetime) -> dict[str, Any] | None:
        """Retorna última publicação finalizada disponível ATÉ o corte informado."""
        at_str = format_utc(at_utc)
        conn = self.connect()
        try:
            row = conn.execute(
                """
                SELECT * FROM publications
                WHERE point_id = ? AND available_at_utc <= ?
                ORDER BY available_at_utc DESC, rowid DESC
                LIMIT 1
                """,
                (point_id, at_str),
            ).fetchone()
            if row is None:
                return None
            return self._hydrate_publication(conn, row, include_raw=False)
        finally:
            conn.close()

    def get_latest_cycle_brief(self) -> dict[str, Any] | None:
        conn = self.connect()
        try:
            row = conn.execute(
                "SELECT * FROM cycles ORDER BY started_at_utc DESC, rowid DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            return {
                "cycleId": str(row["id"]),
                "slotUtc": str(row["slot_utc"]),
                "status": str(row["status"]),
                "startedAtUtc": str(row["started_at_utc"]),
                "finishedAtUtc": row["finished_at_utc"],
                "errorSummary": row["error_summary"],
            }
        finally:
            conn.close()

    def list_history(
        self, point_id: str, limit: int = 24, cursor: str | None = None
    ) -> dict[str, Any]:
        safe_limit = max(1, min(100, int(limit)))
        cursor_avail: str | None = None
        cursor_id: str | None = None
        if cursor:
            try:
                decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
                payload = json.loads(decoded)
                cursor_avail = str(payload["a"])
                cursor_id = str(payload["i"])
            except Exception as exc:
                raise ValueError("Cursor de paginação inválido.") from exc

        conn = self.connect()
        try:
            total = conn.execute(
                "SELECT COUNT(*) FROM publications WHERE point_id = ?", (point_id,)
            ).fetchone()[0]
            if cursor_avail and cursor_id:
                rows = conn.execute(
                    """
                    SELECT p.*, c.slot_utc
                    FROM publications p
                    JOIN cycles c ON c.id = p.cycle_id
                    WHERE p.point_id = ?
                      AND (p.available_at_utc < ? OR (p.available_at_utc = ? AND p.id < ?))
                    ORDER BY p.available_at_utc DESC, p.id DESC
                    LIMIT ?
                    """,
                    (point_id, cursor_avail, cursor_avail, cursor_id, safe_limit + 1),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT p.*, c.slot_utc
                    FROM publications p
                    JOIN cycles c ON c.id = p.cycle_id
                    WHERE p.point_id = ?
                    ORDER BY p.available_at_utc DESC, p.id DESC
                    LIMIT ?
                    """,
                    (point_id, safe_limit + 1),
                ).fetchall()

            has_more = len(rows) > safe_limit
            page_rows = rows[:safe_limit]
            items = [
                {
                    "id": str(r["id"]),
                    "cycleId": str(r["cycle_id"]),
                    "slotUtc": str(r["slot_utc"]),
                    "origin": str(r["origin"]),
                    "status": str(r["status"]),
                    "availableAtUtc": str(r["available_at_utc"]),
                    "windowStartUtc": r["window_start_utc"],
                    "windowEndUtc": r["window_end_utc"],
                    "modelsReceived": int(r["models_received"]),
                    "modelsExpected": int(r["models_expected"]),
                    "autoReceived": bool(r["auto_received"]),
                    "algorithmVersion": str(r["algorithm_version"]),
                    "hasPartialWarning": bool(r["has_partial_warning"]),
                    "summary": json.loads(r["summary_json"]),
                }
                for r in page_rows
            ]
            next_cursor = None
            if has_more and page_rows:
                last = page_rows[-1]
                raw_cur = json.dumps({"a": last["available_at_utc"], "i": last["id"]}).encode("utf-8")
                next_cursor = base64.urlsafe_b64encode(raw_cur).decode("ascii")

            return {
                "pointId": point_id,
                "items": items,
                "nextCursor": next_cursor,
                "totalCount": int(total),
            }
        finally:
            conn.close()

    def get_revisions(
        self, point_id: str, product: str, valid_at_utc: datetime
    ) -> dict[str, Any]:
        valid_str = format_utc(valid_at_utc)
        vars_for_prod = PRODUCTS[product].variables
        conn = self.connect()
        try:
            rows = conn.execute(
                """
                SELECT
                    p.id AS publication_id,
                    p.cycle_id,
                    c.slot_utc,
                    p.available_at_utc,
                    s.id AS snapshot_id,
                    s.fetched_at_utc,
                    s.issued_at_utc,
                    s.payload_sha256,
                    fh.*
                FROM forecast_hours fh
                JOIN snapshots s ON s.id = fh.snapshot_id
                JOIN publications p ON p.cycle_id = s.cycle_id AND p.point_id = s.point_id
                JOIN cycles c ON c.id = p.cycle_id
                WHERE s.point_id = ?
                  AND s.product = ?
                  AND fh.valid_at_utc = ?
                ORDER BY p.available_at_utc ASC, s.fetched_at_utc ASC
                """,
                (point_id, product, valid_str),
            ).fetchall()

            items = []
            for r in rows:
                avail_dt = parse_utc(r["available_at_utc"])
                items.append(
                    {
                        "publicationId": str(r["publication_id"]),
                        "cycleId": str(r["cycle_id"]),
                        "slotUtc": str(r["slot_utc"]),
                        "snapshotId": str(r["snapshot_id"]),
                        "availableAtUtc": str(r["available_at_utc"]),
                        "fetchedAtUtc": str(r["fetched_at_utc"]),
                        "issuedAtUtc": r["issued_at_utc"],
                        "temporalRelation": str(r["temporal_relation"]),
                        "isLeadAhead": is_lead_ahead_for_precipitation(valid_at_utc, avail_dt),
                        "payloadSha256": str(r["payload_sha256"]),
                        "values": {v: r[v] for v in vars_for_prod},
                        "fieldQuality": json.loads(r["field_quality_json"]),
                    }
                )
            return {
                "pointId": point_id,
                "product": product,
                "validAtUtc": valid_str,
                "items": items,
            }
        finally:
            conn.close()

    def get_collector_status(
        self,
        now_utc: datetime,
        schedule_minute_utc: int = 10,
        daily_limit: int = 360,
        monthly_limit: int = 10000,
    ) -> dict[str, Any]:
        conn = self.connect()
        try:
            state_row = conn.execute("SELECT * FROM scheduler_state WHERE id = 1").fetchone()
            last_cycle = conn.execute(
                "SELECT * FROM cycles ORDER BY started_at_utc DESC, rowid DESC LIMIT 1"
            ).fetchone()
            gaps_rows = conn.execute(
                "SELECT * FROM gaps ORDER BY start_utc DESC LIMIT 50"
            ).fetchall()
            err_rows = conn.execute(
                """
                SELECT * FROM attempts
                WHERE status != 'ok'
                ORDER BY finished_at_utc DESC, id DESC
                LIMIT 20
                """
            ).fetchall()

            by_point: dict[str, Any] = {}
            for pid in POINTS:
                pub = conn.execute(
                    """
                    SELECT * FROM publications
                    WHERE point_id = ?
                    ORDER BY available_at_utc DESC, rowid DESC
                    LIMIT 1
                    """,
                    (pid,),
                ).fetchone()
                if pub is None:
                    by_point[pid] = {
                        "lastSuccessAtUtc": None,
                        "lastPublicationId": None,
                        "modelsReceived": 0,
                        "autoReceived": False,
                        "ageSeconds": None,
                    }
                else:
                    avail = parse_utc(pub["available_at_utc"])
                    age = max(0, int((now_utc - avail).total_seconds()))
                    by_point[pid] = {
                        "lastSuccessAtUtc": str(pub["available_at_utc"]),
                        "lastPublicationId": str(pub["id"]),
                        "modelsReceived": int(pub["models_received"]),
                        "autoReceived": bool(pub["auto_received"]),
                        "ageSeconds": age,
                    }
        finally:
            conn.close()

        budget = self.get_budget_usage(now_utc)
        paused_until = (
            str(state_row["quota_paused_until_utc"])
            if state_row and state_row["quota_paused_until_utc"]
            else None
        )
        pause_reason = (
            str(state_row["quota_pause_reason"])
            if state_row and state_row["quota_pause_reason"]
            else None
        )
        is_paused = paused_until is not None and parse_utc(paused_until) > now_utc

        if is_paused:
            overall_state = "paused_quota"
        elif last_cycle is None:
            overall_state = "empty"
        elif last_cycle["status"] == "failed":
            overall_state = "failing"
        else:
            last_slot_dt = parse_utc(last_cycle["slot_utc"])
            due_dt = compute_due_slot_utc(now_utc, schedule_minute_utc)
            if due_dt > last_slot_dt + timedelta(hours=1):
                overall_state = "delayed"
            elif last_cycle["status"] == "partial":
                overall_state = "delayed"
            else:
                overall_state = "healthy"

        last_cycle_out = None
        if last_cycle is not None:
            last_cycle_out = {
                "id": str(last_cycle["id"]),
                "slotUtc": str(last_cycle["slot_utc"]),
                "origin": str(last_cycle["origin"]),
                "status": str(last_cycle["status"]),
                "startedAtUtc": str(last_cycle["started_at_utc"]),
                "finishedAtUtc": last_cycle["finished_at_utc"],
                "durationMs": last_cycle["duration_ms"],
                "httpRequests": int(last_cycle["http_requests"]),
                "succeededProducts": int(last_cycle["succeeded_products"]),
                "failedProducts": int(last_cycle["failed_products"]),
                "bytesRaw": int(last_cycle["bytes_raw"]),
                "bytesCompressed": int(last_cycle["bytes_compressed"]),
                "errorSummary": last_cycle["error_summary"],
            }

        return {
            "state": overall_state,
            "lastCycle": last_cycle_out,
            "nextDueSlotUtc": format_utc(
                compute_next_due_slot_utc(now_utc, schedule_minute_utc)
            ),
            "quotaPausedUntilUtc": paused_until if is_paused else None,
            "quotaPauseReason": pause_reason if is_paused else None,
            "budget": {
                "dailyUsed": budget["dailyUsed"],
                "dailyLimit": daily_limit,
                "monthlyUsed": budget["monthlyUsed"],
                "monthlyLimit": monthly_limit,
            },
            "byPoint": by_point,
            "gaps": [
                {
                    "id": int(g["id"]),
                    "startUtc": str(g["start_utc"]),
                    "endUtc": str(g["end_utc"]),
                    "reason": str(g["reason"]),
                    "status": str(g["status"]),
                    "detectedAtUtc": str(g["detected_at_utc"]),
                }
                for g in gaps_rows
            ],
            "recentErrors": [
                {
                    "atUtc": str(e["finished_at_utc"]),
                    "cycleId": str(e["cycle_id"]),
                    "pointId": str(e["point_id"]),
                    "product": str(e["product"]),
                    "httpStatus": e["http_status"],
                    "errorType": e["error_type"],
                    "message": e["error_message"],
                }
                for e in err_rows
            ],
        }

    def get_slots_report(self, now_utc: datetime, hours: int = 24) -> dict[str, Any]:
        """Relatório de slots devidos vs coletados para acompanhamento operacional."""
        due_end = compute_due_slot_utc(now_utc)
        slots = [due_end - timedelta(hours=h) for h in range(hours - 1, -1, -1)]
        slot_strs = [format_utc(s) for s in slots]
        conn = self.connect()
        try:
            rows = conn.execute(
                """
                SELECT slot_utc, status, succeeded_products, failed_products, http_requests
                FROM cycles
                WHERE slot_utc >= ? AND origin = ?
                """,
                (slot_strs[0], ORIGIN_PROSPECTIVE_LIVE),
            ).fetchall()
            by_slot = {str(r["slot_utc"]): dict(r) for r in rows}
        finally:
            conn.close()

        items = []
        counts = {"complete": 0, "partial": 0, "failed": 0, "running": 0, "missing": 0}
        for s_str in slot_strs:
            rec = by_slot.get(s_str)
            if rec is None:
                counts["missing"] += 1
                items.append({"slotUtc": s_str, "status": "missing", "succeededProducts": 0, "failedProducts": 0})
            else:
                st = str(rec["status"])
                counts[st] = counts.get(st, 0) + 1
                items.append(
                    {
                        "slotUtc": s_str,
                        "status": st,
                        "succeededProducts": int(rec["succeeded_products"]),
                        "failedProducts": int(rec["failed_products"]),
                        "httpRequests": int(rec["http_requests"]),
                    }
                )
        return {"windowHours": hours, "counts": counts, "slots": items}

    # ---------- Backup consistente, verificação e restauração ----------

    def backup(self, dest_dir: Path, daily_dedup: bool = False) -> dict[str, Any]:
        """Cria backup consistente via `sqlite3.Connection.backup` + manifesto JSON."""
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        now = utc_now()
        day_tag = now.strftime("%Y%m%d")
        if daily_dedup:
            existing = sorted(dest_dir.glob(f"buri_tempo_backup_{day_tag}_*.manifest.json"))
            if existing:
                return json.loads(existing[-1].read_text(encoding="utf-8"))

        stamp = now.strftime("%Y%m%dT%H%M%SZ")
        backup_db = dest_dir / f"buri_tempo_backup_{stamp}.db"
        manifest_path = dest_dir / f"buri_tempo_backup_{stamp}.manifest.json"

        src_conn = self.connect()
        try:
            dst_conn = sqlite3.connect(str(backup_db))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        finally:
            src_conn.close()

        # Coleta hash e contagens do backup
        raw_bytes = backup_db.read_bytes()
        digest = sha256_bytes(raw_bytes)
        counts = _table_counts(backup_db)
        mig_ver = _get_db_migration(backup_db)
        manifest = {
            "appVersion": APP_VERSION,
            "schemaVersion": SCHEMA_VERSION,
            "migrationVersion": mig_ver,
            "createdAtUtc": format_utc(now),
            "backupFile": backup_db.name,
            "manifestFile": manifest_path.name,
            "sizeBytes": len(raw_bytes),
            "sha256": digest,
            "counts": counts,
        }
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        return manifest

    @staticmethod
    def verify_backup(manifest_or_dir: Path) -> dict[str, Any]:
        manifest_path = _resolve_manifest_path(Path(manifest_or_dir))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        backup_db = manifest_path.parent / manifest["backupFile"]
        if not backup_db.exists():
            raise StorageError(f"Arquivo de backup ausente: {backup_db}")

        raw_bytes = backup_db.read_bytes()
        actual_sha = sha256_bytes(raw_bytes)
        if actual_sha != manifest["sha256"]:
            raise StorageError("Hash SHA-256 do backup não confere com o manifesto.")

        conn = sqlite3.connect(str(backup_db))
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
            fk_issues = conn.execute("PRAGMA foreign_key_check;").fetchall()
            counts = _table_counts_conn(conn)
        finally:
            conn.close()

        ok = str(integrity).lower() == "ok" and len(fk_issues) == 0 and counts == manifest["counts"]
        return {
            "ok": ok,
            "manifestPath": str(manifest_path),
            "backupFile": str(backup_db),
            "integrityCheck": str(integrity),
            "foreignKeyIssues": len(fk_issues),
            "sha256Match": True,
            "counts": counts,
        }

    @staticmethod
    def restore(manifest_or_dir: Path, dest_db_path: Path) -> dict[str, Any]:
        """Restaura backup verificado para um NOVO destino (nunca sobrescreve banco ativo)."""
        dest_db_path = Path(dest_db_path)
        if dest_db_path.exists():
            raise StorageError(
                f"Destino já existe ({dest_db_path}). Escolha um novo caminho para restauração segura."
            )
        verification = Repository.verify_backup(manifest_or_dir)
        if not verification["ok"]:
            raise StorageError("Backup falhou na verificação de integridade.")

        backup_db = Path(verification["backupFile"])
        dest_db_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup_db, dest_db_path)

        # Confere leitura de integridade e publicação restaurada
        restored_repo = Repository(dest_db_path)
        info = restored_repo.db_info()
        return {
            "ok": True,
            "restoredPath": str(dest_db_path),
            "dbInfo": info,
            "counts": verification["counts"],
        }


def _resolve_manifest_path(path: Path) -> Path:
    if path.is_file():
        return path
    if path.is_dir():
        manifests = sorted(path.glob("*.manifest.json"))
        if not manifests:
            raise StorageError(f"Nenhum manifesto encontrado em {path}")
        return manifests[-1]
    raise StorageError(f"Caminho de backup inexistente: {path}")


def _table_counts_conn(conn: sqlite3.Connection) -> dict[str, int]:
    tables = ("points", "cycles", "attempts", "payloads", "snapshots", "forecast_hours", "publications", "gaps")
    counts: dict[str, int] = {}
    for t in tables:
        counts[t] = int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    return counts


def _table_counts(db_path: Path) -> dict[str, int]:
    conn = sqlite3.connect(str(db_path))
    try:
        return _table_counts_conn(conn)
    finally:
        conn.close()


def _get_db_migration(db_path: Path) -> int:
    conn = sqlite3.connect(str(db_path))
    try:
        return get_migration_version(conn)
    finally:
        conn.close()
