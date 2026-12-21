"""Migrações versionadas e idempotentes para SQLite em modo WAL (compatível com Postgres)."""

from __future__ import annotations

import sqlite3
from typing import Callable

from buri_tempo.config import CONFIG_VERSION, POINTS, TIMEZONE_LOCAL
from buri_tempo.time_utils import format_utc, utc_now

LATEST_MIGRATION_VERSION = 8


def configure_connection(conn: sqlite3.Connection) -> None:
    """Aplica pragmas obrigatórios em cada conexão SQLite."""
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")


def _migration_001_initial(conn: sqlite3.Connection) -> None:
    """Esquema inicial completo da Etapa 02."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS points (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            short_name TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            timezone TEXT NOT NULL,
            cadastral_ref TEXT NOT NULL,
            alt_cadastral_refs_json TEXT NOT NULL,
            config_version TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS cycles (
            id TEXT PRIMARY KEY,
            slot_utc TEXT NOT NULL,
            origin TEXT NOT NULL,
            trigger_type TEXT NOT NULL,
            status TEXT NOT NULL,
            started_at_utc TEXT NOT NULL,
            finished_at_utc TEXT,
            duration_ms INTEGER,
            http_requests INTEGER NOT NULL DEFAULT 0,
            succeeded_products INTEGER NOT NULL DEFAULT 0,
            failed_products INTEGER NOT NULL DEFAULT 0,
            bytes_raw INTEGER NOT NULL DEFAULT 0,
            bytes_compressed INTEGER NOT NULL DEFAULT 0,
            collector_version TEXT NOT NULL,
            config_version TEXT NOT NULL,
            error_summary TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE UNIQUE INDEX IF NOT EXISTS uq_cycles_scheduled_slot
            ON cycles(slot_utc, origin)
            WHERE trigger_type = 'scheduled' AND origin = 'prospective_live';

        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cycle_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            product TEXT NOT NULL,
            attempt_number INTEGER NOT NULL,
            started_at_utc TEXT NOT NULL,
            finished_at_utc TEXT NOT NULL,
            http_status INTEGER,
            duration_ms INTEGER NOT NULL,
            status TEXT NOT NULL,
            error_type TEXT,
            error_message TEXT,
            retry_after_seconds INTEGER,
            next_retry_at_utc TEXT,
            sanitized_url TEXT NOT NULL,
            FOREIGN KEY (cycle_id) REFERENCES cycles(id) ON DELETE RESTRICT,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE INDEX IF NOT EXISTS idx_attempts_cycle_status
            ON attempts(cycle_id, status);

        CREATE TABLE IF NOT EXISTS payloads (
            sha256 TEXT PRIMARY KEY,
            content_gzip BLOB NOT NULL,
            raw_bytes INTEGER NOT NULL,
            compressed_bytes INTEGER NOT NULL,
            media_type TEXT NOT NULL,
            inserted_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS snapshots (
            id TEXT PRIMARY KEY,
            cycle_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            product TEXT NOT NULL,
            attempt_id INTEGER,
            payload_sha256 TEXT NOT NULL,
            requested_lat REAL NOT NULL,
            requested_lon REAL NOT NULL,
            returned_lat REAL,
            returned_lon REAL,
            elevation_m REAL,
            units_json TEXT NOT NULL,
            fetched_at_utc TEXT NOT NULL,
            issued_at_utc TEXT,
            adapter_version TEXT NOT NULL,
            status TEXT NOT NULL,
            issues_json TEXT NOT NULL DEFAULT '[]',
            hours_count INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (cycle_id) REFERENCES cycles(id) ON DELETE RESTRICT,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT,
            FOREIGN KEY (attempt_id) REFERENCES attempts(id) ON DELETE SET NULL,
            FOREIGN KEY (payload_sha256) REFERENCES payloads(sha256) ON DELETE RESTRICT,
            UNIQUE (cycle_id, point_id, product)
        );

        CREATE INDEX IF NOT EXISTS idx_snapshots_point_product_fetched
            ON snapshots(point_id, product, fetched_at_utc DESC);

        CREATE TABLE IF NOT EXISTS forecast_hours (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id TEXT NOT NULL,
            valid_at_utc TEXT NOT NULL,
            temporal_relation TEXT NOT NULL,
            temperature_2m REAL,
            relative_humidity_2m REAL,
            dew_point_2m REAL,
            apparent_temperature REAL,
            precipitation REAL,
            precipitation_probability REAL,
            pressure_msl REAL,
            cloud_cover REAL,
            wind_speed_10m REAL,
            wind_direction_10m REAL,
            wind_gusts_10m REAL,
            shortwave_radiation REAL,
            cape REAL,
            field_quality_json TEXT NOT NULL DEFAULT '{}',
            FOREIGN KEY (snapshot_id) REFERENCES snapshots(id) ON DELETE CASCADE,
            UNIQUE (snapshot_id, valid_at_utc)
        );

        CREATE INDEX IF NOT EXISTS idx_forecast_hours_valid_snapshot
            ON forecast_hours(valid_at_utc, snapshot_id);

        CREATE TABLE IF NOT EXISTS publications (
            id TEXT PRIMARY KEY,
            cycle_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            origin TEXT NOT NULL,
            available_at_utc TEXT NOT NULL,
            status TEXT NOT NULL,
            supersedes_publication_id TEXT,
            snapshot_ids_json TEXT NOT NULL,
            algorithm_version TEXT NOT NULL,
            window_start_utc TEXT,
            window_end_utc TEXT,
            models_received INTEGER NOT NULL DEFAULT 0,
            models_expected INTEGER NOT NULL DEFAULT 4,
            auto_received INTEGER NOT NULL DEFAULT 0,
            has_partial_warning INTEGER NOT NULL DEFAULT 0,
            summary_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            FOREIGN KEY (cycle_id) REFERENCES cycles(id) ON DELETE RESTRICT,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT,
            FOREIGN KEY (supersedes_publication_id) REFERENCES publications(id) ON DELETE RESTRICT
        );

        CREATE INDEX IF NOT EXISTS idx_publications_point_available
            ON publications(point_id, available_at_utc DESC);

        CREATE TABLE IF NOT EXISTS scheduler_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            owner_id TEXT,
            lease_expires_at_utc TEXT,
            heartbeat_at_utc TEXT,
            quota_paused_until_utc TEXT,
            quota_pause_reason TEXT,
            last_cycle_id TEXT,
            last_slot_utc TEXT,
            last_run_at_utc TEXT,
            budget_json TEXT NOT NULL DEFAULT '{}'
        );

        INSERT OR IGNORE INTO scheduler_state (id) VALUES (1);

        CREATE TABLE IF NOT EXISTS gaps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_utc TEXT NOT NULL,
            end_utc TEXT NOT NULL,
            reason TEXT NOT NULL,
            detected_at_utc TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            UNIQUE (start_utc, end_utc)
        );

        CREATE TABLE IF NOT EXISTS budget_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            at_utc TEXT NOT NULL,
            date_utc TEXT NOT NULL,
            month_utc TEXT NOT NULL,
            cycle_id TEXT,
            point_id TEXT,
            product TEXT,
            http_status INTEGER
        );

        CREATE INDEX IF NOT EXISTS idx_budget_events_date
            ON budget_events(date_utc);
        CREATE INDEX IF NOT EXISTS idx_budget_events_month
            ON budget_events(month_utc);
        """
    )


def _migration_002_archive(conn: sqlite3.Connection) -> None:
    """Migração aditiva v2 para o arquivo meteorológico histórico (Etapa 03).

    Não altera nem apaga tabelas operacionais da Etapa 02 (`prospective_live`).
    Reutiliza `payloads` (gzip + SHA-256) e `points`.
    Usa chaves lógicas canônicas não-nulas em todas as restrições UNIQUE.
    """
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS archive_capabilities (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            model TEXT NOT NULL,
            variable TEXT NOT NULL,
            nominal_lead_hours INTEGER NOT NULL DEFAULT -1,
            verified_from_utc TEXT,
            verified_to_utc TEXT,
            status TEXT NOT NULL,
            evidence_json TEXT NOT NULL DEFAULT '{}',
            checked_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS import_jobs (
            id TEXT PRIMARY KEY,
            idempotency_key TEXT UNIQUE,
            plan_signature TEXT NOT NULL,
            profile TEXT NOT NULL,
            origin_sources_json TEXT NOT NULL,
            status TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            progress_json TEXT NOT NULL DEFAULT '{}',
            budget_json TEXT NOT NULL DEFAULT '{}',
            error_summary TEXT,
            requested_by TEXT NOT NULL DEFAULT 'local',
            created_at_utc TEXT NOT NULL,
            started_at_utc TEXT,
            finished_at_utc TEXT,
            version INTEGER NOT NULL DEFAULT 1
        );

        CREATE INDEX IF NOT EXISTS idx_import_jobs_status_created
            ON import_jobs(status, created_at_utc DESC);

        CREATE TABLE IF NOT EXISTS import_chunks (
            id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            signature TEXT NOT NULL UNIQUE,
            source TEXT NOT NULL,
            model TEXT NOT NULL,
            point_id TEXT NOT NULL,
            start_date TEXT NOT NULL DEFAULT '',
            end_date TEXT NOT NULL DEFAULT '',
            run_init_at_utc TEXT NOT NULL DEFAULT '',
            fields_json TEXT NOT NULL,
            nominal_lead_hours INTEGER NOT NULL DEFAULT -1,
            status TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            lease_owner TEXT,
            lease_expires_at_utc TEXT,
            next_retry_at_utc TEXT,
            error_type TEXT,
            error_message TEXT,
            payload_sha256 TEXT,
            http_status INTEGER,
            raw_bytes INTEGER NOT NULL DEFAULT 0,
            compressed_bytes INTEGER NOT NULL DEFAULT 0,
            valid_count INTEGER NOT NULL DEFAULT 0,
            null_count INTEGER NOT NULL DEFAULT 0,
            invalid_count INTEGER NOT NULL DEFAULT 0,
            duplicate_count INTEGER NOT NULL DEFAULT 0,
            revised_count INTEGER NOT NULL DEFAULT 0,
            updated_at_utc TEXT NOT NULL,
            FOREIGN KEY (job_id) REFERENCES import_jobs(id) ON DELETE CASCADE,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT,
            FOREIGN KEY (payload_sha256) REFERENCES payloads(sha256) ON DELETE RESTRICT
        );

        CREATE INDEX IF NOT EXISTS idx_import_chunks_job_status
            ON import_chunks(job_id, status);

        CREATE INDEX IF NOT EXISTS idx_import_chunks_queue
            ON import_chunks(status, next_retry_at_utc);

        CREATE TABLE IF NOT EXISTS archive_series (
            id TEXT PRIMARY KEY,
            logical_key TEXT NOT NULL UNIQUE,
            point_id TEXT NOT NULL,
            point_config_version TEXT NOT NULL,
            returned_lat REAL,
            returned_lon REAL,
            elevation_m REAL,
            same_cell_warning INTEGER NOT NULL DEFAULT 0,
            source TEXT NOT NULL,
            model TEXT NOT NULL,
            variable TEXT NOT NULL,
            unit TEXT NOT NULL,
            aggregation TEXT NOT NULL,
            nominal_lead_hours INTEGER NOT NULL DEFAULT -1,
            run_init_at_utc TEXT NOT NULL DEFAULT '',
            adapter_version TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE INDEX IF NOT EXISTS idx_archive_series_lookup
            ON archive_series(point_id, source, model, variable);

        CREATE TABLE IF NOT EXISTS archive_values (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            identity_key TEXT NOT NULL,
            series_id TEXT NOT NULL,
            valid_at_utc TEXT NOT NULL,
            interval_start_utc TEXT NOT NULL,
            interval_end_utc TEXT NOT NULL,
            value REAL,
            quality TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 1,
            is_current INTEGER NOT NULL DEFAULT 1,
            chunk_id TEXT,
            payload_sha256 TEXT,
            imported_at_utc TEXT NOT NULL,
            FOREIGN KEY (series_id) REFERENCES archive_series(id) ON DELETE CASCADE,
            FOREIGN KEY (chunk_id) REFERENCES import_chunks(id) ON DELETE SET NULL,
            FOREIGN KEY (payload_sha256) REFERENCES payloads(sha256) ON DELETE RESTRICT,
            UNIQUE (identity_key, revision)
        );

        CREATE INDEX IF NOT EXISTS idx_archive_values_series_valid
            ON archive_values(series_id, valid_at_utc, is_current);

        CREATE TABLE IF NOT EXISTS archive_coverage (
            id TEXT PRIMARY KEY,
            series_id TEXT NOT NULL,
            window_start_utc TEXT NOT NULL,
            window_end_utc TEXT NOT NULL,
            expected_hours INTEGER NOT NULL,
            valid_unique_hours INTEGER NOT NULL,
            null_hours INTEGER NOT NULL,
            missing_axis_hours INTEGER NOT NULL,
            invalid_hours INTEGER NOT NULL,
            duplicate_count INTEGER NOT NULL,
            coverage_pct REAL,
            gaps_json TEXT NOT NULL DEFAULT '[]',
            computed_at_utc TEXT NOT NULL,
            FOREIGN KEY (series_id) REFERENCES archive_series(id) ON DELETE CASCADE,
            UNIQUE (series_id, window_start_utc, window_end_utc)
        );
        """
    )


def _migration_003_stations(conn: sqlite3.Connection) -> None:
    """Migração aditiva v3 para estações meteorológicas e pluviômetros (Etapa 04).

    Nunca grava medições em `forecast_hours` nem altera `prospective_live` ou `archive_*`.
    As 4 estações candidatas SP Águas (E5-051, E5-005, E5-074, E5-022) são semeadas
    separadamente e NUNCA fundidas ou somadas.
    """
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS station_sources (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            short_name TEXT NOT NULL,
            url TEXT NOT NULL,
            license TEXT NOT NULL,
            capabilities_json TEXT NOT NULL,
            status_note TEXT NOT NULL,
            last_verified_date TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS stations (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            external_code TEXT NOT NULL,
            name TEXT NOT NULL,
            municipality TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'SP',
            latitude REAL,
            longitude REAL,
            elevation_m REAL,
            elevation_reference TEXT,
            status TEXT NOT NULL DEFAULT 'candidate',
            station_type TEXT NOT NULL DEFAULT 'pluviometric',
            adapter_status TEXT NOT NULL DEFAULT 'implementada_com_amostra',
            variables_json TEXT NOT NULL DEFAULT '[]',
            possible_duplicate_of TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL,
            FOREIGN KEY (source_id) REFERENCES station_sources(id) ON DELETE RESTRICT,
            UNIQUE (source_id, external_code)
        );

        CREATE TABLE IF NOT EXISTS station_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            station_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            latitude REAL,
            longitude REAL,
            elevation_m REAL,
            status TEXT NOT NULL,
            change_note TEXT NOT NULL,
            recorded_at_utc TEXT NOT NULL,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
            UNIQUE (station_id, version_number)
        );

        CREATE TABLE IF NOT EXISTS station_sensors (
            id TEXT PRIMARY KEY,
            station_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            unit TEXT NOT NULL,
            measurement_type TEXT NOT NULL,
            interval_seconds INTEGER NOT NULL DEFAULT 0,
            counter_type TEXT NOT NULL DEFAULT 'increment',
            notes TEXT,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
            UNIQUE (station_id, variable)
        );

        CREATE TABLE IF NOT EXISTS station_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            station_a_id TEXT NOT NULL,
            station_b_id TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            note TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (station_a_id) REFERENCES stations(id) ON DELETE CASCADE,
            FOREIGN KEY (station_b_id) REFERENCES stations(id) ON DELETE CASCADE,
            UNIQUE (station_a_id, station_b_id, relation_type)
        );

        CREATE TABLE IF NOT EXISTS point_station_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            point_id TEXT NOT NULL,
            station_id TEXT NOT NULL,
            distance_km REAL,
            elevation_delta_m REAL,
            classification TEXT NOT NULL,
            note TEXT,
            updated_at_utc TEXT NOT NULL,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE CASCADE,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
            UNIQUE (point_id, station_id)
        );

        CREATE TABLE IF NOT EXISTS station_imports (
            id TEXT PRIMARY KEY,
            idempotency_key TEXT UNIQUE,
            source_id TEXT NOT NULL,
            station_id TEXT,
            filename TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            status TEXT NOT NULL,
            encoding TEXT NOT NULL,
            delimiter TEXT NOT NULL,
            decimal_sep TEXT NOT NULL,
            total_rows INTEGER NOT NULL DEFAULT 0,
            valid_rows INTEGER NOT NULL DEFAULT 0,
            suspect_rows INTEGER NOT NULL DEFAULT 0,
            invalid_rows INTEGER NOT NULL DEFAULT 0,
            missing_rows INTEGER NOT NULL DEFAULT 0,
            pending_rows INTEGER NOT NULL DEFAULT 0,
            duplicate_rows INTEGER NOT NULL DEFAULT 0,
            revised_rows INTEGER NOT NULL DEFAULT 0,
            warnings_json TEXT NOT NULL DEFAULT '[]',
            error_summary TEXT,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (source_id) REFERENCES station_sources(id) ON DELETE RESTRICT,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            logical_key TEXT NOT NULL UNIQUE,
            station_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            observed_at_utc TEXT NOT NULL,
            interval_start_utc TEXT NOT NULL,
            interval_end_utc TEXT NOT NULL,
            value REAL,
            unit TEXT NOT NULL,
            raw_value TEXT,
            raw_unit TEXT,
            quality TEXT NOT NULL,
            current_revision INTEGER NOT NULL DEFAULT 1,
            import_id TEXT,
            payload_sha256 TEXT,
            imported_at_utc TEXT NOT NULL,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
            FOREIGN KEY (import_id) REFERENCES station_imports(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_observations_station_var_time
            ON observations(station_id, variable, observed_at_utc);

        CREATE TABLE IF NOT EXISTS observation_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            observation_id INTEGER NOT NULL,
            revision INTEGER NOT NULL,
            value REAL,
            raw_value TEXT,
            quality TEXT NOT NULL,
            import_id TEXT,
            payload_sha256 TEXT,
            change_reason TEXT NOT NULL,
            recorded_at_utc TEXT NOT NULL,
            FOREIGN KEY (observation_id) REFERENCES observations(id) ON DELETE CASCADE,
            UNIQUE (observation_id, revision)
        );

        CREATE TABLE IF NOT EXISTS observation_flags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            observation_id INTEGER NOT NULL,
            flag_code TEXT NOT NULL,
            message TEXT NOT NULL,
            FOREIGN KEY (observation_id) REFERENCES observations(id) ON DELETE CASCADE,
            UNIQUE (observation_id, flag_code)
        );

        CREATE TABLE IF NOT EXISTS observation_coverage (
            id TEXT PRIMARY KEY,
            station_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            window_start_utc TEXT NOT NULL,
            window_end_utc TEXT NOT NULL,
            expected_count INTEGER NOT NULL,
            valid_count INTEGER NOT NULL,
            suspect_count INTEGER NOT NULL,
            invalid_count INTEGER NOT NULL,
            missing_count INTEGER NOT NULL,
            pending_count INTEGER NOT NULL,
            coverage_pct REAL,
            computed_at_utc TEXT NOT NULL,
            FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE,
            UNIQUE (station_id, variable, window_start_utc, window_end_utc)
        );
        """
    )
    _seed_station_catalog(conn)


def _seed_station_catalog(conn: sqlite3.Connection) -> None:
    import json

    now_str = format_utc(utc_now())
    sources = [
        (
            "sp-aguas",
            "SP Águas — Rede Pluviométrica (ex-DAEE)",
            "SP Águas",
            "https://ph.spaguas.sp.gov.br/Pluviometricos",
            "Dados públicos estaduais SP (atribuição SP Águas)",
            json.dumps({
                "catalog": "implementada_com_amostra",
                "fileImport": "implementada_com_amostra",
                "historicalDownload": "requer_acao_externa",
                "livePoll": "somente_catalogo",
            }),
            "Cadastro oficial contém postos E5-051/E5-005 (Buri) e E5-074/E5-022 (Aracaçu). Importação CSV/TXT disponível.",
            "2026-12-21",
        ),
        (
            "inmet",
            "INMET — Instituto Nacional de Meteorologia",
            "INMET",
            "https://portal.inmet.gov.br/dadoshistoricos/",
            "Dados públicos federais (atribuição INMET)",
            json.dumps({
                "catalog": "somente_catalogo",
                "fileImport": "implementada_com_amostra",
                "historicalDownload": "requer_acao_externa",
                "livePoll": "indisponivel",
            }),
            "Arquivos anuais CSV/ZIP públicos; importação local sanitizada suportada (encoding Latin-1/Win-1252).",
            "2026-12-21",
        ),
        (
            "cemaden",
            "Cemaden — Centro Nacional de Monitoramento",
            "Cemaden",
            "https://mapainterativo.cemaden.gov.br/",
            "Dados públicos federais (atribuição Cemaden)",
            json.dumps({
                "catalog": "somente_catalogo",
                "fileImport": "implementada_com_amostra",
                "historicalDownload": "requer_acao_externa",
                "livePoll": "indisponivel",
            }),
            "Pluviômetros automáticos; importação local via arquivo delimitado suportada.",
            "2026-12-21",
        ),
        (
            "ana-hidroweb",
            "ANA — HidroWeb / Rede Hidrometeorológica Nacional",
            "ANA HidroWeb",
            "https://www.snirh.gov.br/hidroweb/",
            "Dados públicos federais (atribuição ANA)",
            json.dumps({
                "catalog": "somente_catalogo",
                "fileImport": "implementada_com_amostra",
                "historicalDownload": "requer_acao_externa",
                "livePoll": "nao_suportada",
            }),
            "Séries históricas em CSV/TXT; importação manual assistida sem scraping.",
            "2026-12-21",
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO station_sources (
            id, name, short_name, url, license, capabilities_json, status_note, last_verified_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sources,
    )

    # 4 estações candidatas SP Águas mantidas estritamente SEPARADAS (nunca fundidas!)
    stations = [
        ("sp-aguas-e5-051", "sp-aguas", "E5-051", "Buri (Sede)", "Buri", "SP", -23.80000, -48.58333, None, None, "candidate", "pluviometric", "implementada_com_amostra", '["precipitation"]', None, '{"note":"Referência cadastral SP Águas para Buri Sede."}'),
        ("sp-aguas-e5-005", "sp-aguas", "E5-005", "Buri (EFS — histórica)", "Buri", "SP", -23.80000, -48.58333, None, None, "candidate", "pluviometric", "implementada_com_amostra", '["precipitation"]', "sp-aguas-e5-051", '{"note":"Posto histórico distinto; nunca fundir ou somar com E5-051."}'),
        ("sp-aguas-e5-074", "sp-aguas", "E5-074", "Aracaçu", "Buri", "SP", -23.71667, -48.48333, None, None, "candidate", "pluviometric", "implementada_com_amostra", '["precipitation"]', None, '{"note":"Referência cadastral SP Águas para Aracaçu."}'),
        ("sp-aguas-e5-022", "sp-aguas", "E5-022", "Aracaçu (EFS — histórica)", "Buri", "SP", -23.71667, -48.48333, None, None, "candidate", "pluviometric", "implementada_com_amostra", '["precipitation"]', "sp-aguas-e5-074", '{"note":"Posto histórico distinto; nunca fundir ou somar com E5-074."}'),
    ]
    for st in stations:
        conn.execute(
            """
            INSERT OR IGNORE INTO stations (
                id, source_id, external_code, name, municipality, state,
                latitude, longitude, elevation_m, elevation_reference,
                status, station_type, adapter_status, variables_json,
                possible_duplicate_of, metadata_json, created_at_utc, updated_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*st, now_str, now_str),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO station_versions (
                station_id, version_number, latitude, longitude, elevation_m, status, change_note, recorded_at_utc
            ) VALUES (?, 1, ?, ?, ?, ?, ?, ?)
            """,
            (st[0], st[6], st[7], st[8], st[10], "Seed cadastral inicial Etapa 04 (sem medição real).", now_str),
        )


def _migration_004_verification(conn: sqlite3.Connection) -> None:
    """Migração aditiva v4 para avaliação da precisão das previsões (Etapa 05).

    Não altera tabelas de Etapas 02, 03 ou 04.
    """
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS verification_runs (
            id TEXT PRIMARY KEY,
            point_id TEXT NOT NULL,
            station_id TEXT,
            source TEXT NOT NULL,
            variable TEXT NOT NULL,
            threshold_mm REAL NOT NULL DEFAULT 0.1,
            min_sample_size INTEGER NOT NULL DEFAULT 20,
            lead_hours INTEGER NOT NULL DEFAULT -1,
            cutoff_utc TEXT,
            from_date TEXT,
            to_date TEXT,
            status TEXT NOT NULL,
            pair_count INTEGER NOT NULL DEFAULT 0,
            label TEXT,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE INDEX IF NOT EXISTS idx_verification_runs_created
            ON verification_runs(created_at_utc DESC);

        CREATE TABLE IF NOT EXISTS verification_pairs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            pair_key TEXT NOT NULL,
            point_id TEXT NOT NULL,
            station_id TEXT NOT NULL,
            source TEXT NOT NULL,
            model TEXT NOT NULL,
            variable TEXT NOT NULL,
            valid_at_utc TEXT NOT NULL,
            forecast_available_at_utc TEXT,
            forecast_value REAL,
            observed_value REAL NOT NULL,
            error REAL,
            abs_error REAL,
            contingency TEXT,
            observed_quality TEXT NOT NULL,
            lead_hours INTEGER,
            FOREIGN KEY (run_id) REFERENCES verification_runs(id) ON DELETE CASCADE,
            UNIQUE (run_id, pair_key)
        );

        CREATE INDEX IF NOT EXISTS idx_verification_pairs_run_model
            ON verification_pairs(run_id, model, valid_at_utc);

        CREATE TABLE IF NOT EXISTS verification_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            model TEXT NOT NULL,
            variable TEXT NOT NULL,
            sample_count INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            mae REAL,
            rmse REAL,
            bias REAL,
            abs_error_p90 REAL,
            brier REAL,
            hits INTEGER NOT NULL DEFAULT 0,
            false_alarms INTEGER NOT NULL DEFAULT 0,
            misses INTEGER NOT NULL DEFAULT 0,
            correct_negatives INTEGER NOT NULL DEFAULT 0,
            pod REAL,
            far REAL,
            csi REAL,
            FOREIGN KEY (run_id) REFERENCES verification_runs(id) ON DELETE CASCADE,
            UNIQUE (run_id, point_id, model, variable)
        );
        """
    )


def _migration_005_ml_local(conn: sqlite3.Connection) -> None:
    """Migração aditiva v5 para IA meteorológica local em CPU (Etapa 06).

    Artefatos são estritamente JSON (zero pickle) verificados por SHA-256.
    Não altera tabelas das Etapas 02–05.
    """
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS ml_experiments (
            id TEXT PRIMARY KEY,
            point_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            candidate_type TEXT NOT NULL,
            status TEXT NOT NULL,
            seed INTEGER NOT NULL DEFAULT 42,
            folds INTEGER NOT NULL DEFAULT 3,
            pair_count INTEGER NOT NULL DEFAULT 0,
            summary_json TEXT NOT NULL DEFAULT '{}',
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS ml_models (
            id TEXT PRIMARY KEY,
            experiment_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            model_type TEXT NOT NULL,
            artifact_json TEXT NOT NULL,
            artifact_sha256 TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'candidate',
            eligible_for_activation INTEGER NOT NULL DEFAULT 0,
            metric_name TEXT NOT NULL,
            baseline_metric REAL,
            candidate_metric REAL,
            relative_gain_pct REAL,
            bootstrap_ci95_low REAL,
            bootstrap_ci95_high REAL,
            sample_count INTEGER NOT NULL DEFAULT 0,
            reason TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (experiment_id) REFERENCES ml_experiments(id) ON DELETE CASCADE,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS ml_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model_id TEXT NOT NULL,
            fold_number INTEGER NOT NULL,
            train_size INTEGER NOT NULL,
            val_size INTEGER NOT NULL,
            baseline_metric REAL,
            candidate_metric REAL,
            FOREIGN KEY (model_id) REFERENCES ml_models(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ml_deployments (
            id TEXT PRIMARY KEY,
            model_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            mode TEXT NOT NULL,
            status TEXT NOT NULL,
            consecutive_failures INTEGER NOT NULL DEFAULT 0,
            authorized INTEGER NOT NULL DEFAULT 0,
            authorization_note TEXT,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL,
            FOREIGN KEY (model_id) REFERENCES ml_models(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ml_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model_id TEXT NOT NULL,
            deployment_id TEXT,
            mode TEXT NOT NULL,
            point_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            valid_at_utc TEXT NOT NULL,
            reference_value REAL,
            predicted_value REAL,
            fallback_used INTEGER NOT NULL DEFAULT 0,
            error_reason TEXT,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (model_id) REFERENCES ml_models(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ml_monitoring_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deployment_id TEXT,
            model_id TEXT,
            event_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at_utc TEXT NOT NULL
        );
        """
    )


def _migration_006_remote_nowcasting(conn: sqlite3.Connection) -> None:
    """Migração aditiva v6 para radar, satélite e nowcasting 0–120 min (Etapa 07)."""
    import json

    now_str = format_utc(utc_now())
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS remote_sources (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            product_type TEXT NOT NULL,
            url TEXT NOT NULL,
            license TEXT NOT NULL,
            capabilities_json TEXT NOT NULL,
            status TEXT NOT NULL,
            attribution TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS remote_frames (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            product TEXT NOT NULL,
            observed_at_utc TEXT NOT NULL,
            available_at_utc TEXT NOT NULL,
            unit TEXT NOT NULL,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            min_value REAL,
            max_value REAL,
            state TEXT NOT NULL,
            FOREIGN KEY (source_id) REFERENCES remote_sources(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS remote_grids (
            frame_id TEXT PRIMARY KEY,
            grid_json TEXT NOT NULL,
            FOREIGN KEY (frame_id) REFERENCES remote_frames(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS remote_samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            frame_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            radius_km REAL NOT NULL,
            value_max REAL,
            value_mean REAL,
            fraction_above_threshold REAL,
            threshold REAL,
            state TEXT NOT NULL,
            FOREIGN KEY (frame_id) REFERENCES remote_frames(id) ON DELETE CASCADE,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS motion_runs (
            id TEXT PRIMARY KEY,
            frame_prev_id TEXT,
            frame_curr_id TEXT,
            method TEXT NOT NULL,
            dx_cells REAL,
            dy_cells REAL,
            direction_to_deg REAL,
            speed_kmh REAL,
            state TEXT NOT NULL,
            created_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS nowcast_outputs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            point_id TEXT NOT NULL,
            method TEXT NOT NULL,
            lead_minutes INTEGER NOT NULL,
            valid_at_utc TEXT NOT NULL,
            state TEXT NOT NULL,
            signal_detected INTEGER NOT NULL DEFAULT 0,
            value_max REAL,
            fraction_above_threshold REAL,
            unit TEXT NOT NULL,
            note TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS nowcast_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            point_id TEXT NOT NULL,
            method TEXT NOT NULL,
            sample_count INTEGER NOT NULL DEFAULT 0,
            hits INTEGER NOT NULL DEFAULT 0,
            false_alarms INTEGER NOT NULL DEFAULT 0,
            misses INTEGER NOT NULL DEFAULT 0,
            correct_negatives INTEGER NOT NULL DEFAULT 0,
            pod REAL,
            far REAL,
            csi REAL,
            mae REAL,
            fss REAL,
            baseline_csi REAL,
            baseline_fss REAL,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );
        """
    )

    sources = [
        ("ipmet-unesp", "IPMet / UNESP (Radar Bauru/Presidente Prudente)", "radar", "https://www.ipmetradar.com.br/", "Uso público informativo (atribuição IPMet/UNESP)", json.dumps({"catalog": "somente_catalogo", "liveIngest": "requer_acao_externa"}), "somente_catalogo", "Radar IPMet/UNESP — refletividade não é convertida em mm/h por Z-R automático."),
        ("inpe-cptec", "INPE / CPTEC (Satélite/Produtos)", "satellite", "https://www.cptec.inpe.br/", "Dados públicos federais (atribuição INPE/CPTEC)", json.dumps({"catalog": "somente_catalogo", "liveIngest": "requer_acao_externa"}), "somente_catalogo", "INPE/CPTEC — canais infravermelhos não equivalem a chuva medida no solo."),
        ("noaa-goes19", "NOAA GOES-19 (ABI-L2-RRQPEF / ABI-L2-CMIPF C13)", "satellite", "https://www.noaa.gov/", "Domínio público (EUA)", json.dumps({"catalog": "somente_catalogo", "liveIngest": "indisponivel"}), "somente_catalogo", "NOAA GOES-19 — taxa estimada RRQPEF e brilho IR C13 (K→°C) tratados em unidades distintas."),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO remote_sources (
            id, name, product_type, url, license, capabilities_json, status, attribution
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sources,
    )
    _ = now_str


def _migration_007_alerts_and_push(conn: sqlite3.Connection) -> None:
    """Migração aditiva v7 para central de avisos e Web Push (Etapa 08 — dry_run)."""
    now_str = format_utc(utc_now())
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS alert_rules (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            variable TEXT NOT NULL,
            operator TEXT NOT NULL,
            threshold REAL NOT NULL,
            severity TEXT NOT NULL,
            cooldown_minutes INTEGER NOT NULL DEFAULT 180,
            enabled INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS alert_events (
            id TEXT PRIMARY KEY,
            event_key TEXT NOT NULL UNIQUE,
            rule_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            severity TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            transport TEXT NOT NULL DEFAULT 'dry_run',
            quiet_hours_suppressed INTEGER NOT NULL DEFAULT 0,
            triggered_at_utc TEXT NOT NULL,
            valid_at_utc TEXT NOT NULL,
            FOREIGN KEY (rule_id) REFERENCES alert_rules(id) ON DELETE CASCADE,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS alert_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            status TEXT NOT NULL,
            recorded_at_utc TEXT NOT NULL,
            FOREIGN KEY (event_id) REFERENCES alert_events(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS alert_preferences (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            quiet_start_local TEXT NOT NULL DEFAULT '22:00',
            quiet_end_local TEXT NOT NULL DEFAULT '07:00',
            min_severity TEXT NOT NULL DEFAULT 'info',
            enabled INTEGER NOT NULL DEFAULT 1,
            updated_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS push_subscriptions (
            id TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            endpoint_hash TEXT NOT NULL UNIQUE,
            endpoint_masked TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'registered_dry_run',
            created_at_utc TEXT NOT NULL
        );
        """
    )
    rules = [
        ("rain-heavy", "Chuva forte horária", "precipitacao", "precipitation", ">=", 10.0, "alerta", 180, 1),
        ("rain-extreme", "Chuva muito intensa", "precipitacao", "precipitation", ">=", 25.0, "critico", 120, 1),
        ("gust-strong", "Rajada de vento forte", "vento", "wind_gusts_10m", ">=", 50.0, "aviso", 180, 1),
        ("heat-high", "Calor elevado", "temperatura", "temperature_2m", ">=", 35.0, "aviso", 360, 1),
        ("cold-low", "Frio acentuado", "temperatura", "temperature_2m", "<=", 6.0, "aviso", 360, 1),
        ("climate-bulletin", "Boletim climático diário", "climate_bulletin", "precipitation", ">=", 0.0, "info", 1440, 1),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO alert_rules (id, name, category, variable, operator, threshold, severity, cooldown_minutes, enabled) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rules,
    )
    conn.execute(
        "INSERT OR IGNORE INTO alert_preferences (id, quiet_start_local, quiet_end_local, min_severity, enabled, updated_at_utc) VALUES (1, '22:00', '07:00', 'info', 1, ?)",
        (now_str,),
    )


def _migration_008_climate(conn: sqlite3.Connection) -> None:
    """Migração aditiva v8 para tendências climáticas (Etapa 09)."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS climate_sources (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            horizon TEXT NOT NULL,
            status TEXT NOT NULL,
            attribution TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS climate_runs (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            issued_at_utc TEXT,
            horizon TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (source_id) REFERENCES climate_sources(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS climate_outlooks (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            point_id TEXT NOT NULL,
            variable TEXT NOT NULL,
            horizon TEXT NOT NULL,
            period_label TEXT NOT NULL,
            anomaly_value REAL,
            anomaly_unit TEXT NOT NULL,
            anomaly_pct REAL,
            tercile_below INTEGER,
            tercile_near INTEGER,
            tercile_above INTEGER,
            editorial_label TEXT NOT NULL,
            note TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (source_id) REFERENCES climate_sources(id) ON DELETE RESTRICT,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS climate_bulletins (
            id TEXT PRIMARY KEY,
            point_id TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'climate_bulletin',
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE RESTRICT
        );
        """
    )
    sources = [
        ("ecmwf-ec46", "ECMWF Sub-sazonal (EC46)", "weekly", "somente_catalogo", "ECMWF via catálogo aberto (CC BY 4.0) — anomalias não são somadas à média ERA5."),
        ("ecmwf-seas5", "ECMWF Sazonal (SEAS5)", "seasonal", "somente_catalogo", "ECMWF SEAS5 — probabilidades em tercis."),
        ("era5-baseline", "Referência em grade ERA5 (1991–2020)", "monthly", "somente_catalogo", "Grade histórica ERA5 (não é normal oficial de estação)."),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO climate_sources (id, name, horizon, status, attribution) VALUES (?, ?, ?, ?, ?)",
        sources,
    )


MIGRATIONS: list[tuple[int, str, Callable[[sqlite3.Connection], None]]] = [
    (1, "001_initial_schema", _migration_001_initial),
    (2, "002_archive_history", _migration_002_archive),
    (3, "003_stations_observations", _migration_003_stations),
    (4, "004_verification_accuracy", _migration_004_verification),
    (5, "005_ml_local", _migration_005_ml_local),
    (6, "006_remote_nowcasting", _migration_006_remote_nowcasting),
    (7, "007_alerts_and_push", _migration_007_alerts_and_push),
    (8, "008_climate_trends", _migration_008_climate),
]


def seed_points(conn: sqlite3.Connection) -> None:
    import json

    now_str = format_utc(utc_now())
    for p in POINTS.values():
        conn.execute(
            """
            INSERT INTO points (
                id, name, short_name, latitude, longitude, timezone,
                cadastral_ref, alt_cadastral_refs_json, config_version, updated_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                short_name = excluded.short_name,
                latitude = excluded.latitude,
                longitude = excluded.longitude,
                timezone = excluded.timezone,
                cadastral_ref = excluded.cadastral_ref,
                alt_cadastral_refs_json = excluded.alt_cadastral_refs_json,
                config_version = excluded.config_version,
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                p.id,
                p.name,
                p.short_name,
                p.latitude,
                p.longitude,
                TIMEZONE_LOCAL,
                p.cadastral_ref,
                json.dumps(list(p.alt_cadastral_refs), ensure_ascii=False),
                CONFIG_VERSION,
                now_str,
            ),
        )


def run_migrations(conn: sqlite3.Connection) -> int:
    """Executa migrações pendentes de forma idempotente sem apagar dados."""
    configure_connection(conn)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at_utc TEXT NOT NULL
        );
        """
    )
    applied = {
        row[0]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    current = max(applied) if applied else 0
    for version, name, fn in MIGRATIONS:
        if version in applied:
            continue
        with conn:
            fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at_utc) VALUES (?, ?, ?)",
                (version, name, format_utc(utc_now())),
            )
            current = version
    with conn:
        seed_points(conn)
    return current


def get_migration_version(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except sqlite3.Error:
        return 0
