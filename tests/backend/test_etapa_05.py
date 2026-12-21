"""Testes automatizados de Avaliação da Precisão das Previsões (Etapa 05)."""

from __future__ import annotations

import json
import logging
import math
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from buri_tempo.api import create_server
from buri_tempo.collector import Collector
from buri_tempo.config import MODEL_VARIABLES, Settings
from buri_tempo.provider import HttpResponse
from buri_tempo.stations import StationService
from buri_tempo.storage import Repository
from buri_tempo.verification import (
    VerificationService,
    VerificationValidationError,
    compute_metrics_from_pairs,
)

UTC = timezone.utc


class FakeClock:
    def __init__(self, initial: datetime) -> None:
        self._now = initial

    def __call__(self) -> datetime:
        return self._now


def _make_live_body(base: datetime, precip: float) -> bytes:
    times = [int((base + timedelta(hours=i)).timestamp()) for i in range(6)]
    hourly: dict[str, Any] = {"time": times}
    units: dict[str, str] = {}
    unit_map = {
        "temperature_2m": "°C", "dew_point_2m": "°C", "apparent_temperature": "°C",
        "relative_humidity_2m": "%", "cloud_cover": "%", "precipitation": "mm",
        "pressure_msl": "hPa", "wind_speed_10m": "km/h", "wind_gusts_10m": "km/h",
        "wind_direction_10m": "°", "shortwave_radiation": "W/m²", "cape": "J/kg",
    }
    for v in MODEL_VARIABLES:
        hourly[v] = [precip if v == "precipitation" else 10.0] * 6
        units[v] = unit_map[v]
    return json.dumps({"latitude": -23.8, "longitude": -48.58, "hourly_units": units, "hourly": hourly}).encode("utf-8")


class BuriTempoVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.db_path = self.root / "buri_tempo.db"
        self.settings = Settings(
            data_dir=self.root,
            db_path=self.db_path,
            backup_dir=self.root / "backups",
            log_dir=self.root / "logs",
            min_free_bytes=0,
            concurrency=1,
        )
        self.repo = Repository(self.db_path, min_free_bytes=0)
        self.repo.migrate()
        self.st_svc = StationService(self.repo)
        self.v_svc = VerificationService(self.repo)

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
        self.tmpdir.cleanup()

    def test_exact_metrics_hand_calculated(self) -> None:
        # Erros (prev - obs): +1, -1, +2, 0 -> bias=+0.5, MAE=1.0, RMSE=sqrt(6/4)=1.2247
        pairs = [
            {"forecastValue": 2.0, "observedValue": 1.0},  # H (+1)
            {"forecastValue": 0.0, "observedValue": 1.0},  # M (-1)
            {"forecastValue": 2.0, "observedValue": 0.0},  # F (+2)
            {"forecastValue": 0.0, "observedValue": 0.0},  # C (0)
        ]
        m = compute_metrics_from_pairs(pairs, variable="precipitation", threshold_mm=0.1, min_sample_size=4)
        self.assertEqual(m["status"], "ok")
        self.assertEqual(m["mae"], 1.0)
        self.assertAlmostEqual(m["rmse"], round(math.sqrt(1.5), 4))
        self.assertEqual(m["bias"], 0.5)
        self.assertEqual((m["hits"], m["falseAlarms"], m["misses"], m["correctNegatives"]), (1, 1, 1, 1))
        self.assertEqual(m["pod"], 0.5)
        self.assertEqual(m["far"], 0.5)
        self.assertAlmostEqual(m["csi"], round(1 / 3, 4))

    def test_brier_scale_0_to_1(self) -> None:
        # Probabilidades em % (80% vs obs=1 -> 0.04; 20% vs obs=0 -> 0.04; 1% vs obs=0 -> 0.0001)
        pairs = [
            {"forecastValue": 80.0, "observedValue": 2.0},
            {"forecastValue": 20.0, "observedValue": 0.0},
        ]
        m = compute_metrics_from_pairs(pairs, variable="precipitation_probability", threshold_mm=0.1, min_sample_size=2)
        self.assertEqual(m["brier"], 0.04)

        # Caso crítico: fv == 1.0 em '%' representa 1% (0.01), NÃO 100% (1.0)!
        pair_1pct = [{"forecastValue": 1.0, "observedValue": 0.0}]
        m1 = compute_metrics_from_pairs(
            pair_1pct, variable="precipitation_probability", threshold_mm=0.1, min_sample_size=1, probability_unit="%"
        )
        self.assertEqual(m1["brier"], 0.0001)

    def test_rejects_reanalysis_as_forecast(self) -> None:
        with self.assertRaises(VerificationValidationError):
            self.v_svc.create_run({"pointId": "buri-sede", "source": "reanalysis"})

    def test_as_of_cutoff_invalid_rejected_and_insufficient_sample_ranking(self) -> None:
        # Coleta previsão às 10:10 UTC (para 11:00..16:00Z, precip = 2.0 mm)
        base = datetime(2026, 6, 1, 11, 0, 0, tzinfo=UTC)

        def live_handler(url: str, _t: float) -> HttpResponse:
            if "models=" not in url:
                times = [int((base + timedelta(hours=i)).timestamp()) for i in range(6)]
                return HttpResponse(200, json.dumps({"latitude": -23.8, "longitude": -48.58, "hourly_units": {"precipitation_probability": "%"}, "hourly": {"time": times, "precipitation_probability": [50.0] * 6}}).encode("utf-8"))
            return HttpResponse(200, _make_live_body(base, precip=2.0))

        Collector(self.repo, self.settings, transport=type("T", (), {"get": lambda _s, u, timeout_seconds=25.0: live_handler(u, timeout_seconds)})(), clock=FakeClock(datetime(2026, 6, 1, 10, 10, 0, tzinfo=UTC))).run_once()

        # Importa observações (2 válidas, 1 inválida, 1 ausente)
        csv_obs = (
            "data_hora;valor;unidade\n"
            "2026-06-01T12:00:00Z;1,0;mm\n"
            "2026-06-01T13:00:00Z;3,0;mm\n"
            "2026-06-01T14:00:00Z;-5,0;mm\n"
            "2026-06-01T15:00:00Z;;mm\n"
        )
        self.st_svc.run_import({"contentText": csv_obs, "stationId": "sp-aguas-e5-051"})

        # Corte ANTES da coleta (09:00Z) -> zero pares (anti-vazamento)
        run_before = self.v_svc.create_run({
            "pointId": "buri-sede",
            "source": "prospective_live",
            "stationId": "sp-aguas-e5-051",
            "variable": "precipitation",
            "cutoffUtc": "2026-06-01T09:00:00Z",
            "minSampleSize": 5,
        })
        self.assertEqual(run_before["pairCount"], 0)
        self.assertEqual(run_before["status"], "amostra_insuficiente")

        # Corte DEPOIS da coleta (11:00Z) -> 2 pares válidos × 4 modelos = 8 pares (invalid/missing ignorados)
        run_after = self.v_svc.create_run({
            "pointId": "buri-sede",
            "source": "prospective_live",
            "stationId": "sp-aguas-e5-051",
            "variable": "precipitation",
            "cutoffUtc": "2026-06-01T11:00:00Z",
            "minSampleSize": 20,
        })
        self.assertEqual(run_after["pairCount"], 8)
        self.assertEqual(run_after["status"], "amostra_insuficiente")

        # Ranking bloqueado quando amostra insuficiente
        rank = self.v_svc.get_ranking(run_after["id"])
        self.assertFalse(rank["rankingAllowed"])
        self.assertEqual(rank["items"], [])

        # Exportação CSV e JSON
        csv_out, ctype = self.v_svc.export_run(run_after["id"], fmt="csv")
        self.assertIn("text/csv", ctype)
        self.assertIn("gfs_global", csv_out)
        json_out, jtype = self.v_svc.export_run(run_after["id"], fmt="json")
        self.assertIn("application/json", jtype)
        self.assertEqual(json.loads(json_out)["run"]["id"], run_after["id"])

        # Smoke HTTP
        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/verification/runs") as r:
                self.assertEqual(json.loads(r.read().decode("utf-8"))["totalCount"], 2)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/verification/metrics?run_id={run_after['id']}") as r:
                self.assertEqual(len(json.loads(r.read().decode("utf-8"))["items"]), 4)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
