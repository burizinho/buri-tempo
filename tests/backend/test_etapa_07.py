"""Testes automatizados de Radar, Satélite e Nowcasting (Etapa 07)."""

from __future__ import annotations

import json
import logging
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from buri_tempo.api import create_server
from buri_tempo.config import Settings
from buri_tempo.remote import (
    RemoteService,
    compute_fss,
    compute_grid_scores,
    estimate_translation_shift,
    shift_grid_no_wrap,
    vector_to_bearing_deg,
)
from buri_tempo.storage import Repository

UTC = timezone.utc


class BuriTempoRemoteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.db_path = self.root / "buri_tempo.db"
        self.settings = Settings(data_dir=self.root, db_path=self.db_path, backup_dir=self.root / "bkp", log_dir=self.root / "logs", min_free_bytes=0)
        self.repo = Repository(self.db_path, min_free_bytes=0)
        self.repo.migrate()
        self.svc = RemoteService(self.repo)

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
        self.tmpdir.cleanup()

    def test_sources_and_empty_status(self) -> None:
        srcs = {s["id"] for s in self.svc.get_sources()["items"]}
        self.assertEqual(srcs, {"ipmet-unesp", "inpe-cptec", "noaa-goes19"})
        st = self.svc.get_status("buri-sede")
        self.assertEqual(st["state"], "sem_cobertura")

    def test_shift_no_wrap_and_bearing_to(self) -> None:
        grid = [[10.0, 20.0], [30.0, 40.0]]
        shifted = shift_grid_no_wrap(grid, dx=1, dy=0)
        # Sem borda periódica: coluna 0 vira None, coluna 1 recebe coluna 0
        self.assertIsNone(shifted[0][0])
        self.assertEqual(shifted[0][1], 10.0)
        # Direção PARA ONDE o eco vai: +x = Leste (90°), -y = Norte (0°)
        self.assertEqual(vector_to_bearing_deg(1, 0), 90.0)
        self.assertEqual(vector_to_bearing_deg(0, -1), 0.0)

    def test_translation_fss_csi_and_no_ir_as_rain(self) -> None:
        g1 = [[0.0, 0.0, 0.0, 0.0], [0.0, 35.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]
        g2 = [[0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 35.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]
        g3 = [[0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 35.0], [0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]

        self.assertEqual(estimate_translation_shift(g1, g2), (1, 0))
        self.assertEqual(compute_fss(g2, g2, threshold=20.0), 1.0)
        sc = compute_grid_scores(g2, g2, threshold=20.0)
        self.assertEqual(sc["csi"], 1.0)

        self.svc.store_frame("ipmet-unesp", "reflectivity_dbz", "2026-12-21T12:00:00Z", "2026-12-21T12:01:00Z", "dBZ", g1)
        self.svc.store_frame("ipmet-unesp", "reflectivity_dbz", "2026-12-21T12:15:00Z", "2026-12-21T12:16:00Z", "dBZ", g2)
        self.svc.store_frame("ipmet-unesp", "reflectivity_dbz", "2026-12-21T12:30:00Z", "2026-12-21T12:31:00Z", "dBZ", g3)

        ver = self.svc.get_verification("buri-sede", method="translation")
        self.assertEqual(ver["state"], "ok")
        self.assertEqual(ver["csi"], 1.0)

        # Quadro IR nunca reporta signalDetected como chuva no solo
        ir_id = self.svc.store_frame("noaa-goes19", "ABI-L2-CMIPF-C13-IR", "2026-12-21T13:00:00Z", "2026-12-21T13:01:00Z", "K", [[220.0, 225.0], [230.0, 210.0]])
        nc_ir = self.svc.get_nowcasts("buri-sede", method="persistence", decision_utc=datetime(2026, 12, 21, 13, 5, tzinfo=UTC))
        self.assertFalse(any(h["signalDetected"] for h in nc_ir["horizons"]))
        smp = self.svc.get_sample(ir_id, "buri-sede")
        self.assertIn("infravermelho", smp["note"].lower())

        # Causalidade: corte antes da disponibilidade não vê o quadro IR
        st_old = self.svc.get_status("buri-sede", now_utc=datetime(2026, 12, 21, 11, 0, tzinfo=UTC))
        self.assertEqual(st_old["state"], "sem_cobertura")

    def test_api_remote_smoke(self) -> None:
        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            for ep in ("sources", "status?point=buri-sede", "frames", "timeline", "nowcasts", "arrival", "verification"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/remote/{ep}") as r:
                    self.assertEqual(r.status, 200)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
