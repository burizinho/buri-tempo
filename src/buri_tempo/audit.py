"""Auditoria final somente leitura e verificação de restauração isolada (Etapa 10).

Nunca modifica o banco ativo durante `doctor`, `inventory` ou `restore-check`.
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

from buri_tempo import APP_VERSION, SCHEMA_VERSION
from buri_tempo.migrations import LATEST_MIGRATION_VERSION, get_migration_version
from buri_tempo.storage import Repository
from buri_tempo.time_utils import format_utc, utc_now

EXPECTED_TABLES: tuple[str, ...] = (
    # Etapa 02
    "points",
    "cycles",
    "attempts",
    "payloads",
    "snapshots",
    "forecast_hours",
    "publications",
    "scheduler_state",
    "gaps",
    "budget_events",
    # Etapa 03
    "archive_capabilities",
    "import_jobs",
    "import_chunks",
    "archive_series",
    "archive_values",
    "archive_coverage",
    # Etapa 04
    "station_sources",
    "stations",
    "station_versions",
    "station_sensors",
    "station_links",
    "point_station_links",
    "station_imports",
    "observations",
    "observation_revisions",
    "observation_flags",
    "observation_coverage",
    # Etapa 05
    "verification_runs",
    "verification_pairs",
    "verification_metrics",
    # Etapa 06
    "ml_experiments",
    "ml_models",
    "ml_evaluations",
    "ml_deployments",
    "ml_predictions",
    "ml_monitoring_events",
    # Etapa 07
    "remote_sources",
    "remote_frames",
    "remote_grids",
    "remote_samples",
    "motion_runs",
    "nowcast_outputs",
    "nowcast_scores",
    # Etapa 08
    "alert_rules",
    "alert_events",
    "alert_deliveries",
    "alert_preferences",
    "push_subscriptions",
    # Etapa 09
    "climate_sources",
    "climate_runs",
    "climate_outlooks",
    "climate_bulletins",
)


def _existing_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {str(r[0]) for r in rows}


def run_doctor(repo: Repository) -> dict[str, Any]:
    """Diagnóstico somente leitura de Python, SQLite WAL, FK, migrações, disco e flags de segurança."""
    exists = repo.db_path.exists()
    db_info: dict[str, Any] = {"ok": False, "exists": exists}
    missing_tables: list[str] = list(EXPECTED_TABLES)
    if exists:
        db_info = repo.db_info()
        db_info["exists"] = True
        conn = repo.connect()
        try:
            present = _existing_tables(conn)
            missing_tables = [t for t in EXPECTED_TABLES if t not in present]
        finally:
            conn.close()
    disk = repo.check_disk_space() if repo.db_path.parent.exists() else {"ok": False, "freeBytes": 0}
    safety_flags = {
        "pushEnabled": False,
        "alertTransport": "dry_run",
        "autoMlPromotion": False,
        "getEndpointsReadOnly": True,
    }
    ok = (
        bool(db_info.get("ok"))
        and bool(db_info.get("walMode"))
        and bool(db_info.get("foreignKeys"))
        and db_info.get("migrationVersion") == LATEST_MIGRATION_VERSION
        and len(missing_tables) == 0
        and bool(disk.get("ok"))
    )
    return {
        "ok": ok,
        "appVersion": APP_VERSION,
        "schemaVersion": SCHEMA_VERSION,
        "python": sys.version.split()[0],
        "checkedAtUtc": format_utc(utc_now()),
        "db": db_info,
        "disk": disk,
        "missingTables": missing_tables,
        "safetyFlags": safety_flags,
    }


def run_inventory(repo: Repository) -> dict[str, Any]:
    """Inventário somente leitura de contagens por tabela das Etapas 02–09."""
    counts: dict[str, int] = {}
    missing: list[str] = []
    if not repo.db_path.exists():
        return {"ok": False, "error": "Banco não encontrado.", "counts": {}, "missingTables": list(EXPECTED_TABLES)}
    conn = repo.connect()
    try:
        present = _existing_tables(conn)
        mig_ver = get_migration_version(conn)
        for tbl in EXPECTED_TABLES:
            if tbl in present:
                counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
            else:
                missing.append(tbl)
    finally:
        conn.close()
    return {
        "ok": len(missing) == 0,
        "migrationVersion": mig_ver,
        "tablesChecked": len(EXPECTED_TABLES),
        "missingTables": missing,
        "counts": counts,
        "checkedAtUtc": format_utc(utc_now()),
    }


def run_restore_check(repo: Repository) -> dict[str, Any]:
    """Cria backup temporário via `sqlite3.Connection.backup`, valida SHA-256 + integridade e restaura isoladamente."""
    if not repo.db_path.exists():
        return {"ok": False, "error": "Banco não encontrado para restore-check."}
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_root = Path(tmpdir)
        bkp_dir = tmp_root / "backup"
        restored_db = tmp_root / "restored" / "buri_tempo.db"
        manifest = repo.backup(dest_dir=bkp_dir, daily_dedup=False)
        verification = Repository.verify_backup(bkp_dir / manifest["manifestFile"])
        restored = Repository.restore(bkp_dir, dest_db_path=restored_db)
        counts_match = verification["counts"] == restored["counts"] == manifest["counts"]
        return {
            "ok": bool(verification["ok"] and restored["ok"] and counts_match),
            "sha256": manifest["sha256"],
            "integrityCheck": verification["integrityCheck"],
            "foreignKeyIssues": verification["foreignKeyIssues"],
            "countsMatch": counts_match,
            "counts": manifest["counts"],
            "tempCleaned": True,
            "checkedAtUtc": format_utc(utc_now()),
        }
