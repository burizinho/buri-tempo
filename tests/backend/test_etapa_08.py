"""Testes automatizados da Central de Avisos e Web Push dry_run (Etapa 08)."""

from __future__ import annotations

import json
import logging
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from buri_tempo.alerts import AlertValidationError, AlertsService, is_in_quiet_hours, mask_endpoint
from buri_tempo.api import create_server
from buri_tempo.config import Settings
from buri_tempo.storage import Repository

UTC = timezone.utc


class BuriTempoAlertsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.db_path = self.root / "buri_tempo.db"
        self.settings = Settings(data_dir=self.root, db_path=self.db_path, backup_dir=self.root / "bkp", log_dir=self.root / "logs", min_free_bytes=0)
        self.repo = Repository(self.db_path, min_free_bytes=0)
        self.repo.migrate()
        self.svc = AlertsService(self.repo)

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
        self.tmpdir.cleanup()

    def test_rules_quiet_hours_and_push_masking(self) -> None:
        rules = self.svc.get_rules()["items"]
        self.assertTrue(any(r["category"] == "climate_bulletin" for r in rules))

        # 01:30Z = 22:30 BRT -> dentro de 22:00..07:00
        self.assertTrue(is_in_quiet_hours(datetime(2026, 12, 21, 1, 30, tzinfo=UTC), "22:00", "07:00"))
        # 15:00Z = 12:00 BRT -> fora de 22:00..07:00
        self.assertFalse(is_in_quiet_hours(datetime(2026, 12, 21, 15, 0, tzinfo=UTC), "22:00", "07:00"))

        masked = mask_endpoint("https://fcm.googleapis.com/fcm/send/SECRET_TOKEN_123456")
        self.assertNotIn("SECRET_TOKEN_123456", masked)

        st = self.svc.get_push_status()
        self.assertFalse(st["pushEnabled"])
        self.assertEqual(st["transport"], "dry_run")

        with self.assertRaises(AlertValidationError):
            self.svc.register_push_subscription("ftp://invalid")

        sub = self.svc.register_push_subscription("https://push.example.com/tok/ABCDEF", "Teste")
        self.assertNotIn("ABCDEF", sub["endpointMasked"])

    def test_api_alerts_smoke(self) -> None:
        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            for ep in ("alerts", "alert-rules", "alert-preferences", "push/status", "push/subscriptions"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/{ep}") as r:
                    self.assertEqual(r.status, 200)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
