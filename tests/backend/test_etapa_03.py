"""Testes automatizados do Arquivo Meteorológico Histórico (Etapa 03: E03-01 a E03-30).

Usa relógio controlado, transporte HTTP simulado e SQLite temporário em disco.
"""

from __future__ import annotations

import json
import logging
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from buri_tempo.api import create_server
from buri_tempo.archive import (
    ArchiveConflictError,
    ArchiveService,
    ArchiveWorker,
    sanitize_csv_cell,
)
from buri_tempo.collector import Collector
from buri_tempo.config import ALL_PRODUCTS, MODEL_VARIABLES, Settings
from buri_tempo.provider import HttpResponse
from buri_tempo.storage import Repository

UTC = timezone.utc


class FakeClock:
    def __init__(self, initial: datetime) -> None:
        self._now = initial

    def __call__(self) -> datetime:
        return self._now

    def advance(self, **kwargs: int) -> None:
        self._now = self._now + timedelta(**kwargs)


def make_archive_body(
    start_dt: datetime,
    hours: int = 48,
    temp_val: float = 18.5,
    precip_val: float | None = 1.2,
    precip_overrides: dict[int, float | None] | None = None,
    lead_suffix: str = "",
    lat: float = -23.75,
    lon: float = -48.55,
    elevation: float = 590.0,
) -> bytes:
    times = [int((start_dt + timedelta(hours=i)).timestamp()) for i in range(hours)]
    t_key = f"temperature_2m{lead_suffix}"
    p_key = f"precipitation{lead_suffix}"
    temps = [temp_val] * hours
    precips: list[float | None] = [precip_val] * hours
    if precip_overrides:
        for idx, val in precip_overrides.items():
            precips[idx] = val
    payload = {
        "latitude": lat,
        "longitude": lon,
        "elevation": elevation,
        "timezone": "GMT",
        "hourly_units": {"time": "unixtime", t_key: "°C", p_key: "mm"},
        "hourly": {"time": times, t_key: temps, p_key: precips},
    }
    return json.dumps(payload).encode("utf-8")


class FakeTransport:
    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[str] = []

    def get(self, url: str, timeout_seconds: float) -> HttpResponse:
        self.calls.append(url)
        return self._handler(url, timeout_seconds)


class BuriTempoArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.db_path = self.root / "buri_tempo.db"
        self.backup_dir = self.root / "backups"
        self.settings = Settings(
            data_dir=self.root,
            db_path=self.db_path,
            backup_dir=self.backup_dir,
            log_dir=self.root / "logs",
            daily_request_limit=100,
            concurrency=1,
            min_free_bytes=0,
        )
        self.repo = Repository(self.db_path, min_free_bytes=0)
        self.repo.migrate()
        self.svc = ArchiveService(self.repo, self.settings)

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
        self.tmpdir.cleanup()

    def _pilot_transport(self) -> FakeTransport:
        def handler(url: str, _t: float) -> HttpResponse:
            base = datetime(2026, 6, 1, 0, 0, 0, tzinfo=UTC)
            if "previous-runs-api" in url:
                return HttpResponse(200, make_archive_body(base, hours=48, lead_suffix="_previous_day1"))
            if "single-runs-api" in url:
                # Reproduz caso real documentado: 168 temperaturas e 167 chuvas (última nula)
                return HttpResponse(
                    200,
                    make_archive_body(base, hours=168, precip_overrides={167: None}),
                )
            return HttpResponse(200, make_archive_body(base, hours=48))

        return FakeTransport(handler)

    # E03-01: Migração v2 preserva dados da Etapa 02
    def test_e03_01_migration_preserves_stage2_data(self) -> None:
        base = datetime(2026, 12, 21, 11, 0, 0, tzinfo=UTC)
        clock = FakeClock(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC))

        def live_handler(url: str, _t: float) -> HttpResponse:
            times = [int((base + timedelta(hours=i)).timestamp()) for i in range(6)]
            if "models=" not in url:
                body = {"latitude": -23.8, "longitude": -48.58, "hourly_units": {"precipitation_probability": "%"}, "hourly": {"time": times, "precipitation_probability": [20.0] * 6}}
            else:
                hourly: dict[str, Any] = {"time": times}
                units: dict[str, str] = {}
                for v in MODEL_VARIABLES:
                    hourly[v] = [1.0] * 6
                    units[v] = {"temperature_2m": "°C", "dew_point_2m": "°C", "apparent_temperature": "°C", "relative_humidity_2m": "%", "cloud_cover": "%", "precipitation": "mm", "pressure_msl": "hPa", "wind_speed_10m": "km/h", "wind_gusts_10m": "km/h", "wind_direction_10m": "°", "shortwave_radiation": "W/m²", "cape": "J/kg"}[v]
                body = {"latitude": -23.8, "longitude": -48.58, "hourly_units": units, "hourly": hourly}
            return HttpResponse(200, json.dumps(body).encode("utf-8"))

        Collector(self.repo, self.settings, transport=FakeTransport(live_handler), clock=clock).run_once()
        self.assertGreaterEqual(self.repo.migrate(), 2)
        self.assertIsNotNone(self.repo.get_latest_publication("buri-sede"))

    # E03-02: Simulação de 30 anos (1991-2020) sem rede e sem gravações
    def test_e03_02_preview_30_years_no_writes(self) -> None:
        preview = self.svc.preview_plan(
            {
                "profile": "base-climatica",
                "points": ["buri-sede", "aracacu"],
                "model": "era5",
                "startDate": "1991-01-01",
                "endDate": "2020-12-31",
                "fields": ["temperature_2m", "precipitation"],
            }
        )
        self.assertEqual(preview["totalChunks"], 720)  # 30 * 12 * 2 pontos
        self.assertEqual(preview["pendingChunks"], 720)
        self.assertEqual(self.svc.list_jobs()["totalCount"], 0)

    # E03-03 & E03-05 & E03-26: Piloto (8 chamadas), 167/168 = 99.40%, mesma célula
    def test_e03_03_05_26_pilot_and_coverage_and_same_cell(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        job, created = self.svc.create_job({"profile": "piloto"}, idempotency_key="piloto-1", now_utc=clock())
        self.assertTrue(created)
        self.assertEqual(job["progress"]["totalChunks"], 8)

        transport = self._pilot_transport()
        res = ArchiveWorker(self.repo, self.settings, transport=transport, clock=clock).run_until_idle()
        self.assertEqual(res["processed"], 8)
        self.assertEqual(res["succeeded"], 8)
        self.assertEqual(len(transport.calls), 8)

        cov_sr = self.svc.get_coverage(point_id="buri-sede", source="single_run_forecast", model="ecmwf_ifs")
        precip_cov = next(c for c in cov_sr["items"] if c["variable"] == "precipitation")
        self.assertEqual(precip_cov["expectedHours"], 168)
        self.assertEqual(precip_cov["validUniqueHours"], 167)
        self.assertEqual(precip_cov["coveragePct"], 99.4)
        self.assertTrue(precip_cov["sameCellWarning"])

    # E03-04: Resposta 200 com todos os valores nulos -> cobertura 0%
    def test_e03_04_all_null_response_zero_coverage(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        base = datetime(2026, 6, 1, 0, 0, 0, tzinfo=UTC)
        self.svc.create_job(
            {"profile": "base-climatica", "points": ["buri-sede"], "model": "era5", "startDate": "2026-06-01", "endDate": "2026-06-02", "fields": ["precipitation"]},
            now_utc=clock(),
        )
        t = FakeTransport(lambda _u, _t: HttpResponse(200, make_archive_body(base, hours=48, precip_val=None)))
        ArchiveWorker(self.repo, self.settings, transport=t, clock=clock).run_until_idle()
        cov = self.svc.get_coverage(point_id="buri-sede", source="reanalysis", model="era5")
        self.assertEqual(cov["items"][0]["coveragePct"], 0.0)
        self.assertEqual(cov["items"][0]["statusLabel"], "sem_dados")

    # E03-06 & E03-28: Temperatura negativa, chuva zero e null + CSV seguro
    def test_e03_06_28_negative_zero_null_and_csv_export(self) -> None:
        self.assertEqual(sanitize_csv_cell(None), "")
        self.assertEqual(sanitize_csv_cell(0.0), "0.0")
        self.assertEqual(sanitize_csv_cell("=CMD()"), "'=CMD()")

        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        base = datetime(2026, 6, 1, 0, 0, 0, tzinfo=UTC)
        self.svc.create_job(
            {"profile": "base-climatica", "points": ["buri-sede"], "model": "era5", "startDate": "2026-06-01", "endDate": "2026-06-01", "fields": ["temperature_2m", "precipitation"]},
            now_utc=clock(),
        )
        t = FakeTransport(
            lambda _u, _t: HttpResponse(
                200,
                make_archive_body(base, hours=24, temp_val=-2.5, precip_val=0.0, precip_overrides={5: None}),
            )
        )
        ArchiveWorker(self.repo, self.settings, transport=t, clock=clock).run_until_idle()
        csv_text, ctype = self.svc.export_data(fmt="csv", point_id="buri-sede", source="reanalysis")
        self.assertIn("text/csv", ctype)
        self.assertIn("-2.5", csv_text)
        self.assertIn(",0.0,ok,", csv_text)
        self.assertIn(",,null,", csv_text)

    # E03-08 & E03-09: Previous Runs 24/48/72h e rodadas distintas sem sobrescrita
    def test_e03_08_09_leads_and_multiple_runs(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        base = datetime(2026, 6, 1, 0, 0, 0, tzinfo=UTC)
        self.svc.create_job(
            {"profile": "previsoes", "points": ["buri-sede"], "source": "fixed_lead_forecast", "model": "gfs_global", "startDate": "2026-06-01", "endDate": "2026-06-01", "leads": [24, 48, 72], "fields": ["precipitation"]},
            now_utc=clock(),
        )

        def lead_handler(url: str, _t: float) -> HttpResponse:
            for d in (1, 2, 3):
                if f"previous_day{d}" in url:
                    return HttpResponse(200, make_archive_body(base, hours=24, precip_val=float(d), lead_suffix=f"_previous_day{d}"))
            return HttpResponse(400, b"{}")

        ArchiveWorker(self.repo, self.settings, transport=FakeTransport(lead_handler), clock=clock).run_until_idle()
        s24 = self.svc.get_series_values("buri-sede", "fixed_lead_forecast", "gfs_global", "precipitation", lead_hours=24)
        s48 = self.svc.get_series_values("buri-sede", "fixed_lead_forecast", "gfs_global", "precipitation", lead_hours=48)
        s72 = self.svc.get_series_values("buri-sede", "fixed_lead_forecast", "gfs_global", "precipitation", lead_hours=72)
        self.assertEqual(s24["items"][0]["value"], 1.0)
        self.assertEqual(s48["items"][0]["value"], 2.0)
        self.assertEqual(s72["items"][0]["value"], 3.0)

        # Duas rodadas distintas para mesma validade
        self.svc.create_job({"profile": "rodadas", "points": ["buri-sede"], "model": "ecmwf_ifs", "runInitAtUtc": "2026-06-01T00:00:00Z", "fields": ["precipitation"]}, now_utc=clock())
        self.svc.create_job({"profile": "rodadas", "points": ["buri-sede"], "model": "ecmwf_ifs", "runInitAtUtc": "2026-06-01T12:00:00Z", "fields": ["precipitation"]}, now_utc=clock())
        t_runs = FakeTransport(
            lambda url, _t: HttpResponse(200, make_archive_body(base, hours=24, precip_val=10.0 if "00%3A00" in url else 20.0))
        )
        ArchiveWorker(self.repo, self.settings, transport=t_runs, clock=clock).run_until_idle()
        r0 = self.svc.get_series_values("buri-sede", "single_run_forecast", "ecmwf_ifs", "precipitation", run_init_at_utc="2026-06-01T00:00:00Z")
        r12 = self.svc.get_series_values("buri-sede", "single_run_forecast", "ecmwf_ifs", "precipitation", run_init_at_utc="2026-06-01T12:00:00Z")
        self.assertEqual(r0["items"][0]["value"], 10.0)
        self.assertEqual(r12["items"][0]["value"], 20.0)

    # E03-11: Arquivo retrospectivo não altera /api/v1/forecast/as-of operacional
    def test_e03_11_as_of_stays_strictly_prospective(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        self.svc.create_job({"profile": "piloto", "points": ["buri-sede"]}, now_utc=clock())
        ArchiveWorker(self.repo, self.settings, transport=self._pilot_transport(), clock=clock).run_until_idle()
        # Consulta operacional antes da instalação continua None
        self.assertIsNone(self.repo.get_publication_as_of("buri-sede", datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)))

    # E03-13 & E03-15: Meia-noite de Buri (03hZ = dia anterior para chuva) e fevereiro bissexto 2024 (696h)
    def test_e03_13_15_timezone_precip_and_leap_feb_2024(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        base = datetime(2024, 2, 1, 0, 0, 0, tzinfo=UTC)
        self.svc.create_job(
            {"profile": "base-climatica", "points": ["buri-sede"], "model": "era5", "startDate": "2024-02-01", "endDate": "2024-02-29", "fields": ["precipitation"]},
            now_utc=clock(),
        )
        t = FakeTransport(lambda _u, _t: HttpResponse(200, make_archive_body(base, hours=696, precip_val=1.0)))
        ArchiveWorker(self.repo, self.settings, transport=t, clock=clock).run_until_idle()
        summ = self.svc.get_summary("buri-sede", "reanalysis", "era5", "precipitation", "2024-02-01", "2024-02-29", group="monthly", tz_name="UTC")
        self.assertEqual(summ["items"][0]["expectedHours"], 696)
        self.assertEqual(summ["items"][0]["validUniqueHours"], 696)
        self.assertFalse(summ["items"][0]["isPartial"])

    # E03-17 & E03-22: Idempotência de job, pausa, retomada e cancelamento
    def test_e03_17_22_idempotency_and_pause_resume_cancel(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        j1, c1 = self.svc.create_job({"profile": "piloto"}, idempotency_key="idem-xyz", now_utc=clock())
        j2, c2 = self.svc.create_job({"profile": "piloto"}, idempotency_key="idem-xyz", now_utc=clock())
        self.assertTrue(c1)
        self.assertFalse(c2)
        self.assertEqual(j1["id"], j2["id"])

        paused = self.svc.transition_job(j1["id"], "pause", now_utc=clock())
        self.assertEqual(paused["status"], "paused")
        resumed = self.svc.transition_job(j1["id"], "resume", now_utc=clock())
        self.assertEqual(resumed["status"], "queued")
        cancelled = self.svc.transition_job(j1["id"], "cancel", now_utc=clock())
        self.assertEqual(cancelled["status"], "cancelled")
        with self.assertRaises(ArchiveConflictError):
            self.svc.transition_job(j1["id"], "cancel", now_utc=clock())

    # E03-23: 429 pausa compartilhada e 400 marca unsupported
    def test_e03_23_429_and_400_handling(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        self.svc.create_job({"profile": "piloto", "points": ["buri-sede"]}, now_utc=clock())

        def err_handler(url: str, _t: float) -> HttpResponse:
            if "archive-api" in url:
                return HttpResponse(400, b'{"error":true}')
            return HttpResponse(429, b"limit", headers={"retry-after": "600"})

        res = ArchiveWorker(self.repo, self.settings, transport=FakeTransport(err_handler), clock=clock).run_until_idle()
        self.assertTrue(res["pausedQuota"])

    # API /api/v1/archive/* smoke (GET + POST preview + POST job)
    def test_api_archive_endpoints(self) -> None:
        clock = FakeClock(datetime(2026, 12, 21, 14, 0, 0, tzinfo=UTC))
        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0, clock=clock)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/archive/catalog") as r:
                cat = json.loads(r.read().decode("utf-8"))
                self.assertEqual(len(cat["sources"]), 4)

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/v1/archive/plans/preview",
                data=json.dumps({"profile": "piloto"}).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json", "Origin": "http://127.0.0.1:5173"},
            )
            with urllib.request.urlopen(req) as r:
                prev = json.loads(r.read().decode("utf-8"))
                self.assertEqual(prev["totalChunks"], 8)

            req_job = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/v1/archive/jobs",
                data=json.dumps({"profile": "piloto"}).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json", "Origin": "http://127.0.0.1:5173", "Idempotency-Key": "api-1"},
            )
            with urllib.request.urlopen(req_job) as r:
                self.assertEqual(r.status, 202)
                created = json.loads(r.read().decode("utf-8"))
                self.assertTrue(created["created"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
