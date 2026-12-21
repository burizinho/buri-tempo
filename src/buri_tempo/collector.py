"""Coletor horário Open-Meteo com trava atômica, retomada, cotas, lacunas e log rotativo."""

from __future__ import annotations

import json
import logging
import random
import threading
import time
import urllib.error
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable

from buri_tempo import ORIGIN_PROSPECTIVE_LIVE
from buri_tempo.config import ALL_PRODUCTS, CONFIG_VERSION, POINT_IDS, Settings
from buri_tempo.provider import (
    HttpResponse,
    HttpTransport,
    UrllibTransport,
    build_open_meteo_url,
    parse_retry_after_seconds,
    sanitize_url,
    validate_open_meteo_payload,
)
from buri_tempo.storage import LeaseLostError, Repository, StorageError
from buri_tempo.time_utils import compute_due_slot_utc, format_utc, parse_utc, utc_now


def configure_logging(log_dir: Path | None = None, level: int = logging.INFO) -> logging.Logger:
    """Logger estruturado em JSON com rotação (sem corpos completos de resposta)."""
    logger = logging.getLogger("buri_tempo")
    if logger.handlers:
        return logger
    logger.setLevel(level)
    formatter = logging.Formatter("%(message)s")

    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    logger.addHandler(stream)

    if log_dir is not None:
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            fh = RotatingFileHandler(
                log_dir / "buri_tempo.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
            fh.setFormatter(formatter)
            logger.addHandler(fh)
        except OSError:
            pass
    return logger


def _log_event(logger: logging.Logger, event: str, **fields: object) -> None:
    payload = {"atUtc": format_utc(utc_now()), "event": event, **fields}
    logger.info(json.dumps(payload, ensure_ascii=False))


@dataclass
class CollectResult:
    outcome: str  # "completed" | "partial" | "failed" | "skipped_locked" | "skipped_done" | "skipped_quota" | "skipped_budget" | "skipped_disk"
    cycle_id: str | None
    slot_utc: str
    http_requests: int = 0
    succeeded_products: int = 0
    failed_products: int = 0
    publications_created: int = 0
    bytes_raw: int = 0
    bytes_compressed: int = 0
    error_summary: str | None = None


class Collector:
    """Executa um ciclo único de coleta para os dois pontos e cinco produtos."""

    def __init__(
        self,
        repo: Repository,
        settings: Settings,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] = utc_now,
        sleep_fn: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.repo = repo
        self.settings = settings
        self.transport: HttpTransport = transport or UrllibTransport()
        self.clock = clock
        self.sleep_fn = sleep_fn
        self.rng = rng or random.Random()
        self.logger = logger or configure_logging(settings.log_dir)

    def _record_missing_gaps(
        self, state: dict[str, object], due_slot: datetime, detected_at: datetime
    ) -> None:
        last_slot_raw = state.get("last_slot_utc")
        if not last_slot_raw:
            return
        try:
            last_slot = parse_utc(str(last_slot_raw))
        except ValueError:
            return
        expected_next = last_slot + timedelta(hours=1)
        if due_slot > expected_next:
            gap_end = due_slot - timedelta(hours=1)
            self.repo.record_gap(
                start_utc=expected_next,
                end_utc=gap_end,
                reason="slot_missed_offline_or_unscheduled",
                detected_at_utc=detected_at,
            )
            _log_event(
                self.logger,
                "gap_recorded",
                startUtc=format_utc(expected_next),
                endUtc=format_utc(gap_end),
            )

    def run_once(
        self,
        trigger_type: str = "scheduled",
        points: tuple[str, ...] | None = None,
        owner_id: str | None = None,
    ) -> CollectResult:
        now_start = self.clock()
        due_slot = compute_due_slot_utc(now_start, self.settings.schedule_minute_utc)
        slot_str = format_utc(due_slot)
        exec_owner = owner_id or f"collector-{uuid.uuid4().hex[:10]}"

        # Checa espaço livre antes de iniciar escrita
        try:
            disk = self.repo.check_disk_space()
        except StorageError as exc:
            _log_event(self.logger, "disk_error", slotUtc=slot_str, error=str(exc))
            return CollectResult(
                outcome="skipped_disk",
                cycle_id=None,
                slot_utc=slot_str,
                error_summary=str(exc),
            )
        if not disk["ok"]:
            msg = (
                f"Espaço livre insuficiente ({disk['freeBytes']} bytes < "
                f"{disk['minFreeBytes']} bytes)."
            )
            _log_event(self.logger, "disk_full", slotUtc=slot_str, freeBytes=disk["freeBytes"])
            return CollectResult(
                outcome="skipped_disk",
                cycle_id=None,
                slot_utc=slot_str,
                error_summary=msg,
            )

        self.repo.migrate()
        self.repo.clear_quota_pause_if_expired(now_start)

        if not self.repo.acquire_lease(exec_owner, self.settings.lease_ttl_seconds, now_start):
            _log_event(self.logger, "lease_busy", slotUtc=slot_str)
            return CollectResult(
                outcome="skipped_locked",
                cycle_id=None,
                slot_utc=slot_str,
                error_summary="Outro coletor detém a trava ativa.",
            )

        try:
            state = self.repo.get_scheduler_state()
            paused_until_raw = state.get("quota_paused_until_utc")
            if paused_until_raw:
                paused_until = parse_utc(str(paused_until_raw))
                if paused_until > now_start:
                    msg = f"Pausa por cota ativa até {format_utc(paused_until)}."
                    _log_event(self.logger, "quota_paused", slotUtc=slot_str, until=format_utc(paused_until))
                    return CollectResult(
                        outcome="skipped_quota",
                        cycle_id=None,
                        slot_utc=slot_str,
                        error_summary=msg,
                    )

            target_points = points or POINT_IDS
            usage = self.repo.get_budget_usage(now_start)
            if (
                usage["dailyUsed"] >= self.settings.daily_request_limit
                or usage["monthlyUsed"] >= self.settings.monthly_request_limit
            ):
                msg = (
                    f"Orçamento HTTP atingido (diário {usage['dailyUsed']}/"
                    f"{self.settings.daily_request_limit}, mensal {usage['monthlyUsed']}/"
                    f"{self.settings.monthly_request_limit})."
                )
                _log_event(self.logger, "budget_exceeded", slotUtc=slot_str, **usage)
                return CollectResult(
                    outcome="skipped_budget",
                    cycle_id=None,
                    slot_utc=slot_str,
                    error_summary=msg,
                )

            self._record_missing_gaps(state, due_slot, now_start)

            cycle, created = self.repo.get_or_create_cycle(
                slot_utc=due_slot,
                started_at_utc=now_start,
                trigger_type=trigger_type,
                origin=ORIGIN_PROSPECTIVE_LIVE,
                config_version=CONFIG_VERSION,
            )
            cycle_id = str(cycle["id"])

            if not created and cycle["status"] == "complete":
                _log_event(self.logger, "slot_already_complete", cycleId=cycle_id, slotUtc=slot_str)
                return CollectResult(
                    outcome="skipped_done",
                    cycle_id=cycle_id,
                    slot_utc=slot_str,
                    succeeded_products=int(cycle["succeeded_products"]),
                )

            accepted_pairs = self.repo.get_accepted_pairs_for_cycle(cycle_id)
            all_pairs = [(p, prod) for p in target_points for prod in ALL_PRODUCTS]
            pending_pairs = [pair for pair in all_pairs if pair not in accepted_pairs]

            if not pending_pairs:
                return CollectResult(
                    outcome="skipped_done",
                    cycle_id=cycle_id,
                    slot_utc=slot_str,
                    succeeded_products=len(accepted_pairs),
                )

            quota_stop_event = threading.Event()
            quota_pause_info: dict[str, object] = {}
            counters_lock = threading.Lock()
            http_count = 0
            raw_bytes_total = 0
            comp_bytes_total = 0
            failed_pairs: list[tuple[str, str, str]] = []
            cycle_start_mono = time.monotonic()

            def _fetch_one(point_id: str, product: str) -> None:
                nonlocal http_count, raw_bytes_total, comp_bytes_total
                if quota_stop_event.is_set():
                    failed_pairs.append((point_id, product, "quota_paused"))
                    return
                if time.monotonic() - cycle_start_mono > self.settings.global_cycle_timeout_seconds:
                    failed_pairs.append((point_id, product, "global_timeout"))
                    return

                url = build_open_meteo_url(point_id, product, self.settings.open_meteo_endpoint)
                safe_url = sanitize_url(url)
                max_attempts = 1 + self.settings.max_retries

                for attempt_num in range(1, max_attempts + 1):
                    if quota_stop_event.is_set():
                        failed_pairs.append((point_id, product, "quota_paused"))
                        return

                    req_start_dt = self.clock()
                    t0 = time.monotonic()
                    resp: HttpResponse | None = None
                    exc_type: str | None = None
                    exc_msg: str | None = None

                    try:
                        resp = self.transport.get(url, timeout_seconds=self.settings.request_timeout_seconds)
                    except (TimeoutError, urllib.error.URLError, OSError) as exc:
                        exc_type = "timeout" if isinstance(exc, TimeoutError) else "network_error"
                        exc_msg = str(exc)

                    duration_ms = max(0, int((time.monotonic() - t0) * 1000))
                    req_end_dt = self.clock()

                    with counters_lock:
                        http_count += 1
                    self.repo.record_budget_event(
                        at_utc=req_end_dt,
                        cycle_id=cycle_id,
                        point_id=point_id,
                        product=product,
                        http_status=resp.status_code if resp else None,
                    )

                    # Falha de rede ou timeout
                    if resp is None:
                        retry_at = None
                        if attempt_num < max_attempts:
                            backoff = (0.5 * attempt_num) + self.rng.uniform(0.05, 0.25)
                            retry_at = req_end_dt + timedelta(seconds=backoff)
                        self.repo.record_attempt(
                            cycle_id=cycle_id,
                            point_id=point_id,
                            product=product,
                            attempt_number=attempt_num,
                            started_at_utc=req_start_dt,
                            finished_at_utc=req_end_dt,
                            http_status=None,
                            duration_ms=duration_ms,
                            status="failed",
                            sanitized_url=safe_url,
                            error_type=exc_type,
                            error_message=exc_msg,
                            next_retry_at_utc=retry_at,
                        )
                        if attempt_num < max_attempts:
                            self.sleep_fn(backoff)
                            continue
                        failed_pairs.append((point_id, product, f"{exc_type}: {exc_msg}"))
                        return

                    # HTTP 429 — pausa persistente imediata
                    if resp.status_code == 429:
                        ra_sec = parse_retry_after_seconds(
                            resp.headers.get("retry-after"), now_utc=req_end_dt
                        )
                        pause_sec = ra_sec if ra_sec is not None else self.settings.default_quota_pause_seconds
                        pause_until = req_end_dt + timedelta(seconds=pause_sec)
                        reason = f"HTTP 429 (Retry-After={pause_sec}s)"
                        self.repo.record_attempt(
                            cycle_id=cycle_id,
                            point_id=point_id,
                            product=product,
                            attempt_number=attempt_num,
                            started_at_utc=req_start_dt,
                            finished_at_utc=req_end_dt,
                            http_status=429,
                            duration_ms=duration_ms,
                            status="quota_paused",
                            sanitized_url=safe_url,
                            error_type="rate_limit",
                            error_message=reason,
                            retry_after_seconds=pause_sec,
                            next_retry_at_utc=pause_until,
                        )
                        with counters_lock:
                            quota_pause_info["until"] = pause_until
                            quota_pause_info["reason"] = reason
                        quota_stop_event.set()
                        failed_pairs.append((point_id, product, reason))
                        return

                    # HTTP 400 — não repetir automaticamente
                    if resp.status_code == 400:
                        msg = f"HTTP 400 Bad Request em {product}"
                        self.repo.record_attempt(
                            cycle_id=cycle_id,
                            point_id=point_id,
                            product=product,
                            attempt_number=attempt_num,
                            started_at_utc=req_start_dt,
                            finished_at_utc=req_end_dt,
                            http_status=400,
                            duration_ms=duration_ms,
                            status="failed",
                            sanitized_url=safe_url,
                            error_type="bad_request",
                            error_message=msg,
                        )
                        failed_pairs.append((point_id, product, msg))
                        return

                    # HTTP 5xx — até 1 retry com backoff + jitter
                    if 500 <= resp.status_code <= 599:
                        msg = f"HTTP {resp.status_code} em {product}"
                        backoff = (0.5 * attempt_num) + self.rng.uniform(0.05, 0.25)
                        retry_at = req_end_dt + timedelta(seconds=backoff) if attempt_num < max_attempts else None
                        self.repo.record_attempt(
                            cycle_id=cycle_id,
                            point_id=point_id,
                            product=product,
                            attempt_number=attempt_num,
                            started_at_utc=req_start_dt,
                            finished_at_utc=req_end_dt,
                            http_status=resp.status_code,
                            duration_ms=duration_ms,
                            status="failed",
                            sanitized_url=safe_url,
                            error_type="server_error",
                            error_message=msg,
                            next_retry_at_utc=retry_at,
                        )
                        if attempt_num < max_attempts:
                            self.sleep_fn(backoff)
                            continue
                        failed_pairs.append((point_id, product, msg))
                        return

                    # Outros códigos não-2xx
                    if not (200 <= resp.status_code < 300):
                        msg = f"HTTP {resp.status_code} em {product}"
                        self.repo.record_attempt(
                            cycle_id=cycle_id,
                            point_id=point_id,
                            product=product,
                            attempt_number=attempt_num,
                            started_at_utc=req_start_dt,
                            finished_at_utc=req_end_dt,
                            http_status=resp.status_code,
                            duration_ms=duration_ms,
                            status="failed",
                            sanitized_url=safe_url,
                            error_type="http_error",
                            error_message=msg,
                        )
                        failed_pairs.append((point_id, product, msg))
                        return

                    # HTTP 2xx: valida fora da transação e persiste em transação atômica
                    validation = validate_open_meteo_payload(resp.body, product, req_end_dt)
                    if not validation.ok:
                        err_msg = "; ".join(validation.issues[:3])
                        self.repo.record_attempt(
                            cycle_id=cycle_id,
                            point_id=point_id,
                            product=product,
                            attempt_number=attempt_num,
                            started_at_utc=req_start_dt,
                            finished_at_utc=req_end_dt,
                            http_status=resp.status_code,
                            duration_ms=duration_ms,
                            status="failed",
                            sanitized_url=safe_url,
                            error_type="contract_error",
                            error_message=err_msg,
                        )
                        failed_pairs.append((point_id, product, err_msg))
                        return

                    attempt_id = self.repo.record_attempt(
                        cycle_id=cycle_id,
                        point_id=point_id,
                        product=product,
                        attempt_number=attempt_num,
                        started_at_utc=req_start_dt,
                        finished_at_utc=req_end_dt,
                        http_status=resp.status_code,
                        duration_ms=duration_ms,
                        status="ok",
                        sanitized_url=safe_url,
                    )

                    # Renova trava e valida propriedade antes de gravar
                    save_now = self.clock()
                    self.repo.renew_lease(exec_owner, self.settings.lease_ttl_seconds, save_now)
                    _, _, r_len, c_added = self.repo.save_product_snapshot(
                        cycle_id=cycle_id,
                        point_id=point_id,
                        product=product,
                        attempt_id=attempt_id,
                        raw_body=resp.body,
                        media_type=resp.media_type,
                        fetched_at_utc=req_end_dt,
                        validation=validation,
                        owner_id=exec_owner,
                        now_utc=save_now,
                    )
                    with counters_lock:
                        raw_bytes_total += r_len
                        comp_bytes_total += c_added
                    _log_event(
                        self.logger,
                        "product_saved",
                        cycleId=cycle_id,
                        pointId=point_id,
                        product=product,
                        status=validation.status,
                        durationMs=duration_ms,
                        hours=len(validation.hours),
                        rawBytes=r_len,
                    )
                    return

            # Execução com concorrência limitada
            with ThreadPoolExecutor(max_workers=self.settings.concurrency) as pool:
                futures = [pool.submit(_fetch_one, pt, pr) for pt, pr in pending_pairs]
                for fut in as_completed(futures):
                    fut.result()  # Propaga LeaseLostError/StorageError se ocorrer

            if quota_pause_info:
                self.repo.set_quota_pause(
                    paused_until_utc=quota_pause_info["until"],  # type: ignore[arg-type]
                    reason=str(quota_pause_info["reason"]),
                    owner_id=exec_owner,
                )

            # Finaliza publicação por ponto somente APÓS validação e persistência
            final_accepted = self.repo.get_accepted_pairs_for_cycle(cycle_id)
            pubs_created = 0
            for pt_id in target_points:
                has_any = any(p == pt_id for p, _ in final_accepted)
                if not has_any:
                    continue
                pub_now = self.clock()
                pub = self.repo.create_publication(
                    cycle_id=cycle_id,
                    point_id=pt_id,
                    available_at_utc=pub_now,
                    origin=ORIGIN_PROSPECTIVE_LIVE,
                    owner_id=exec_owner,
                )
                if pub is not None:
                    pubs_created += 1
                    _log_event(
                        self.logger,
                        "publication_created",
                        cycleId=cycle_id,
                        pointId=pt_id,
                        publicationId=pub["id"],
                        status=pub["status"],
                        modelsReceived=pub["modelsReceived"],
                    )

            total_expected = len(all_pairs)
            succeeded_count = sum(1 for pair in all_pairs if pair in final_accepted)
            failed_count = max(0, total_expected - succeeded_count)

            if succeeded_count == total_expected:
                cycle_status = "complete"
                outcome = "completed"
            elif succeeded_count > 0:
                cycle_status = "partial"
                outcome = "partial"
            else:
                cycle_status = "failed"
                outcome = "failed"

            err_summary = (
                "; ".join(f"{pt}/{pr}: {msg}" for pt, pr, msg in failed_pairs[:5])
                if failed_pairs
                else None
            )
            finished_at = self.clock()
            total_ms = max(0, int((finished_at - now_start).total_seconds() * 1000))

            self.repo.update_cycle_summary(
                cycle_id=cycle_id,
                status=cycle_status,
                finished_at_utc=finished_at,
                duration_ms=total_ms,
                http_requests=http_count,
                succeeded_products=succeeded_count,
                failed_products=failed_count,
                bytes_raw=raw_bytes_total,
                bytes_compressed=comp_bytes_total,
                error_summary=err_summary,
                slot_utc=slot_str if cycle_status in ("complete", "partial") else None,
                owner_id=exec_owner,
            )
            _log_event(
                self.logger,
                "cycle_finished",
                cycleId=cycle_id,
                slotUtc=slot_str,
                status=cycle_status,
                httpRequests=http_count,
                succeeded=succeeded_count,
                failed=failed_count,
                publications=pubs_created,
                durationMs=total_ms,
            )
            return CollectResult(
                outcome=outcome,
                cycle_id=cycle_id,
                slot_utc=slot_str,
                http_requests=http_count,
                succeeded_products=succeeded_count,
                failed_products=failed_count,
                publications_created=pubs_created,
                bytes_raw=raw_bytes_total,
                bytes_compressed=comp_bytes_total,
                error_summary=err_summary,
            )
        except LeaseLostError as exc:
            _log_event(self.logger, "lease_lost", slotUtc=slot_str, error=str(exc))
            return CollectResult(
                outcome="skipped_locked",
                cycle_id=None,
                slot_utc=slot_str,
                error_summary=str(exc),
            )
        finally:
            self.repo.release_lease(exec_owner)
