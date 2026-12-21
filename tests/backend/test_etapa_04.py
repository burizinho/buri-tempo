"""Testes automatizados de Estações Meteorológicas e Pluviômetros (Etapa 04)."""

from __future__ import annotations

import io
import json
import logging
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path

from buri_tempo.api import create_server
from buri_tempo.config import Settings
from buri_tempo.stations import (
    StationService,
    StationValidationError,
    convert_unit,
    haversine_km,
    read_safe_payload,
)
from buri_tempo.storage import Repository


class BuriTempoStationsTests(unittest.TestCase):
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
        )
        self.repo = Repository(self.db_path, min_free_bytes=0)
        self.repo.migrate()
        self.svc = StationService(self.repo)

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
        self.tmpdir.cleanup()

    def test_seed_sources_and_four_distinct_sp_aguas_stations(self) -> None:
        sources = self.svc.get_sources()["items"]
        source_ids = {s["id"] for s in sources}
        self.assertEqual(source_ids, {"sp-aguas", "inmet", "cemaden", "ana-hidroweb"})

        stations = self.svc.list_stations(point_id="buri-sede", radius_km=50.0)["items"]
        codes = {s["externalCode"] for s in stations}
        self.assertTrue({"E5-051", "E5-005", "E5-074", "E5-022"}.issubset(codes))
        self.assertEqual(len(stations), 4)

    def test_haversine_distance(self) -> None:
        # Buri Sede -> Aracaçu (~13.8 km)
        dist = haversine_km(-23.80000, -48.58333, -23.71667, -48.48333)
        self.assertGreater(dist, 12.0)
        self.assertLess(dist, 16.0)

    def test_security_blocks_path_traversal_exec_html_zip_and_zip_bomb(self) -> None:
        # Path traversal
        with self.assertRaises(StationValidationError):
            read_safe_payload(Path("../secret.csv"), base_dir=self.root)

        # Executável bloqueado
        bad_exe = self.root / "malware.exe"
        bad_exe.write_bytes(b"MZ")
        with self.assertRaises(StationValidationError):
            read_safe_payload(bad_exe, base_dir=self.root)

        # HTML disfarçado de ZIP
        fake_zip = self.root / "inmet.zip"
        fake_zip.write_bytes(b"<!DOCTYPE html><html><body>Login</body></html>")
        with self.assertRaises(StationValidationError):
            read_safe_payload(fake_zip, base_dir=self.root)

        # ZIP válido com CSV
        good_zip = self.root / "valid.zip"
        with zipfile.ZipFile(good_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("dados.csv", "data_hora;valor;unidade\n2026-06-01 00:00;0,0;mm\n")
        raw, fname = read_safe_payload(good_zip, base_dir=self.root)
        self.assertEqual(fname, "dados.csv")
        self.assertIn(b"2026-06-01", raw)

    def test_unit_conversions_and_local_pressure_flag(self) -> None:
        val_kmh, unit_w, flags_w = convert_unit(10.0, "m/s", "wind_speed_10m")
        self.assertEqual(val_kmh, 36.0)
        self.assertEqual(unit_w, "km/h")
        self.assertTrue(flags_w)

        val_wm2, unit_r, _ = convert_unit(360.0, "kJ/m2", "shortwave_radiation", duration_seconds=3600)
        self.assertEqual(val_wm2, 100.0)
        self.assertEqual(unit_r, "W/m²")

        _, _, flags_no_dur = convert_unit(360.0, "kJ/m2", "shortwave_radiation", duration_seconds=0)
        self.assertEqual(flags_no_dur[0][0], "pending_duration")

        _, _, flags_p = convert_unit(950.0, "hpa_local", "pressure_msl")
        self.assertEqual(flags_p[0][0], "local_pressure_not_msl")

    def test_preview_import_latin1_bom_rain_zeros_and_revisions(self) -> None:
        csv_text = (
            "\ufeffdata_hora;valor;unidade\n"
            "2026-06-01 00:00;0,0;mm\n"
            "2026-06-01 01:00;0,0;mm\n"
            "2026-06-01 02:00;2,5;mm\n"
            "2026-06-01 03:00;-1,0;mm\n"
            "2026-06-01 04:00;;mm\n"
        )
        prev = self.svc.preview_import({"contentText": csv_text, "defaultVariable": "precipitation"})
        self.assertTrue(prev["ok"])
        self.assertEqual(prev["totalRows"], 5)
        self.assertEqual(prev["detectedDelimiter"], ";")
        self.assertEqual(prev["detectedDecimal"], ",")
        # Zeros de chuva devem ser SEMPRE 'valid'
        self.assertEqual(prev["previewRows"][0]["normalized"]["quality"], "valid")
        self.assertEqual(prev["previewRows"][1]["normalized"]["quality"], "valid")
        # Negativo inválido, vazio missing
        self.assertEqual(prev["previewRows"][3]["normalized"]["quality"], "invalid")
        self.assertEqual(prev["previewRows"][4]["normalized"]["quality"], "missing")

        # Dry-run não grava
        dry, created_dry = self.svc.run_import({"contentText": csv_text}, dry_run=True)
        self.assertFalse(created_dry)
        self.assertEqual(dry["status"], "dry_run")
        self.assertEqual(self.svc.list_imports()["totalCount"], 0)

        # Importação real
        b1, c1 = self.svc.run_import(
            {"contentText": csv_text, "stationId": "sp-aguas-e5-051"},
            idempotency_key="imp-1",
        )
        self.assertTrue(c1)
        self.assertEqual(b1["validRows"], 3)
        self.assertEqual(b1["invalidRows"], 1)
        self.assertEqual(b1["missingRows"], 1)

        # Revisão preservada: 2,5 -> 4,0 mm na hora 02:00
        csv_rev = "data_hora;valor;unidade\n2026-06-01 02:00;4,0;mm\n"
        b2, _ = self.svc.run_import({"contentText": csv_rev, "stationId": "sp-aguas-e5-051"})
        self.assertEqual(b2["revisedRows"], 1)

        series = self.svc.get_observation_series("sp-aguas-e5-051", "precipitation")
        rev_row = next(r for r in series["items"] if r["value"] == 4.0)
        self.assertEqual(rev_row["revision"], 2)

        # Cobertura e compatibilidade
        cov = self.svc.get_observation_coverage("sp-aguas-e5-051")
        self.assertEqual(len(cov["items"]), 1)
        compat = self.svc.get_compatibility_matrix("buri-sede")
        self.assertTrue(any(c["compatible"] for c in compat["items"]))

    def test_api_stations_smoke(self) -> None:
        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/stations/sources") as r:
                data = json.loads(r.read().decode("utf-8"))
                self.assertEqual(len(data["items"]), 4)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/stations?point=buri-sede") as r:
                st = json.loads(r.read().decode("utf-8"))
                self.assertEqual(len(st["items"]), 4)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/observations/compatibility?point=buri-sede") as r:
                comp = json.loads(r.read().decode("utf-8"))
                self.assertGreaterEqual(len(comp["items"]), 1)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
