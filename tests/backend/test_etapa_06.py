"""Testes automatizados da IA Meteorológica Local em CPU (Etapa 06)."""

from __future__ import annotations

import json
import logging
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from buri_tempo.api import create_server
from buri_tempo.config import Settings
from buri_tempo.ml import (
    MlConflictError,
    MlService,
    MlValidationError,
    block_bootstrap_ci95,
    fit_convex_blend,
    fit_logistic_l2,
    fit_ridge,
    predict_from_artifact,
)
from buri_tempo.storage import Repository


class BuriTempoMlTests(unittest.TestCase):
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
        self.ml = MlService(self.repo)

    def tearDown(self) -> None:
        logger = logging.getLogger("buri_tempo")
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
        self.tmpdir.cleanup()

    def test_convex_blend_weights_and_ridge_and_logistic(self) -> None:
        # Convex blend: pesos >= 0 e soma == 1
        X = [[10.0, 20.0], [12.0, 22.0], [14.0, 24.0], [16.0, 26.0]]
        y = [10.0, 12.0, 14.0, 16.0]
        w = fit_convex_blend(X, y, steps=300, lr=0.005)
        self.assertTrue(all(wi >= 0.0 for wi in w))
        self.assertAlmostEqual(sum(w), 1.0, places=5)

        # Ridge residual
        b, wr = fit_ridge([[1.0, 2.0], [2.0, 1.0], [3.0, 3.0], [4.0, 5.0]], [0.5, -0.5, 0.2, 0.8])
        self.assertEqual(len(wr), 2)
        self.assertIsInstance(b, float)

        # Logística L2 sempre em [0, 1]
        bl, wl = fit_logistic_l2([[0.1], [0.2], [0.8], [0.9]], [0.0, 0.0, 1.0, 1.0])
        art = {"modelType": "logistic_l2", "variable": "precipitation_probability", "featureKeys": ["auto_prob"], "intercept": bl, "weights": wl}
        p_lo = predict_from_artifact(art, {"baseline": 0.1, "values": {"auto_prob": 0.1}})
        p_hi = predict_from_artifact(art, {"baseline": 0.9, "values": {"auto_prob": 0.9}})
        self.assertTrue(0.0 <= p_lo <= 1.0)
        self.assertTrue(0.0 <= p_hi <= 1.0)
        self.assertGreater(p_hi, p_lo)

    def test_block_bootstrap_determinism_and_ci(self) -> None:
        gains = [0.5, 0.6, 0.4, 0.7, 0.55, 0.65, 0.45, 0.6]
        ci1 = block_bootstrap_ci95(gains, seed=42)
        ci2 = block_bootstrap_ci95(gains, seed=42)
        self.assertEqual(ci1, ci2)
        self.assertGreater(ci1[0], 0.0)

    def test_readiness_insufficient_sample_honest(self) -> None:
        rd = self.ml.get_readiness("buri-sede")
        self.assertEqual(len(rd["items"]), 2)
        self.assertEqual(rd["items"][0]["status"], "amostra_insuficiente")

        exp, model = self.ml.run_experiment({"pointId": "buri-sede", "variable": "temperature_2m"})
        self.assertEqual(exp["status"], "amostra_insuficiente")
        self.assertIsNone(model)

    def test_activation_gate_sha256_corruption_three_failures_and_rollback(self) -> None:
        # Insere experimento e modelo diretamente para testar governança/fallback determinístico
        conn = self.repo.connect()
        try:
            art_good = json.dumps({"modelType": "ridge_residual", "variable": "temperature_2m", "featureKeys": ["gfs_global"], "intercept": 0.2, "weights": [0.0]}, sort_keys=True)
            import hashlib
            sha_good = hashlib.sha256(art_good.encode("utf-8")).hexdigest()
            with conn:
                conn.execute("INSERT INTO ml_experiments (id, point_id, variable, candidate_type, status, seed, folds, pair_count, summary_json, created_at_utc) VALUES ('exp-1', 'buri-sede', 'temperature_2m', 'ridge_residual', 'completed', 42, 3, 50, '{}', '2026-12-21T12:00:00Z')")
                conn.execute("INSERT INTO ml_models (id, experiment_id, point_id, variable, model_type, artifact_json, artifact_sha256, status, eligible_for_activation, metric_name, baseline_metric, candidate_metric, relative_gain_pct, bootstrap_ci95_low, bootstrap_ci95_high, sample_count, reason, created_at_utc) VALUES ('mod-ok', 'exp-1', 'buri-sede', 'temperature_2m', 'ridge_residual', ?, ?, 'candidate', 1, 'MAE', 2.0, 1.8, 10.0, 0.1, 0.3, 50, 'ok', '2026-12-21T12:00:00Z')", (art_good, sha_good))
                conn.execute("INSERT INTO ml_models (id, experiment_id, point_id, variable, model_type, artifact_json, artifact_sha256, status, eligible_for_activation, metric_name, baseline_metric, candidate_metric, relative_gain_pct, bootstrap_ci95_low, bootstrap_ci95_high, sample_count, reason, created_at_utc) VALUES ('mod-bad', 'exp-1', 'buri-sede', 'temperature_2m', 'ridge_residual', ?, ?, 'candidate', 0, 'MAE', 2.0, 2.05, -2.5, -0.2, 0.1, 50, 'inelegível', '2026-12-21T12:00:00Z')", (art_good, sha_good))
        finally:
            conn.close()

        # Exige authorized=True
        with self.assertRaises(MlValidationError):
            self.ml.activate_model("mod-ok", authorized=False)
        # Rejeita inelegível (409)
        with self.assertRaises(MlConflictError):
            self.ml.activate_model("mod-bad", authorized=True)

        # Shadow + inferência ok
        dep, _ = self.ml.start_shadow("mod-ok")
        p_ok = self.ml.predict_with_guard(dep["id"], "2026-12-21T15:00:00Z", {"baseline": 20.0, "values": {"gfs_global": 20.0}})
        self.assertFalse(p_ok["fallbackUsed"])
        self.assertAlmostEqual(p_ok["value"], 20.2)

        # 3 falhas consecutivas suspendem e acionam fallback
        for _ in range(3):
            res_fail = self.ml.predict_with_guard(dep["id"], "2026-12-21T16:00:00Z", {"baseline": 20.0, "values": {}})
            self.assertTrue(res_fail["fallbackUsed"])
        self.assertTrue(res_fail["suspended"])

        # Corrupção SHA-256 suspende imediatamente
        dep2, _ = self.ml.activate_model("mod-ok", authorized=True, note="teste")
        conn = self.repo.connect()
        try:
            with conn:
                conn.execute("UPDATE ml_models SET artifact_sha256 = 'corrupted' WHERE id = 'mod-ok'")
        finally:
            conn.close()
        res_sha = self.ml.predict_with_guard(dep2["id"], "2026-12-21T17:00:00Z", {"baseline": 21.0, "values": {"gfs_global": 21.0}})
        self.assertTrue(res_sha["suspended"])
        self.assertEqual(res_sha["errorReason"], "sha256_mismatch")

        # Rollback auditado
        dep_rb, mod_rb = self.ml.rollback_deployment(dep2["id"], reason="teste rollback")
        self.assertEqual(dep_rb["status"], "rolled_back")
        self.assertEqual(mod_rb["status"], "rolled_back")

    def test_api_ml_smoke(self) -> None:
        server = create_server(self.repo, self.settings, host="127.0.0.1", port=0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/ml/readiness?point=buri-sede") as r:
                self.assertEqual(len(json.loads(r.read().decode("utf-8"))["items"]), 2)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/ml/monitoring") as r:
                self.assertIn("events", json.loads(r.read().decode("utf-8")))
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
