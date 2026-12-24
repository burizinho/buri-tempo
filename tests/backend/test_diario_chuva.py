"""Diário de chuva: registro da leitura das 7h e comparação com os modelos."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import timedelta
from typing import Any

from test_correcoes_avaliacao_avisos import POINT, _BaseCase, at

from buri_tempo.api import create_server
from buri_tempo.config import MODEL_PRODUCTS, Settings
from buri_tempo.rain_diary import RainDiaryService, RainDiaryValidationError

# A leitura de 02/06 às 7h (10:00Z) cobre de 01/06 10:00Z a 02/06 10:00Z.
DAY = "2026-06-02"
AFTER = at(12, day=2)


class _DiaryCase(_BaseCase):
    def setUp(self) -> None:
        super().setUp()
        self.svc = RainDiaryService(self.repo)

    def save(self, mm: Any, date: str = DAY, point: str = POINT, now: Any = AFTER) -> dict[str, Any]:
        return self.svc.save_reading(point, date, mm, now_utc=now)

    def items(self, point: str = POINT) -> list[dict[str, Any]]:
        return self.svc.get_diary(point)["items"]


class ReadingTests(_DiaryCase):
    def test_reading_covers_previous_24_hours_ending_at_7_local(self) -> None:
        self.save(12.5)
        item = self.items()[0]
        self.assertEqual((item["date"], item["mm"]), (DAY, 12.5))
        self.assertEqual(
            (item["periodStartUtc"], item["periodEndUtc"]), ("2026-06-01T10:00:00Z", "2026-06-02T10:00:00Z")
        )

    def test_zero_is_a_real_reading(self) -> None:
        self.save(0)
        self.assertEqual(self.items()[0]["mm"], 0.0)

    def test_correction_replaces_value_and_keeps_history(self) -> None:
        self.save(12.5)
        self.save(2.5)
        self.assertEqual([(i["mm"], i["revision"]) for i in self.items()], [(2.5, 2)])
        conn = self.repo.connect()
        try:
            rows = conn.execute("SELECT value FROM observation_revisions ORDER BY revision").fetchall()
        finally:
            conn.close()
        self.assertEqual([r["value"] for r in rows], [12.5, 2.5])

    def test_same_value_does_not_create_revision(self) -> None:
        self.save(3)
        self.save(3)
        self.assertEqual(self.items()[0]["revision"], 1)

    def test_removed_reading_disappears_and_can_be_saved_again(self) -> None:
        self.save(3)
        self.save(None)
        self.assertEqual(self.items(), [])
        self.save(4)
        self.assertEqual([i["mm"] for i in self.items()], [4.0])

    def test_points_are_independent(self) -> None:
        self.save(3)
        self.assertEqual(self.items("aracacu"), [])

    def test_rejects_invalid_input(self) -> None:
        cases: list[dict[str, Any]] = [
            {"mm": -1}, {"mm": 501}, {"mm": float("nan")}, {"mm": "5"}, {"mm": True},
            {"mm": 1, "date": "02/06/2026"}, {"mm": 1, "point": "outro"},
            {"mm": 1, "now": at(9, 59, day=2)},  # período ainda não terminou
            {"mm": None, "date": "2026-05-01"},  # nada para remover
        ]
        for case in cases:
            with self.subTest(case), self.assertRaises(RainDiaryValidationError):
                self.save(**case)
        self.assertEqual(self.items(), [])


class ComparisonTests(_DiaryCase):
    def test_sums_forecast_over_the_reading_period(self) -> None:
        # 11Z..10Z pertencem ao período; os vizinhos 10Z e 11Z do dia seguinte não.
        series = [50.0] + [0.5] * 24 + [50.0]
        self.publish(at(9, 5), at(10), hours=26, precipitation=series)
        self.save(10)
        self.assertEqual(self.items()[0]["forecastMm"], {m: 12.0 for m in MODEL_PRODUCTS} | {"median": 12.0})

    def test_ignores_forecast_issued_after_period_started(self) -> None:
        self.publish(at(9, 5), at(10), hours=26, precipitation=0.5)
        self.publish(at(10, 5), at(11), hours=26, precipitation=2.0)
        self.save(10)
        self.assertEqual(self.items()[0]["forecastMm"]["gfs_global"], 12.0)

    def test_old_or_incomplete_forecast_is_missing_not_zero(self) -> None:
        self.publish(at(9, 5) - timedelta(days=1), at(10) - timedelta(days=1), hours=60, precipitation=0.5)
        self.publish(at(8, 5), at(9), hours=20, precipitation=0.5)
        self.save(10)
        item = self.items()[0]
        self.assertEqual(set(item["forecastMm"].values()), {None})
        self.assertEqual(self.svc.get_diary(POINT)["comparison"]["comparedDays"], 0)

    def test_partial_day_is_excluded_from_ranking(self) -> None:
        self.publish(at(9, 5), at(10), hours=26, products=("gfs_global",), precipitation=0.5)
        self.save(10)
        self.assertEqual(self.items()[0]["forecastMm"]["gfs_global"], 12.0)
        self.assertIsNone(self.items()[0]["forecastMm"]["median"])
        self.assertEqual(self.svc.get_diary(POINT)["comparison"]["comparedDays"], 0)

    def test_metrics_and_no_winner_with_small_sample(self) -> None:
        self.publish(at(9, 5), at(10), hours=26, precipitation=0.5)
        self.save(10)
        comp = self.svc.get_diary(POINT)["comparison"]
        self.assertEqual((comp["comparedDays"], comp["status"], comp["bestModel"]), (1, "amostra_insuficiente", None))
        gfs = next(m for m in comp["items"] if m["model"] == "gfs_global")
        self.assertEqual((gfs["mae"], gfs["bias"], gfs["rainDaysRight"]), (2.0, 2.0, 1))

    def test_declares_best_model_with_enough_days(self) -> None:
        for d in range(1, 21):
            cycle_time = at(9, 5, day=d)
            for product, rate in zip(MODEL_PRODUCTS, (0.25, 0.5, 1.0, 2.0)):
                self._publish_product(cycle_time, product, rate)
            self.assertIsNotNone(self.repo.create_publication(self._cycle, POINT, available_at_utc=cycle_time))
            self.save(12, date=f"2026-06-{d + 1:02d}", now=at(12, day=d + 1))
        comp = self.svc.get_diary(POINT)["comparison"]
        self.assertEqual((comp["comparedDays"], comp["status"]), (20, "ok"))
        self.assertEqual(comp["bestModel"], MODEL_PRODUCTS[1])
        self.assertEqual(comp["items"][0]["model"], MODEL_PRODUCTS[1])

    def _publish_product(self, when: Any, product: str, rate: float) -> None:
        from buri_tempo.config import PRODUCTS, VARIABLES
        from buri_tempo.provider import validate_open_meteo_payload

        cycle, _ = self.repo.get_or_create_cycle(when, when, trigger_type="scheduled")
        self._cycle = cycle["id"]
        base = when.replace(minute=0) + timedelta(hours=1)
        variables = PRODUCTS[product].variables
        body = json.dumps({
            "latitude": -23.8, "longitude": -48.58,
            "hourly_units": {v: VARIABLES[v].accepted_units[0] for v in variables},
            "hourly": {
                "time": [int((base + timedelta(hours=i)).timestamp()) for i in range(26)],
                **{v: [rate if v == "precipitation" else 10.0] * 26 for v in variables},
            },
        }).encode("utf-8")
        self.repo.save_product_snapshot(
            cycle["id"], POINT, product, None, body, "application/json", when,
            validate_open_meteo_payload(body, product, when),
        )


class DiaryApiTests(_DiaryCase):
    def setUp(self) -> None:
        super().setUp()
        root = self.repo.db_path.parent
        settings = Settings(
            data_dir=root, db_path=self.repo.db_path, backup_dir=root / "b", log_dir=root / "l", min_free_bytes=0
        )
        server = create_server(self.repo, settings, host="127.0.0.1", port=0, clock=lambda: AFTER)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}/api/v1/rain-diary"

    def post(self, body: dict[str, Any], **headers: str) -> dict[str, Any]:
        req = urllib.request.Request(
            self.url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers}, method="POST"
        )
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())

    def assert_status(self, code: int, body: dict[str, Any], **headers: str) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(body, **headers)
        self.addCleanup(ctx.exception.close)
        self.assertEqual(ctx.exception.code, code)

    def test_save_then_read(self) -> None:
        self.assertEqual(self.post({"pointId": POINT, "date": DAY, "mm": 7.5})["items"][0]["mm"], 7.5)
        with urllib.request.urlopen(f"{self.url}?point={POINT}") as r:
            self.assertEqual(json.loads(r.read())["items"][0]["mm"], 7.5)

    def test_missing_mm_is_rejected_instead_of_removing(self) -> None:
        self.post({"pointId": POINT, "date": DAY, "mm": 7.5})
        self.assert_status(422, {"pointId": POINT, "date": DAY})
        self.assertEqual(self.items()[0]["mm"], 7.5)

    def test_foreign_origin_cannot_write(self) -> None:
        self.assert_status(403, {"pointId": POINT, "date": DAY, "mm": 1}, Origin="https://exemplo.com")


if __name__ == "__main__":
    unittest.main()
