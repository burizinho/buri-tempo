"""Executa `buri_tempo` pelo Agendador com pythonw, sem janela que possa ser fechada por engano."""

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_LOG_BYTES = 1024 * 1024

sys.path.insert(0, str(ROOT / "src"))
log_dir = ROOT / "data" / "logs"
log_dir.mkdir(parents=True, exist_ok=True)
log_path = log_dir / ("api.log" if "serve" in sys.argv else "tarefa-coletor.log")
mode = "w" if log_path.exists() and log_path.stat().st_size > MAX_LOG_BYTES else "a"

with open(log_path, mode, encoding="utf-8", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        from buri_tempo.cli import main

        code = main()
    except Exception:
        traceback.print_exc()
        code = 1
sys.stdout = sys.stderr = None
sys.exit(code)
