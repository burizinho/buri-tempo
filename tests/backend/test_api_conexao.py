"""Quedas de conexão do cliente não poluem o console; erros reais continuam visíveis."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from buri_tempo.api import create_server
from buri_tempo.config import Settings
from buri_tempo.storage import Repository


class DroppedConnectionTests(unittest.TestCase):
    def setUp(self) -> None:
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = Path(tmpdir.name)
        settings = Settings(
            data_dir=root, db_path=root / "t.db", backup_dir=root / "b", log_dir=root / "l", min_free_bytes=0
        )
        self.server = create_server(Repository(settings.db_path, min_free_bytes=0), settings, port=0)
        self.addCleanup(self.server.server_close)

    def console_output_for(self, error: Exception) -> str:
        """Aciona o tratamento do servidor como o socketserver faz: dentro do `except`."""
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                raise error
            except Exception:
                self.server.handle_error(None, ("127.0.0.1", 1))
        return err.getvalue()

    def test_client_disconnects_are_silent(self) -> None:
        for error in (ConnectionResetError(), ConnectionAbortedError(), BrokenPipeError()):
            with self.subTest(type(error).__name__):
                self.assertEqual(self.console_output_for(error), "")

    def test_real_errors_are_still_reported(self) -> None:
        self.assertIn("falha real", self.console_output_for(RuntimeError("falha real")))


if __name__ == "__main__":
    unittest.main()
