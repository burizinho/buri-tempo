"""Regressões: vazamento temporal, diário x horário, avisos no passado e exportação truncada."""

from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from buri_tempo.alerts import AlertsService
from buri_tempo.config import MODEL_PRODUCTS, PRODUCTS, VARIABLES
from buri_tempo.ml import MlService
from buri_tempo.provider import validate_open_meteo_payload
from buri_tempo.stations import StationService
from buri_tempo.storage import Repository
from buri_tempo.time_utils import format_utc
from buri_tempo.verification import VerificationService, VerificationValidationError

UTC = timezone.utc
POINT = "buri-sede"
STATION = "sp-aguas-e5-051"


def at(hour: int, minute: int = 0, day: int = 1) -> datetime:
    return datetime(2026, 6, day, hour, minute, tzinfo=UTC)


class _BaseCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.repo = Repository(Path(self.tmpdir.name) / "buri_tempo.db", min_free_bytes=0)
        self.repo.migrate()

    def publish(
        self,
        available: datetime,
        base: datetime,
        hours: int = 6,
        products: tuple[str, ...] = MODEL_PRODUCTS,
        **series: float | list[float],
    ) -> None:
        """Publica previsão; `series` traz valor constante ou lista por variável."""
        cycle, _ = self.repo.get_or_create_cycle(available, available, trigger_type="manual")
        for product in products:
            hourly: dict[str, Any] = {
                "time": [int((base + timedelta(hours=i)).timestamp()) for i in range(hours)]
            }
            units: dict[str, str] = {}
            for var in PRODUCTS[product].variables:
                val = series.get(var, 0.0 if var == "precipitation" else 10.0)
                hourly[var] = val if isinstance(val, list) else [val] * hours
                units[var] = VARIABLES[var].accepted_units[0]
            body = json.dumps(
                {"latitude": -23.8, "longitude": -48.58, "hourly_units": units, "hourly": hourly}
            ).encode("utf-8")
            self.repo.save_product_snapshot(
                cycle["id"], POINT, product, None, body, "application/json", available,
                validate_open_meteo_payload(body, product, available),
            )
        self.assertIsNotNone(
            self.repo.create_publication(cycle["id"], POINT, available_at_utc=available)
        )

    def observe(self, variable: str, unit: str, values: dict[datetime, float]) -> None:
        lines = ["data_hora;variavel;valor;unidade"]
        lines += [f"{format_utc(t)};{variable};{str(v).replace('.', ',')};{unit}" for t, v in values.items()]
        StationService(self.repo).run_import({"contentText": "\n".join(lines) + "\n", "stationId": STATION})

    def make_observations_daily(self) -> None:
        """Estende o intervalo para 24 h mantendo `valid`, como faz o importador da ANA."""
        conn = self.repo.connect()
        try:
            with conn:
                conn.execute(
                    "UPDATE observations SET interval_start_utc = "
                    "strftime('%Y-%m-%dT%H:%M:%SZ', interval_end_utc, '-24 hours')"
                )
        finally:
            conn.close()


class ForecastPersistenceTests(_BaseCase):
    def test_each_variable_is_stored_in_its_own_column(self) -> None:
        # Valores distintos por variável, dentro dos limites físicos, revelam qualquer troca.
        expected = {
            "temperature_2m": 21.0, "relative_humidity_2m": 62.0, "dew_point_2m": 13.0,
            "apparent_temperature": 24.0, "precipitation": 1.5, "pressure_msl": 1015.0,
            "cloud_cover": 76.0, "wind_speed_10m": 17.0, "wind_direction_10m": 188.0,
            "wind_gusts_10m": 39.0, "shortwave_radiation": 410.0, "cape": 512.0,
        }
        self.publish(at(10, 5), at(11), products=("gfs_global",), **expected)
        conn = self.repo.connect()
        try:
            row = conn.execute("SELECT * FROM forecast_hours LIMIT 1").fetchone()
        finally:
            conn.close()
        self.assertEqual({v: row[v] for v in expected}, expected)
        self.assertIsNone(row["precipitation_probability"])


class VerificationCausalityTests(_BaseCase):
    def pairs(self, **spec: Any) -> list[dict[str, Any]]:
        svc = VerificationService(self.repo)
        run = svc.create_run({"pointId": POINT, "stationId": STATION, **spec})
        return svc.get_pairs(run["id"], limit=500)["items"]

    def test_ignores_forecast_issued_after_instant(self) -> None:
        self.publish(at(10, 5), at(11), temperature_2m=10.0)
        self.publish(at(12, 30), at(11), temperature_2m=30.0)
        self.observe("temperature_2m", "°C", {at(12): 20.0})
        pairs = self.pairs(variable="temperature_2m")
        self.assertEqual([p["forecastValue"] for p in pairs], [10.0] * 4)

    def test_ignores_forecast_issued_during_accumulation_hour(self) -> None:
        self.publish(at(10, 5), at(11), precipitation=1.0)
        self.publish(at(11, 30), at(11), precipitation=5.0)
        self.observe("precipitation", "mm", {at(12): 2.0})
        pairs = self.pairs(variable="precipitation")
        self.assertEqual([p["forecastValue"] for p in pairs], [1.0] * 4)

    def test_lead_hours_selects_forecast_with_minimum_lead(self) -> None:
        self.publish(at(0, 5), at(1), hours=14, temperature_2m=10.0)
        self.publish(at(10, 5), at(11), temperature_2m=15.0)
        self.observe("temperature_2m", "°C", {at(12): 20.0})
        pairs = self.pairs(variable="temperature_2m", leadHours=6)
        self.assertEqual([(p["forecastValue"], p["leadHours"]) for p in pairs], [(10.0, 11)] * 4)

    def test_daily_total_is_not_paired_with_hourly_forecast(self) -> None:
        self.publish(at(10, 5), at(11), precipitation=1.0)
        self.observe("precipitation", "mm", {at(12): 50.0})
        self.make_observations_daily()
        self.assertEqual(self.pairs(variable="precipitation"), [])

    def test_rejects_unknown_variable(self) -> None:
        with self.assertRaises(VerificationValidationError):
            self.pairs(variable="nao_existe")

    def test_export_includes_every_pair(self) -> None:
        self.publish(at(10, 5), at(11), hours=150, temperature_2m=10.0)
        self.observe("temperature_2m", "°C", {at(11) + timedelta(hours=i): 12.0 for i in range(150)})
        svc = VerificationService(self.repo)
        run = svc.create_run({"pointId": POINT, "stationId": STATION, "variable": "temperature_2m"})
        self.assertEqual(run["pairCount"], 600)
        rows = list(csv.DictReader(io.StringIO(svc.export_run(run["id"], fmt="csv")[0])))
        self.assertEqual(len(rows), 600)
        self.assertEqual(len(json.loads(svc.export_run(run["id"], fmt="json")[0])["pairs"]), 600)


class MlCausalityTests(_BaseCase):
    def test_temperature_rows_use_only_prior_forecast(self) -> None:
        self.publish(at(10, 5), at(11), temperature_2m=10.0)
        self.publish(at(12, 30), at(11), temperature_2m=30.0)
        self.observe("temperature_2m", "°C", {at(12): 20.0})
        rows = MlService(self.repo)._collect_eligible_rows(POINT, "temperature_2m")
        self.assertEqual([r["baseline"] for r in rows], [10.0])

    def test_probability_rows_use_only_prior_forecast(self) -> None:
        self.publish(at(10, 5), at(11), products=("auto",), precipitation_probability=20.0)
        self.publish(at(11, 30), at(11), products=("auto",), precipitation_probability=90.0)
        self.observe("precipitation", "mm", {at(12): 2.0})
        rows = MlService(self.repo)._collect_eligible_rows(POINT, "precipitation_probability")
        self.assertEqual([r["baseline"] for r in rows], [0.2])

    def test_daily_total_is_not_a_training_target(self) -> None:
        self.publish(at(10, 5), at(11), products=("auto",), precipitation_probability=20.0)
        self.observe("precipitation", "mm", {at(12): 50.0})
        self.make_observations_daily()
        rows = MlService(self.repo)._collect_eligible_rows(POINT, "precipitation_probability")
        self.assertEqual(rows, [])


class AlertEvaluationTests(_BaseCase):
    def evaluate(self, now: datetime) -> dict[str, Any]:
        return AlertsService(self.repo).evaluate(POINT, now_utc=now)

    def test_past_hour_does_not_trigger(self) -> None:
        self.publish(at(12, 5), at(13), temperature_2m=[40.0, 10.0, 10.0, 10.0, 10.0, 10.0])
        self.assertEqual(self.evaluate(at(14, 30))["items"], [])

    def test_future_hour_still_triggers(self) -> None:
        self.publish(at(12, 5), at(13), temperature_2m=[10.0, 10.0, 10.0, 40.0, 10.0, 10.0])
        items = self.evaluate(at(14, 30))["items"]
        self.assertEqual([(i["ruleId"], i["validAtUtc"]) for i in items], [("heat-high", format_utc(at(16)))])

    def test_stale_publication_is_reported_and_does_not_trigger(self) -> None:
        self.publish(at(12, 5), at(13), hours=48, temperature_2m=40.0)
        res = self.evaluate(at(12, 6, day=2))
        self.assertEqual(res["items"], [])
        self.assertEqual(res["stalePointIds"], [POINT])

    def test_cooldown_blocks_repeat_until_it_expires(self) -> None:
        self.publish(at(12, 5), at(13), hours=48, temperature_2m=40.0)
        self.assertEqual(self.evaluate(at(12, 10))["createdCount"], 1)
        # Uma nova coleta mantém a previsão recente; a regra heat-high espera 360 min.
        self.publish(at(17, 5), at(18), hours=48, temperature_2m=40.0)
        repeated = self.evaluate(at(18, 9))
        self.assertEqual((repeated["createdCount"], repeated["deduplicatedCount"]), (0, 1))
        self.assertEqual(self.evaluate(at(18, 11))["createdCount"], 1)

    def test_quiet_hours_event_does_not_block_daytime_event(self) -> None:
        # 09:30Z = 06:30 BRT (silêncio até 07:00); 10:10Z = 07:10 BRT.
        self.publish(at(9, 5), at(10), temperature_2m=40.0)
        self.assertEqual(self.evaluate(at(9, 30))["suppressedQuietCount"], 1)
        items = self.evaluate(at(10, 10))["items"]
        self.assertEqual([i["quietHoursSuppressed"] for i in items], [False])

    def test_climate_bulletin_is_not_an_hourly_threshold(self) -> None:
        self.publish(at(12, 5), at(13), precipitation=0.0)
        self.assertEqual(self.evaluate(at(12, 10))["items"], [])


if __name__ == "__main__":
    unittest.main()
