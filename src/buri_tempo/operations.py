"""Rotina executada após cada coleta: avisos com notificação do Windows e backup diário."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from datetime import datetime, timedelta
from typing import Any, Callable

from buri_tempo.alerts import AlertsService
from buri_tempo.collector import _log_event
from buri_tempo.config import VARIABLES, Settings
from buri_tempo.storage import Repository, StorageError
from buri_tempo.time_utils import LOCAL_TZ, format_utc, parse_utc, utc_now

# Pasta própria: a retenção nunca alcança os backups feitos à mão.
DAILY_BACKUP_SUBDIR = "diario"
KEEP_DAILY_BACKUPS = 7
MAX_NOTIFICATION_LINES = 3

Notifier = Callable[[str, str], bool]

# O texto chega por variáveis de ambiente, para nunca ser interpretado como script.
_TOAST_SCRIPT = """
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent('ToastText02')
$text = $xml.GetElementsByTagName('text')
$text.Item(0).AppendChild($xml.CreateTextNode($env:BURI_TOAST_TITLE)) | Out-Null
$text.Item(1).AppendChild($xml.CreateTextNode($env:BURI_TOAST_BODY)) | Out-Null
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($toast)
"""


def send_windows_notification(title: str, body: str) -> bool:
    """Mostra uma notificação local; devolve `False` se o Windows não a aceitou."""
    if os.name != "nt":
        return False
    try:
        done = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _TOAST_SCRIPT],
            env={**os.environ, "BURI_TOAST_TITLE": title, "BURI_TOAST_BODY": body},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def _describe(item: dict[str, Any], now_utc: datetime) -> str:
    variable = VARIABLES[item["variable"]]
    end = parse_utc(item["validAtUtc"]).astimezone(LOCAL_TZ)
    start = end if variable.temporal_meaning == "instant" else end - timedelta(hours=1)
    days = (start.date() - now_utc.astimezone(LOCAL_TZ).date()).days
    day = {0: "hoje", 1: "amanhã"}.get(days, start.strftime("%d/%m"))
    when = f"às {end.hour}h" if start == end else f"das {start.hour}h às {end.hour}h"
    value = f"{item['value']:.1f}".replace(".", ",")
    return f"{item['title']}: {value} {variable.unit}, {day} {when}"


def format_notification(items: list[dict[str, Any]], now_utc: datetime) -> tuple[str, str]:
    """Reúne todos os avisos em uma única notificação curta."""
    lines = [_describe(i, now_utc) for i in items[:MAX_NOTIFICATION_LINES]]
    if len(items) > MAX_NOTIFICATION_LINES:
        lines.append(f"e mais {len(items) - MAX_NOTIFICATION_LINES}")
    return f"Buri Tempo: {len(items)} {'aviso' if len(items) == 1 else 'avisos'}", "\n".join(lines)


def notify_alerts(repo: Repository, notify: Notifier, now_utc: datetime) -> dict[str, int]:
    """Avalia as regras e notifica os avisos novos que não estão em horário de silêncio."""
    service = AlertsService(repo)
    items = [i for i in service.evaluate(now_utc=now_utc)["items"] if not i["quietHoursSuppressed"]]
    sent = False
    if items:
        sent = notify(*format_notification(items, now_utc))
        service.record_deliveries([i["id"] for i in items], "windows", "sent" if sent else "failed", now_utc)
    return {"alerts": len(items), "notified": len(items) if sent else 0}


def daily_backup(repo: Repository, settings: Settings) -> dict[str, Any]:
    """Um backup por dia (UTC), mantendo os mais recentes; backups manuais não são tocados."""
    dest = settings.backup_dir / DAILY_BACKUP_SUBDIR
    dest.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(dest).free < repo.db_path.stat().st_size + settings.min_free_bytes:
        raise StorageError("Espaço livre insuficiente para o backup diário.")
    manifest = repo.backup(dest, daily_dedup=True)
    stems = sorted((p.name.removesuffix(".manifest.json") for p in dest.glob("buri_tempo_backup_*.manifest.json")))
    for stem in stems[:-KEEP_DAILY_BACKUPS]:
        # O manifesto sai primeiro: se o processo parar aqui, nenhum manifesto aponta para arquivo ausente.
        (dest / f"{stem}.manifest.json").unlink(missing_ok=True)
        (dest / f"{stem}.db").unlink(missing_ok=True)
    return manifest


def run_after_collect(
    repo: Repository,
    settings: Settings,
    logger: logging.Logger,
    notify: Notifier = send_windows_notification,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Executa avisos e backup de forma independente: a falha de um não impede o outro."""
    now = now_utc or utc_now()
    result: dict[str, Any] = {
        "alerts": 0, "notified": 0, "alertsError": None, "backupFile": None, "backupError": None,
    }
    try:
        result.update(notify_alerts(repo, notify, now))
    except Exception as exc:  # noqa: BLE001 - a coleta já foi salva e não pode ser perdida por isto
        result["alertsError"] = str(exc)
    try:
        result["backupFile"] = daily_backup(repo, settings)["backupFile"]
    except Exception as exc:  # noqa: BLE001
        result["backupError"] = str(exc)
    _log_event(logger, "after_collect", evaluatedAtUtc=format_utc(now), **result)
    return result
