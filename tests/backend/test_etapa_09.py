"""Testes automatizados de Tendências Climáticas (Etapa 09)."""

from __future__ import annotations

import logging
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from buri_tempo.api import create_server
from buri_tempo.climate import (
    ClimateService,
    anomaly_percent,
    compute_rps,
    compute_rpss,
    editorial_label_for_terciles,
    normalize_terciles_largest_remainder,
)
from buri_tempo.config import Settings
from buri_tempo.storage import Repository


class BuriTempoClimateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.db_path = self.root / "buri_tempo.db"
        self.settings = Settings(data_dir=self.root, db_path=self.db_path, backup_dir=self.root / "bkp", log_dir=self.root / "logs", min_free_bytes=0)
        self.repo = Repository(self.db_path, min_free_bytes=0)
        self.repo.migrate()
        self.svc = ClimateService(self.repo)

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
        self.tmpdir.cleanup()

    def test_terciles_editorial_anomaly_and_rps(self) -> None:
        t = normalize_terciles_largest_remainder(33.3, 33.3, 33.4)
        self.assertEqual(sum(t), 100)
        self.assertEqual(editorial_label_for_terciles(34, 33, 33), "Sem tendência predominante")
        self.assertEqual(editorial_label_for_terciles(48, 30, 22), "Inclinação: Abaixo da média (48%)")
        self.assertEqual(editorial_label_for_terciles(46, 38, 16), "Sem tendência predominante")

        self.assertIsNone(anomaly_percent(1.5, 22.0, is_temperature=True))
        self.assertIsNone(anomaly_percent(10.0, 0.0, is_temperature=False))
        self.assertEqual(anomaly_percent(20.0, 100.0, is_temperature=False), 20.0)

        rps_perf = compute_rps((1.0, 0.0, 0.0), 0)
        rps_clim = compute_rps((1 / 3, 1 / 3, 1 / 3), 0)
        self.assertEqual(rps_perf, 0.0)
        self.assertEqual(compute_rpss([rps_perf], [rps_clim]), 1.0)
        self.assertIsNone(compute_rpss([0.1], [0.0]))

        b = self.svc.generate_bulletin("buri-sede")
        self.assertEqual(b["category"], "climate_bulletin")

    def test_api_climate_smoke(self) -> None:
        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            for ep in ("sources", "status?point=buri-sede", "outlooks?point=buri-sede&horizon=monthly", "baseline?point=buri-sede", "verification?point=buri-sede", "bulletins?point=buri-sede"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/climate/{ep}") as r:
                    self.assertEqual(r.status, 200)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
