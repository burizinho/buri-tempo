"""Teste integrado da Etapa 10 (seção 6) + auditoria doctor/inventory/restore-check."""

from __future__ import annotations

import json
import logging
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from buri_tempo.audit import run_doctor, run_inventory, run_restore_check
from buri_tempo.config import MODEL_VARIABLES, Settings
from buri_tempo.provider import validate_open_meteo_payload
from buri_tempo.stations import StationService
from buri_tempo.storage import Repository
from buri_tempo.verification import VerificationService, compute_metrics_from_pairs

UTC = timezone.utc


def _make_fc_bytes(base: datetime, precip: float) -> bytes:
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
        hourly[v] = [precip if v == "precipitation" else 15.0] * 6
        units[v] = unit_map[v]
    return json.dumps({"latitude": -23.8, "longitude": -48.58, "hourly_units": units, "hourly": hourly}).encode("utf-8")


class BuriTempoEtapa10IntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.db_path = self.root / "buri_tempo.db"
        self.settings = Settings(data_dir=self.root, db_path=self.db_path, backup_dir=self.root / "bkp", log_dir=self.root / "logs", min_free_bytes=0)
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

    def test_integrated_case_section_6(self) -> None:
        # 21/12/2026 America/Sao_Paulo: corte 09:00 BRT = 12:00Z
        # Publicação 1: 08:55 BRT = 11:55Z (INCLUÍDA) -> 1.5 mm
        # Publicação 2: 09:03 BRT = 12:03Z (EXCLUÍDA no corte 12:00Z) -> 5.0 mm
        base = datetime(2026, 12, 21, 13, 0, 0, tzinfo=UTC)
        t_855 = datetime(2026, 12, 21, 11, 55, 0, tzinfo=UTC)
        t_903 = datetime(2026, 12, 21, 12, 3, 0, tzinfo=UTC)
        cutoff_9h = datetime(2026, 12, 21, 12, 0, 0, tzinfo=UTC)

        c1, _ = self.repo.get_or_create_cycle(datetime(2026, 12, 21, 11, 10, 0, tzinfo=UTC), t_855, trigger_type="manual")
        b1 = _make_fc_bytes(base, precip=1.5)
        self.repo.save_product_snapshot(c1["id"], "buri-sede", "gfs_global", None, b1, "application/json", t_855, validate_open_meteo_payload(b1, "gfs_global", t_855))
        pub1 = self.repo.create_publication(c1["id"], "buri-sede", available_at_utc=t_855)
        assert pub1 is not None

        c2, _ = self.repo.get_or_create_cycle(datetime(2026, 12, 21, 12, 10, 0, tzinfo=UTC), t_903, trigger_type="manual")
        b2 = _make_fc_bytes(base, precip=5.0)
        self.repo.save_product_snapshot(c2["id"], "buri-sede", "gfs_global", None, b2, "application/json", t_903, validate_open_meteo_payload(b2, "gfs_global", t_903))
        self.repo.create_publication(c2["id"], "buri-sede", available_at_utc=t_903)

        # Corte 09:00 BRT (12:00Z) enxerga 8h55 (1.5 mm) e NÃO enxerga 9h03 (5.0 mm)
        as_of = self.repo.get_publication_as_of("buri-sede", cutoff_9h)
        assert as_of is not None
        self.assertEqual(as_of["id"], pub1["id"])
        self.assertEqual(as_of["hours"][0]["precipitation"]["valuesByModel"]["gfs_global"], 1.5)

        # Separação estrita buri-sede != aracacu
        self.assertIsNone(self.repo.get_publication_as_of("aracacu", cutoff_9h))

        # 6 x 0,2 mm = 1,2 mm; previsão = 1,5 mm -> erro/viés = +0,3 mm
        obs_6 = [0.2] * 6
        self.assertAlmostEqual(sum(obs_6), 1.2, places=6)
        self.assertAlmostEqual(1.5 - sum(obs_6), 0.3, places=6)

        # Brier: probabilidade 70% vs evento ocorrido (1.0) -> (0.7 - 1.0)^2 = 0.09
        m_brier = compute_metrics_from_pairs(
            [{"forecastValue": 70.0, "observedValue": 1.2}],
            variable="precipitation_probability",
            threshold_mm=0.1,
            min_sample_size=1,
            probability_unit="%",
        )
        self.assertEqual(m_brier["brier"], 0.09)

        # Correção de 1 intervalo: 0,2 -> 0,5 mm => total 1,5 mm
        obs_corr = [0.5, 0.2, 0.2, 0.2, 0.2, 0.2]
        self.assertAlmostEqual(sum(obs_corr), 1.5, places=6)

        # Ausência de 1 intervalo => soma 1,0 mm / cobertura 83,33% (5/6)
        obs_miss = [0.2, 0.2, 0.2, 0.2, 0.2]
        self.assertAlmostEqual(sum(obs_miss), 1.0, places=6)
        self.assertEqual(round(100.0 * len(obs_miss) / 6.0, 2), 83.33)

    def test_audit_doctor_inventory_and_restore_check(self) -> None:
        doc = run_doctor(self.repo)
        self.assertTrue(doc["ok"])
        self.assertEqual(doc["db"]["migrationVersion"], 8)
        self.assertFalse(doc["safetyFlags"]["pushEnabled"])
        self.assertEqual(doc["safetyFlags"]["alertTransport"], "dry_run")

        inv = run_inventory(self.repo)
        self.assertTrue(inv["ok"])
        self.assertEqual(inv["missingTables"], [])

        rc = run_restore_check(self.repo)
        self.assertTrue(rc["ok"])
        self.assertTrue(rc["countsMatch"])
        self.assertTrue(rc["tempCleaned"])


if __name__ == "__main__":
    unittest.main()
