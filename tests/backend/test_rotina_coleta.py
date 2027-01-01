"""Rotina pós-coleta: avisos notificados, backup diário com retenção e porta exclusiva da API."""

from __future__ import annotations

import logging
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from test_correcoes_avaliacao_avisos import POINT, _BaseCase, at

from buri_tempo.alerts import AlertsService
from buri_tempo.api import create_server
from buri_tempo.config import Settings
from buri_tempo.operations import KEEP_DAILY_BACKUPS, daily_backup, format_notification, run_after_collect
from buri_tempo.storage import Repository

LOGGER = logging.getLogger("teste_rotina")
LOGGER.addHandler(logging.NullHandler())
LOGGER.propagate = False


class _RoutineCase(_BaseCase):
    def setUp(self) -> None:
        super().setUp()
        root = Path(self.tmpdir.name)
        self.settings = Settings(
            data_dir=root, db_path=self.repo.db_path, backup_dir=root / "backups", min_free_bytes=0
        )
        self.sent: list[tuple[str, str]] = []

    def notify(self, title: str, body: str) -> bool:
        self.sent.append((title, body))
        return True

    def run_routine(self, now: datetime, notify: Any = None) -> dict[str, Any]:
        return run_after_collect(self.repo, self.settings, LOGGER, notify=notify or self.notify, now_utc=now)

    def deliveries(self) -> list[tuple[str, str]]:
        conn = self.repo.connect()
        try:
            rows = conn.execute("SELECT channel, status FROM alert_deliveries ORDER BY id").fetchall()
            return [(r["channel"], r["status"]) for r in rows]
        finally:
            conn.close()


class AlertNotificationTests(_RoutineCase):
    def test_new_alert_is_notified_once(self) -> None:
        self.publish(at(12, 5), at(13), temperature_2m=[10.0, 10.0, 10.0, 40.0, 10.0, 10.0])
        self.run_routine(at(12, 10))
        self.run_routine(at(12, 20))
        self.assertEqual(len(self.sent), 1)
        self.assertIn(("windows", "sent"), self.deliveries())

    def test_nothing_is_sent_without_alerts(self) -> None:
        self.publish(at(12, 5), at(13))
        self.run_routine(at(12, 10))
        self.assertEqual(self.sent, [])

    def test_quiet_alert_is_held_then_sent_for_the_same_hour(self) -> None:
        # 09:30Z = 06:30 BRT (silêncio até 07:00); o calor previsto é sempre às 15:00Z.
        temps = [10.0] * 5 + [40.0] + [10.0] * 3
        self.publish(at(9, 5), at(10), hours=9, temperature_2m=temps)
        self.run_routine(at(9, 30))
        self.assertEqual(self.sent, [])
        self.run_routine(at(10, 10))
        self.assertEqual(len(self.sent), 1)
        self.run_routine(at(10, 20))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(len(AlertsService(self.repo).list_alerts()["items"]), 1)

    def test_failed_notification_is_recorded_and_backup_still_runs(self) -> None:
        self.publish(at(12, 5), at(13), temperature_2m=40.0)
        res = self.run_routine(at(12, 10), notify=lambda _t, _b: False)
        self.assertIn(("windows", "failed"), self.deliveries())
        self.assertIsNone(res["backupError"])

    def test_alert_error_does_not_block_backup(self) -> None:
        with mock.patch.object(AlertsService, "evaluate", side_effect=RuntimeError("falha")):
            res = self.run_routine(at(12, 10))
        self.assertIn("falha", res["alertsError"])
        self.assertIsNotNone(res["backupFile"])

    def test_message_uses_local_time_and_portuguese_numbers(self) -> None:
        rain = {"ruleId": "rain-heavy", "title": "Chuva forte horária — Buri", "variable": "precipitation",
                "value": 12.34, "validAtUtc": "2026-06-02T18:00:00Z"}
        title, body = format_notification([rain], at(12, 10))
        self.assertEqual(title, "Buri Tempo: 1 aviso")
        self.assertEqual(body, "Chuva forte horária — Buri: 12,3 mm, amanhã das 14h às 15h")

    def test_message_summarizes_extra_alerts(self) -> None:
        item = {"ruleId": "heat-high", "title": "Calor", "variable": "temperature_2m",
                "value": 36.0, "validAtUtc": "2026-06-01T18:00:00Z"}
        title, body = format_notification([item] * 5, at(12, 10))
        self.assertEqual(title, "Buri Tempo: 5 avisos")
        self.assertEqual(body.splitlines()[0], "Calor: 36,0 °C, hoje às 15h")
        self.assertEqual(body.splitlines()[-1], "e mais 2")


class DailyBackupTests(_RoutineCase):
    def auto_dir(self) -> Path:
        return self.settings.backup_dir / "diario"

    def test_one_verified_backup_per_day(self) -> None:
        first = daily_backup(self.repo, self.settings)
        self.assertEqual(daily_backup(self.repo, self.settings), first)
        self.assertEqual(len(list(self.auto_dir().glob("*.db"))), 1)
        self.assertTrue(Repository.verify_backup(self.auto_dir())["ok"])

    def test_old_daily_backups_are_removed_but_manual_ones_are_kept(self) -> None:
        manual = self.repo.backup(self.settings.backup_dir)["backupFile"]
        self.auto_dir().mkdir(parents=True)
        for day in range(1, 11):
            for ext in (".db", ".manifest.json"):
                (self.auto_dir() / f"buri_tempo_backup_202001{day:02d}T000000Z{ext}").write_text("{}")
        daily_backup(self.repo, self.settings)
        names = sorted(p.name for p in self.auto_dir().glob("*.db"))
        self.assertEqual(len(names), KEEP_DAILY_BACKUPS)
        self.assertEqual(names[0], "buri_tempo_backup_20200105T000000Z.db")
        self.assertEqual(len(list(self.auto_dir().glob("*.manifest.json"))), KEEP_DAILY_BACKUPS)
        self.assertTrue((self.settings.backup_dir / manual).exists())

    def test_low_disk_space_skips_backup(self) -> None:
        with mock.patch("buri_tempo.operations.shutil.disk_usage", return_value=mock.Mock(free=10)):
            res = self.run_routine(at(12, 10))
        self.assertIn("Espaço", res["backupError"])
        self.assertEqual(list(self.auto_dir().glob("*.db")), [])


class SingleApiInstanceTests(unittest.TestCase):
    def test_second_server_on_same_port_is_refused(self) -> None:
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = Path(tmpdir.name)
        repo = Repository(root / "t.db", min_free_bytes=0)
        settings = Settings(data_dir=root, db_path=root / "t.db", min_free_bytes=0)
        first = create_server(repo, settings, port=0)
        self.addCleanup(first.server_close)
        with self.assertRaises(OSError):
            create_server(repo, settings, port=first.server_address[1]).server_close()


if __name__ == "__main__":
    unittest.main()
