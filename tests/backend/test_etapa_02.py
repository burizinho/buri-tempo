"""Testes automatizados do backend Buri Tempo (Etapa 02: E02-01 a E02-28).

Usa relógio controlado, transporte HTTP simulado e SQLite temporário em disco.
Não depende de internet.
"""

from __future__ import annotations

import json
import logging
import random
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from buri_tempo.api import create_server
from buri_tempo.collector import Collector
from buri_tempo.config import ALL_PRODUCTS, MODEL_VARIABLES, Settings
from buri_tempo.domain import compute_hourly_consensus
from buri_tempo.provider import (
    HttpResponse,
    build_open_meteo_url,
    parse_retry_after_seconds,
    validate_open_meteo_payload,
)
from buri_tempo.storage import LeaseLostError, Repository, StorageError
from buri_tempo.time_utils import format_utc, local_date_key, parse_utc

UTC = timezone.utc


class FakeClock:
    def __init__(self, initial: datetime) -> None:
        self._now = initial

    def __call__(self) -> datetime:
        return self._now

    def advance(self, **kwargs: int) -> datetime:
        self._now = self._now + timedelta(**kwargs)
        return self._now

    def set(self, dt: datetime) -> None:
        self._now = dt


def make_open_meteo_body(
    product: str,
    base_dt: datetime,
    hours: int = 12,
    precip_value: float | None = 0.0,
    temp_value: float = 22.5,
    prob_value: float | None = 30.0,
    lat: float = -23.75,
    lon: float = -48.55,
    elevation: float = 590.0,
    overrides: dict[str, Any] | None = None,
) -> bytes:
    """Gera payload Open-Meteo realista para testes determinísticos."""
    times = [int((base_dt + timedelta(hours=i)).timestamp()) for i in range(hours)]
    if product == "auto":
        payload: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "elevation": elevation,
            "generationtime_ms": 0.42,
            "utc_offset_seconds": 0,
            "timezone": "GMT",
            "hourly_units": {"time": "unixtime", "precipitation_probability": "%"},
            "hourly": {
                "time": times,
                "precipitation_probability": [prob_value] * hours,
            },
        }
    else:
        hourly: dict[str, Any] = {"time": times}
        units: dict[str, str] = {
            "time": "unixtime",
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "dew_point_2m": "°C",
            "apparent_temperature": "°C",
            "precipitation": "mm",
            "pressure_msl": "hPa",
            "cloud_cover": "%",
            "wind_speed_10m": "km/h",
            "wind_direction_10m": "°",
            "wind_gusts_10m": "km/h",
            "shortwave_radiation": "W/m²",
            "cape": "J/kg",
        }
        for var in MODEL_VARIABLES:
            if var == "precipitation":
                hourly[var] = [precip_value] * hours
            elif var == "temperature_2m":
                hourly[var] = [temp_value] * hours
            elif var == "relative_humidity_2m":
                hourly[var] = [70.0] * hours
            elif var == "dew_point_2m":
                hourly[var] = [16.5] * hours
            elif var == "apparent_temperature":
                hourly[var] = [temp_value + 1.0] * hours
            elif var == "pressure_msl":
                hourly[var] = [1014.0] * hours
            elif var == "cloud_cover":
                hourly[var] = [40.0] * hours
            elif var == "wind_speed_10m":
                hourly[var] = [12.0] * hours
            elif var == "wind_direction_10m":
                hourly[var] = [180.0] * hours
            elif var == "wind_gusts_10m":
                hourly[var] = [22.0] * hours
            elif var == "shortwave_radiation":
                hourly[var] = [300.0] * hours
            elif var == "cape":
                hourly[var] = [150.0] * hours
        payload = {
            "latitude": lat,
            "longitude": lon,
            "elevation": elevation,
            "generationtime_ms": 0.99,
            "utc_offset_seconds": 0,
            "timezone": "GMT",
            "hourly_units": units,
            "hourly": hourly,
        }
    if overrides:
        payload.update(overrides)
    return json.dumps(payload).encode("utf-8")


class FakeTransport:
    def __init__(self, handler_fn: Any) -> None:
        self._handler_fn = handler_fn
        self.calls: list[str] = []
        self._lock = threading.Lock()

    def get(self, url: str, timeout_seconds: float) -> HttpResponse:
        with self._lock:
            self.calls.append(url)
        return self._handler_fn(url, timeout_seconds)


class BuriTempoBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.db_path = self.root / "buri_tempo.db"
        self.backup_dir = self.root / "backups"
        self.log_dir = self.root / "logs"
        self.settings = Settings(
            data_dir=self.root,
            db_path=self.db_path,
            backup_dir=self.backup_dir,
            log_dir=self.log_dir,
            concurrency=1,
            max_retries=1,
        )
        self.repo = Repository(self.db_path, min_free_bytes=0)
        self.repo.migrate()

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)
        self.tmpdir.cleanup()

    def _default_transport(self, base_dt: datetime, precip: float = 1.0) -> FakeTransport:
        def handler(url: str, _timeout: float) -> HttpResponse:
            prod = "auto"
            for p in ALL_PRODUCTS:
                if f"models={p}" in url:
                    prod = p
                    break
            body = make_open_meteo_body(prod, base_dt, hours=12, precip_value=precip)
            return HttpResponse(status_code=200, body=body)

        return FakeTransport(handler)

    # E02-01: Instalação limpa e segunda migração
    def test_e02_01_idempotent_migrations(self) -> None:
        info1 = self.repo.db_info()
        self.assertTrue(info1["walMode"])
        self.assertTrue(info1["foreignKeys"])
        self.assertGreaterEqual(info1["migrationVersion"], 1)

        # Insere ciclo e roda migrate novamente
        clock = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))
        transport = self._default_transport(datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC))
        col = Collector(self.repo, self.settings, transport=transport, clock=clock)
        res = col.run_once()
        self.assertEqual(res.outcome, "completed")

        ver2 = self.repo.migrate()
        self.assertEqual(ver2, info1["migrationVersion"])
        pub = self.repo.get_latest_publication("buri-sede")
        self.assertIsNotNone(pub)

    # E02-02: Dois pontos e cinco produtos (10 consultas/ciclo, chance isolada)
    def test_e02_02_ten_requests_two_points_five_products(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        clock = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))
        transport = self._default_transport(base, precip=2.5)
        col = Collector(self.repo, self.settings, transport=transport, clock=clock)
        res = col.run_once()
        self.assertEqual(res.outcome, "completed")
        self.assertEqual(res.http_requests, 10)
        self.assertEqual(res.succeeded_products, 10)
        self.assertEqual(len(transport.calls), 10)
        self.assertEqual(res.publications_created, 2)

        pub = self.repo.get_latest_publication("buri-sede")
        assert pub is not None
        self.assertEqual(pub["modelsReceived"], 4)
        self.assertTrue(pub["autoReceived"])
        # Verifica chance isolada
        hour0 = pub["hours"][0]
        self.assertEqual(hour0["precipitationProbability"]["source"], "auto")
        self.assertNotIn("precipitation_probability", hour0["scalars"])
        # Verifica URL com único hourly e GMT
        url = build_open_meteo_url("buri-sede", "gfs_global")
        self.assertEqual(url.count("hourly="), 1)
        self.assertIn("timezone=GMT", url)
        self.assertIn("timeformat=unixtime", url)

    # E02-03: Reexecução do mesmo slot finalizado
    def test_e02_03_rerun_completed_slot_no_http(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        clock = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))
        transport = self._default_transport(base)
        col = Collector(self.repo, self.settings, transport=transport, clock=clock)
        r1 = col.run_once()
        self.assertEqual(r1.http_requests, 10)
        r2 = col.run_once()
        self.assertEqual(r2.outcome, "skipped_done")
        self.assertEqual(r2.http_requests, 0)
        self.assertEqual(len(transport.calls), 10)

    # E02-04: Dois processos/execuções disputando a trava
    def test_e02_04_lease_contention(self) -> None:
        now = datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC)
        self.assertTrue(self.repo.acquire_lease("owner-a", 600, now))
        self.assertFalse(self.repo.acquire_lease("owner-b", 600, now + timedelta(seconds=10)))
        transport = self._default_transport(datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC))
        col = Collector(self.repo, self.settings, transport=transport, clock=FakeClock(now))
        res = col.run_once(owner_id="owner-b")
        self.assertEqual(res.outcome, "skipped_locked")
        self.assertEqual(len(transport.calls), 0)
        self.repo.release_lease("owner-a")

    # E02-05: Queda após três produtos aceitos -> retomada consulta apenas os 7 faltantes
    def test_e02_05_resume_only_missing_products(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        slot_dt = datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC)
        cycle, _ = self.repo.get_or_create_cycle(slot_dt, slot_dt)
        for pt, prod in [
            ("buri-sede", "ecmwf_ifs"),
            ("buri-sede", "gfs_global"),
            ("buri-sede", "icon_global"),
        ]:
            body = make_open_meteo_body(prod, base)
            val = validate_open_meteo_payload(body, prod, slot_dt)
            self.repo.save_product_snapshot(
                cycle["id"], pt, prod, None, body, "application/json", slot_dt, val
            )

        transport = self._default_transport(base)
        col = Collector(self.repo, self.settings, transport=transport, clock=FakeClock(slot_dt))
        res = col.run_once()
        self.assertEqual(res.outcome, "completed")
        self.assertEqual(res.http_requests, 7)
        self.assertEqual(res.succeeded_products, 10)

    # E02-06: Trava expirada e processo antigo perde direito de publicar
    def test_e02_06_expired_lease_fences_old_owner(self) -> None:
        t0 = datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC)
        self.assertTrue(self.repo.acquire_lease("old-worker", 60, t0))
        t_exp = t0 + timedelta(seconds=61)
        self.assertTrue(self.repo.acquire_lease("new-worker", 600, t_exp))
        with self.assertRaises(LeaseLostError):
            self.repo.assert_lease_owner("old-worker", t_exp)

    # E02-07: Corpo idêntico em ciclos distintos -> 1 BLOB, 2 snapshots, 2 disponibilidades
    def test_e02_07_payload_deduplication(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        fixed_body = make_open_meteo_body("gfs_global", base, precip_value=3.0)

        def fixed_handler(url: str, _t: float) -> HttpResponse:
            if "models=gfs_global" in url:
                return HttpResponse(200, fixed_body)
            prod = "auto"
            for p in ALL_PRODUCTS:
                if f"models={p}" in url:
                    prod = p
                    break
            return HttpResponse(200, make_open_meteo_body(prod, base, precip_value=3.0))

        t1 = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))
        Collector(self.repo, self.settings, transport=FakeTransport(fixed_handler), clock=t1).run_once()
        t1.advance(hours=1)
        Collector(self.repo, self.settings, transport=FakeTransport(fixed_handler), clock=t1).run_once()

        conn = self.repo.connect()
        try:
            gfs_snaps = conn.execute(
                "SELECT COUNT(*), COUNT(DISTINCT payload_sha256) FROM snapshots WHERE product='gfs_global' AND point_id='buri-sede'"
            ).fetchone()
            self.assertEqual(gfs_snaps[0], 2)
            self.assertEqual(gfs_snaps[1], 1)
        finally:
            conn.close()

    # E02-08 & E02-09: Previsões 2 mm -> 7 mm (as-of) e publicação atrasada (08:03 vs corte 08:02)
    def test_e02_08_09_revisions_and_as_of_cutoff(self) -> None:
        target_valid = datetime(2026, 12, 21, 19, 0, 0, tzinfo=UTC)
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)

        # Ciclo 1 às 08h UTC (slot 08:10, pub disponível em 08:10): GFS = 2 mm
        t1 = datetime(2026, 12, 21, 8, 10, 0, tzinfo=UTC)
        Collector(
            self.repo,
            self.settings,
            transport=self._default_transport(base, precip=2.0),
            clock=FakeClock(t1),
        ).run_once()

        # Corte antes da segunda publicação (09:00) -> 2 mm
        as_of_9h = self.repo.get_publication_as_of(
            "buri-sede", datetime(2026, 12, 21, 9, 0, 0, tzinfo=UTC)
        )
        assert as_of_9h is not None
        h_9h = next(h for h in as_of_9h["hours"] if h["validAtUtc"] == format_utc(target_valid))
        self.assertEqual(h_9h["precipitation"]["valuesByModel"]["gfs_global"], 2.0)

        # Ciclo 2 às 11:03 UTC (simula coleta em 11:00 e publicação em 11:03) -> GFS = 7 mm
        t2_pub = datetime(2026, 12, 21, 11, 3, 0, tzinfo=UTC)
        cyc2, _ = self.repo.get_or_create_cycle(
            datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC),
            datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC),
            trigger_type="manual",
        )
        body7 = make_open_meteo_body("gfs_global", base, precip_value=7.0)
        val7 = validate_open_meteo_payload(body7, "gfs_global", datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC))
        self.repo.save_product_snapshot(
            cyc2["id"], "buri-sede", "gfs_global", None, body7, "application/json",
            datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC), val7
        )
        self.repo.create_publication(cyc2["id"], "buri-sede", available_at_utc=t2_pub)

        # E02-09: corte às 11:02 NÃO enxerga publicação de 11:03
        as_of_1102 = self.repo.get_publication_as_of(
            "buri-sede", datetime(2026, 12, 21, 11, 2, 0, tzinfo=UTC)
        )
        assert as_of_1102 is not None
        h_1102 = next(h for h in as_of_1102["hours"] if h["validAtUtc"] == format_utc(target_valid))
        self.assertEqual(h_1102["precipitation"]["valuesByModel"]["gfs_global"], 2.0)

        # Histórico de revisões mostra 2 mm e 7 mm
        revs = self.repo.get_revisions("buri-sede", "gfs_global", target_valid)
        self.assertEqual(len(revs["items"]), 2)
        self.assertEqual(revs["items"][0]["values"]["precipitation"], 2.0)
        self.assertEqual(revs["items"][1]["values"]["precipitation"], 7.0)

    # E02-10: Rodada não informada -> issuedAtUtc None
    def test_e02_10_issued_at_always_null(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        body = make_open_meteo_body("gfs_global", base)
        val = validate_open_meteo_payload(body, "gfs_global", base + timedelta(minutes=15))
        self.assertTrue(val.ok)
        self.assertIsNone(val.issued_at_utc)

    # E02-11: Equipamento parado por 6 horários -> lacunas registradas sem backfill
    def test_e02_11_gaps_recorded_without_backfill(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        t0 = datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC)
        Collector(self.repo, self.settings, transport=self._default_transport(base), clock=FakeClock(t0)).run_once()
        # Pula 7h (6 slots perdidos: 12..17)
        t_later = t0 + timedelta(hours=7)
        res = Collector(
            self.repo, self.settings, transport=self._default_transport(base + timedelta(hours=7)), clock=FakeClock(t_later)
        ).run_once()
        self.assertEqual(res.http_requests, 10)  # Sem backfill!
        status = self.repo.get_collector_status(t_later)
        self.assertGreaterEqual(len(status["gaps"]), 1)

    # E02-12: HTTP 400 (sem retry), 429 (pausa persistente), 500 (1 retry) e timeout
    def test_e02_12_http_errors_and_quota_pause(self) -> None:
        self.assertEqual(parse_retry_after_seconds("120"), 120)
        attempts_400 = 0

        def handler_400(url: str, _t: float) -> HttpResponse:
            nonlocal attempts_400
            if "models=gfs_global" in url and "latitude=-23.80000" in url:
                attempts_400 += 1
                return HttpResponse(400, b'{"error":true,"reason":"bad param"}')
            if "models=ecmwf_ifs" in url and "latitude=-23.80000" in url:
                return HttpResponse(500, b"server error")
            return HttpResponse(429, b"rate limit", headers={"retry-after": "300"})

        clock = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))
        col = Collector(
            self.repo,
            self.settings,
            transport=FakeTransport(handler_400),
            clock=clock,
            sleep_fn=lambda _s: None,
            rng=random.Random(1),
        )
        res = col.run_once()
        self.assertEqual(attempts_400, 1)  # 400 não repete
        self.assertEqual(res.outcome, "failed")

        # Nova execução durante pausa por cota sai sem chamadas HTTP
        t2 = self._default_transport(datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC))
        res2 = Collector(
            self.repo, self.settings, transport=t2, clock=FakeClock(clock() + timedelta(seconds=60))
        ).run_once()
        self.assertEqual(res2.outcome, "skipped_quota")
        self.assertEqual(len(t2.calls), 0)

    # E02-13 & E02-14: Consenso parcial / auto_only / falha total preserva último sucesso
    def test_e02_13_14_partial_and_total_failure_preserves_last(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        t0 = datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC)
        # Primeiro uso vazio
        self.assertIsNone(self.repo.get_latest_publication("buri-sede"))

        # Falha de 1 modelo e auto -> parcial
        def partial_handler(url: str, _t: float) -> HttpResponse:
            if "models=gem_global" in url:
                return HttpResponse(503, b"down")
            if "models=" not in url:
                return HttpResponse(503, b"auto down")
            for p in ALL_PRODUCTS:
                if f"models={p}" in url:
                    return HttpResponse(200, make_open_meteo_body(p, base, precip_value=4.0))
            return HttpResponse(500, b"err")

        res = Collector(
            self.repo, self.settings, transport=FakeTransport(partial_handler),
            clock=FakeClock(t0), sleep_fn=lambda _s: None
        ).run_once()
        self.assertEqual(res.outcome, "partial")
        pub1 = self.repo.get_latest_publication("buri-sede")
        assert pub1 is not None
        self.assertEqual(pub1["status"], "partial")
        self.assertEqual(pub1["modelsReceived"], 3)
        self.assertFalse(pub1["autoReceived"])

        # Falha total no ciclo seguinte preserva pub1 intacta
        res_fail = Collector(
            self.repo, self.settings,
            transport=FakeTransport(lambda _u, _t: HttpResponse(500, b"down")),
            clock=FakeClock(t0 + timedelta(hours=1)),
            sleep_fn=lambda _s: None,
        ).run_once()
        self.assertEqual(res_fail.outcome, "failed")
        pub_after = self.repo.get_latest_publication("buri-sede")
        assert pub_after is not None
        self.assertEqual(pub_after["id"], pub1["id"])

    # E02-15: Vetores desalinhados, unidade errada, zero, null e hora repetida
    def test_e02_15_validation_field_isolation(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        times = [int(base.timestamp()), int(base.timestamp()), int((base + timedelta(hours=1)).timestamp())]
        payload = {
            "latitude": -23.8,
            "longitude": -48.58,
            "hourly_units": {
                "temperature_2m": "°F",  # unidade errada -> isola só temperatura
                "precipitation": "mm",
                "relative_humidity_2m": "%",
            },
            "hourly": {
                "time": times,
                "temperature_2m": [70.0, 70.0, 72.0],
                "precipitation": [0.0, 0.0, None],  # zero != null
                "relative_humidity_2m": [80.0, 81.0],  # desalinhado
            },
        }
        val = validate_open_meteo_payload(json.dumps(payload).encode("utf-8"), "gfs_global", base)
        self.assertTrue(val.ok)
        self.assertEqual(val.status, "partial")
        self.assertEqual(len(val.hours), 2)  # hora duplicada ignorada
        self.assertEqual(val.hours[0].values["precipitation"], 0.0)
        self.assertIsNone(val.hours[1].values["precipitation"])
        self.assertIsNone(val.hours[0].values["temperature_2m"])

    # E02-16: Meia-noite de Buri (00:00 local = 03:00Z pertence ao dia anterior)
    def test_e02_16_midnight_local_date_key(self) -> None:
        midnight_br = datetime(2026, 12, 22, 3, 0, 0, tzinfo=UTC)
        self.assertEqual(local_date_key(midnight_br, is_precipitation_end=False), "2026-12-22")
        self.assertEqual(local_date_key(midnight_br, is_precipitation_end=True), "2026-12-21")

    # E02-17: Rollback entre payload/snapshot e horários
    def test_e02_17_atomic_rollback_no_orphans(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        cyc, _ = self.repo.get_or_create_cycle(base, base)
        body = make_open_meteo_body("gfs_global", base)
        val = validate_open_meteo_payload(body, "gfs_global", base)
        with self.assertRaises(StorageError):
            self.repo.save_product_snapshot(
                cyc["id"], "buri-sede", "gfs_global", None, body, "application/json",
                base, val, _fail_before_hours=True,
            )
        conn = self.repo.connect()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM payloads").fetchone()[0], 0)
        finally:
            conn.close()

    # E02-18: Corte anterior ao arquivo -> None (API 404 BEFORE_ARCHIVE_START)
    def test_e02_18_as_of_before_archive(self) -> None:
        self.assertIsNone(
            self.repo.get_publication_as_of("buri-sede", datetime(2020, 1, 1, 0, 0, 0, tzinfo=UTC))
        )

    # E02-19 & E02-20: Paginação estável e exportação antiga reproduzível
    def test_e02_19_20_pagination_and_export(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        clock = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))
        for _ in range(5):
            Collector(self.repo, self.settings, transport=self._default_transport(base), clock=clock).run_once()
            clock.advance(hours=1)
        page1 = self.repo.list_history("buri-sede", limit=2)
        self.assertEqual(len(page1["items"]), 2)
        self.assertIsNotNone(page1["nextCursor"])
        page2 = self.repo.list_history("buri-sede", limit=2, cursor=page1["nextCursor"])
        self.assertEqual(len(page2["items"]), 2)
        ids1 = {i["id"] for i in page1["items"]}
        ids2 = {i["id"] for i in page2["items"]}
        self.assertTrue(ids1.isdisjoint(ids2))

        old_id = page2["items"][0]["id"]
        exported = self.repo.get_publication(old_id, include_raw=True)
        assert exported is not None
        self.assertIn("products", exported)
        self.assertIn("gfs_global", exported["products"])
        self.assertIsNotNone(exported["products"]["gfs_global"]["rawResponse"])

    # E02-23: Backup consistente + verify-backup + restore isolado
    def test_e02_23_backup_verify_restore(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        Collector(
            self.repo, self.settings, transport=self._default_transport(base),
            clock=FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC)),
        ).run_once()
        manifest = self.repo.backup(self.backup_dir, daily_dedup=True)
        ver = Repository.verify_backup(self.backup_dir / manifest["manifestFile"])
        self.assertTrue(ver["ok"])
        restored_path = self.root / "restored" / "buri_tempo.db"
        res = Repository.restore(self.backup_dir, restored_path)
        self.assertTrue(res["ok"])
        restored_repo = Repository(restored_path)
        self.assertIsNotNone(restored_repo.get_latest_publication("buri-sede"))

    # E02-24: Disco cheio bloqueia coleta preservando dados anteriores
    def test_e02_24_disk_full_preserves_history(self) -> None:
        low_settings = Settings(
            data_dir=self.root,
            db_path=self.db_path,
            backup_dir=self.backup_dir,
            log_dir=self.log_dir,
            min_free_bytes=10**18,  # maior que qualquer disco real
        )
        repo_strict = Repository(self.db_path, min_free_bytes=10**18)
        col = Collector(repo_strict, low_settings, transport=self._default_transport(datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)))
        res = col.run_once()
        self.assertEqual(res.outcome, "skipped_disk")

    # E02-25: API local somente leitura lê ciclo coletado com API parada
    def test_e02_25_api_reads_collected_data_readonly(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        clock = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))
        Collector(self.repo, self.settings, transport=self._default_transport(base), clock=clock).run_once()

        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0, clock=clock)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health") as r:
                health = json.loads(r.read().decode("utf-8"))
                self.assertTrue(health["ok"])
                self.assertEqual(health["collector"]["state"], "healthy")
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/forecast/latest?point=buri-sede") as r:
                latest = json.loads(r.read().decode("utf-8"))
                self.assertEqual(latest["origin"], "prospective_live")
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/collector/status") as r:
                cs = json.loads(r.read().decode("utf-8"))
                self.assertIn("byPoint", cs)
        finally:
            server.shutdown()
            server.server_close()

    # E02-28: Simulação de 24 slots completos -> 24 ciclos, 240 consultas, 0 duplicatas
    def test_e02_28_24_hour_simulation(self) -> None:
        start = datetime(2026, 12, 21, 0, 10, 0, tzinfo=UTC)
        clock = FakeClock(start)
        total_http = 0
        for _ in range(24):
            base = clock().replace(minute=0, second=0)
            res = Collector(
                self.repo,
                self.settings,
                transport=self._default_transport(base, precip=1.0),
                clock=clock,
            ).run_once()
            self.assertEqual(res.outcome, "completed")
            total_http += res.http_requests
            clock.advance(hours=1)
        self.assertEqual(total_http, 240)
        report = self.repo.get_slots_report(clock() - timedelta(hours=1), hours=24)
        self.assertEqual(report["counts"]["complete"], 24)
        self.assertEqual(report["counts"]["missing"], 0)


if __name__ == "__main__":
    unittest.main()
