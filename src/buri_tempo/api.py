"""API HTTP local somente leitura (/api/v1) usando apenas biblioteca padrão do Python.

Garantia arquitetural: nenhuma rota GET dispara chamadas externas ao Open-Meteo.
"""

from __future__ import annotations

import json
import mimetypes
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from buri_tempo import APP_VERSION, SCHEMA_VERSION
from buri_tempo.alerts import AlertValidationError, AlertsService
from buri_tempo.archive import (
    ArchiveConflictError,
    ArchiveService,
    ArchiveValidationError,
)
from buri_tempo.climate import ClimateService, ClimateValidationError
from buri_tempo.config import POINTS, PRODUCTS, Settings
from buri_tempo.ml import MlConflictError, MlService, MlValidationError
from buri_tempo.rain_diary import RainDiaryService, RainDiaryValidationError
from buri_tempo.remote import RemoteService, RemoteValidationError
from buri_tempo.stations import (
    StationConflictError,
    StationService,
    StationValidationError,
)
from buri_tempo.verification import (
    VerificationService,
    VerificationValidationError,
)
from buri_tempo.storage import Repository
from buri_tempo.time_utils import parse_utc, utc_now


def _json_error(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


def _resolve_origin(origin: str | None, allowed: tuple[str, ...]) -> str | None:
    if not origin:
        return None
    if origin in allowed:
        return origin
    return None


def make_handler(
    repo: Repository,
    settings: Settings,
    clock: Callable[[], Any] = utc_now,
) -> type[BaseHTTPRequestHandler]:
    """Cria classe handler ligada a um Repository e Settings específicos."""

    class BuriTempoHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            # Evita poluir stdout com logs padrão não estruturados
            return

        def _send_cors_headers(self) -> None:
            origin = self.headers.get("Origin")
            allowed = _resolve_origin(origin, settings.cors_origins)
            if allowed:
                self.send_header("Access-Control-Allow-Origin", allowed)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, HEAD, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Idempotency-Key")

        def _send_text(self, status: int, body_text: str, content_type: str, filename: str | None = None) -> None:
            body = body_text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self._send_cors_headers()
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            length_raw = self.headers.get("Content-Length") or "0"
            try:
                length = int(length_raw)
            except ValueError as exc:
                raise ArchiveValidationError("Cabeçalho Content-Length inválido.") from exc
            if length < 0 or length > 2 * 1024 * 1024:
                raise ArchiveValidationError("Corpo da requisição excede o limite permitido.")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ArchiveValidationError("Corpo JSON inválido.") from exc
            if not isinstance(data, dict):
                raise ArchiveValidationError("Corpo JSON deve ser um objeto.")
            return data

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_cors_headers()
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            origin = self.headers.get("Origin")
            if origin and _resolve_origin(origin, settings.cors_origins) is None:
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    _json_error("ORIGIN_NOT_ALLOWED", "Origem CORS não autorizada."),
                )
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path.rstrip("/") or "/"
            is_archive = path.startswith("/api/v1/archive/")
            is_station_import = path in ("/api/v1/station-imports/preview", "/api/v1/station-imports")
            is_verification_run = path == "/api/v1/verification/runs"
            is_ml_post = path.startswith("/api/v1/ml/")
            is_alert_post = path in ("/api/v1/alerts/evaluate", "/api/v1/alert-preferences", "/api/v1/push/subscriptions")
            is_rain_diary = path == "/api/v1/rain-diary"
            if not is_rain_diary and not is_archive and not is_station_import and not is_verification_run and not is_ml_post and not is_alert_post:
                self._send_json(
                    HTTPStatus.METHOD_NOT_ALLOWED,
                    _json_error("METHOD_NOT_ALLOWED", "A API operacional é somente leitura (apenas GET)."),
                )
                return

            origin = self.headers.get("Origin")
            if origin and _resolve_origin(origin, settings.cors_origins) is None:
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    _json_error("ORIGIN_NOT_ALLOWED", "Origem CORS não autorizada para escrita local."),
                )
                return

            if is_rain_diary:
                try:
                    body = self._read_json_body()
                    if "mm" not in body:
                        raise RainDiaryValidationError("Campo 'mm' obrigatório (use null para remover).")
                    self._send_json(
                        HTTPStatus.OK,
                        RainDiaryService(repo).save_reading(
                            str(body.get("pointId") or ""), str(body.get("date") or ""), body["mm"], now_utc=clock()
                        ),
                    )
                except (RainDiaryValidationError, ArchiveValidationError) as exc:
                    self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, _json_error("INVALID_RAIN_READING", str(exc)))
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        _json_error("INTERNAL_ERROR", "Erro interno ao salvar a leitura."),
                    )
                return

            if is_alert_post:
                a_svc = AlertsService(repo=repo)
                try:
                    body = self._read_json_body()
                    if path == "/api/v1/alerts/evaluate":
                        self._send_json(HTTPStatus.OK, a_svc.evaluate(point_id=body.get("pointId"), now_utc=clock()))
                        return
                    if path == "/api/v1/alert-preferences":
                        self._send_json(HTTPStatus.OK, a_svc.update_preferences(body))
                        return
                    if path == "/api/v1/push/subscriptions":
                        sub = a_svc.register_push_subscription(str(body.get("endpoint") or ""), label=str(body.get("label") or "Navegador local"))
                        self._send_json(HTTPStatus.CREATED, {"subscription": sub, "pushEnabled": False})
                        return
                except AlertValidationError as exc:
                    self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, _json_error("INVALID_ALERT_REQUEST", str(exc)))
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _json_error("INTERNAL_ERROR", "Erro interno no serviço de avisos."))
                    return

            if is_ml_post:
                ml_svc = MlService(repo=repo)
                try:
                    body = self._read_json_body()
                    if path == "/api/v1/ml/experiments":
                        exp, model = ml_svc.run_experiment(body)
                        self._send_json(HTTPStatus.CREATED, {"experiment": exp, "model": model})
                        return
                    if path.startswith("/api/v1/ml/models/") and path.endswith("/shadow"):
                        mid = path[len("/api/v1/ml/models/"):-len("/shadow")].strip("/")
                        dep, model = ml_svc.start_shadow(mid)
                        self._send_json(HTTPStatus.OK, {"deployment": dep, "model": model})
                        return
                    if path.startswith("/api/v1/ml/models/") and path.endswith("/activate"):
                        mid = path[len("/api/v1/ml/models/"):-len("/activate")].strip("/")
                        dep, model = ml_svc.activate_model(
                            mid, authorized=bool(body.get("authorized", False)), note=body.get("note")
                        )
                        self._send_json(HTTPStatus.OK, {"deployment": dep, "model": model})
                        return
                    if path.startswith("/api/v1/ml/deployments/") and path.endswith("/rollback"):
                        did = path[len("/api/v1/ml/deployments/"):-len("/rollback")].strip("/")
                        dep, model = ml_svc.rollback_deployment(
                            did, reason=str(body.get("reason") or "Reversão solicitada pelo operador.")
                        )
                        self._send_json(HTTPStatus.OK, {"deployment": dep, "model": model})
                        return
                    self._send_json(HTTPStatus.NOT_FOUND, _json_error("NOT_FOUND", "Rota POST de ML não encontrada."))
                    return
                except MlValidationError as exc:
                    self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, _json_error("INVALID_ML_REQUEST", str(exc)))
                    return
                except MlConflictError as exc:
                    self._send_json(HTTPStatus.CONFLICT, _json_error("ML_STATE_CONFLICT", str(exc)))
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _json_error("INTERNAL_ERROR", "Erro interno no serviço de IA local."))
                    return

            if is_verification_run:
                v_svc = VerificationService(repo=repo)
                try:
                    body = self._read_json_body()
                    run = v_svc.create_run(body)
                    self._send_json(HTTPStatus.CREATED, {"run": run})
                    return
                except VerificationValidationError as exc:
                    self._send_json(
                        HTTPStatus.UNPROCESSABLE_ENTITY,
                        _json_error("INVALID_VERIFICATION_REQUEST", str(exc)),
                    )
                    return
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        _json_error("INTERNAL_ERROR", "Erro interno ao executar verificação local."),
                    )
                    return

            if is_station_import:
                st_svc = StationService(repo=repo)
                try:
                    body = self._read_json_body()
                    if path == "/api/v1/station-imports/preview":
                        self._send_json(HTTPStatus.OK, st_svc.preview_import(body))
                        return
                    dry_run = bool(body.get("dryRun", False))
                    idem = self.headers.get("Idempotency-Key") or body.get("idempotencyKey")
                    batch, created = st_svc.run_import(
                        body, idempotency_key=str(idem) if idem else None, dry_run=dry_run
                    )
                    status_code = HTTPStatus.OK if dry_run else HTTPStatus.ACCEPTED
                    self._send_json(
                        status_code,
                        {
                            "importBatch": batch,
                            "created": created,
                            "summary": {
                                "totalRows": batch["totalRows"],
                                "validRows": batch["validRows"],
                                "suspectRows": batch["suspectRows"],
                                "invalidRows": batch["invalidRows"],
                                "missingRows": batch["missingRows"],
                                "pendingRows": batch["pendingRows"],
                                "duplicateRows": batch["duplicateRows"],
                                "revisedRows": batch["revisedRows"],
                            },
                        },
                    )
                    return
                except StationValidationError as exc:
                    self._send_json(
                        HTTPStatus.UNPROCESSABLE_ENTITY,
                        _json_error("INVALID_STATION_IMPORT", str(exc)),
                    )
                    return
                except StationConflictError as exc:
                    self._send_json(
                        HTTPStatus.CONFLICT,
                        _json_error("STATION_IMPORT_CONFLICT", str(exc)),
                    )
                    return
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        _json_error("INTERNAL_ERROR", "Erro interno na importação de estação."),
                    )
                    return

            archive_svc = ArchiveService(repo=repo, settings=settings)
            try:
                body = self._read_json_body()
                if path == "/api/v1/archive/plans/preview":
                    preview = archive_svc.preview_plan(body, now_utc=clock())
                    self._send_json(HTTPStatus.OK, preview)
                    return

                if path == "/api/v1/archive/jobs":
                    idem = self.headers.get("Idempotency-Key") or body.get("idempotencyKey")
                    job, created = archive_svc.create_job(
                        body, idempotency_key=str(idem) if idem else None, now_utc=clock()
                    )
                    self._send_json(HTTPStatus.ACCEPTED, {"job": job, "created": created})
                    return

                if path.startswith("/api/v1/archive/jobs/"):
                    parts = path[len("/api/v1/archive/jobs/"):].split("/")
                    if len(parts) == 2 and parts[1] in ("pause", "resume", "cancel"):
                        job = archive_svc.transition_job(parts[0], parts[1], now_utc=clock())
                        self._send_json(HTTPStatus.OK, {"job": job})
                        return

                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    _json_error("NOT_FOUND", "Rota POST de arquivo não encontrada."),
                )
            except ArchiveValidationError as exc:
                self._send_json(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    _json_error("INVALID_ARCHIVE_REQUEST", str(exc)),
                )
            except ArchiveConflictError as exc:
                self._send_json(
                    HTTPStatus.CONFLICT,
                    _json_error("ARCHIVE_STATE_CONFLICT", str(exc)),
                )
            except Exception:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    _json_error("INTERNAL_ERROR", "Erro interno no serviço de arquivo histórico."),
                )

        def do_PUT(self) -> None:  # noqa: N802
            self.do_POST()

        def do_DELETE(self) -> None:  # noqa: N802
            self.do_POST()

        def do_PATCH(self) -> None:  # noqa: N802
            self.do_POST()

        def do_HEAD(self) -> None:  # noqa: N802
            self.do_GET()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)

            try:
                if path.startswith("/api/"):
                    self._handle_api(path, query)
                    return
                self._handle_static(path)
            except ValueError as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    _json_error("INVALID_PARAMETER", str(exc)),
                )
            except Exception:
                # Nunca vaza stack trace ou caminhos locais
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    _json_error("INTERNAL_ERROR", "Erro interno ao consultar o arquivo local."),
                )

        def _query_one(self, query: dict[str, list[str]], key: str) -> str | None:
            vals = query.get(key)
            if not vals:
                return None
            return vals[0].strip()

        def _require_point(self, query: dict[str, list[str]]) -> str:
            point_id = self._query_one(query, "point") or "buri-sede"
            if point_id not in POINTS:
                raise ValueError("Parâmetro 'point' inválido. Use 'buri-sede' ou 'aracacu'.")
            return point_id

        def _handle_api(self, path: str, query: dict[str, list[str]]) -> None:
            now = clock()

            # 1. /api/v1/health
            if path == "/api/v1/health":
                db_info = repo.db_info()
                collector_status = repo.get_collector_status(
                    now_utc=now,
                    schedule_minute_utc=settings.schedule_minute_utc,
                    daily_limit=settings.daily_request_limit,
                    monthly_limit=settings.monthly_request_limit,
                )
                last_cyc = collector_status["lastCycle"]
                by_pt = collector_status["byPoint"]
                last_successes = [
                    v["lastSuccessAtUtc"] for v in by_pt.values() if v["lastSuccessAtUtc"]
                ]
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": bool(db_info["ok"]),
                        "service": "buri-tempo-api",
                        "version": APP_VERSION,
                        "schemaVersion": SCHEMA_VERSION,
                        "db": db_info,
                        "collector": {
                            "state": collector_status["state"],
                            "lastSlotUtc": last_cyc["slotUtc"] if last_cyc else None,
                            "lastSuccessAtUtc": max(last_successes) if last_successes else None,
                            "quotaPausedUntilUtc": collector_status["quotaPausedUntilUtc"],
                        },
                    },
                )
                return

            # 2. /api/v1/points
            if path == "/api/v1/points":
                items = [
                    {
                        "id": p.id,
                        "name": p.name,
                        "shortName": p.short_name,
                        "latitude": p.latitude,
                        "longitude": p.longitude,
                        "timezone": p.timezone,
                        "cadastralRef": p.cadastral_ref,
                        "altCadastralRefs": list(p.alt_cadastral_refs),
                        "configVersion": p.config_version,
                    }
                    for p in POINTS.values()
                ]
                self._send_json(HTTPStatus.OK, {"items": items})
                return

            # 3. /api/v1/forecast/latest (e alias /api/v1/forecast)
            if path in ("/api/v1/forecast/latest", "/api/v1/forecast"):
                point_id = self._require_point(query)
                pub = repo.get_latest_publication(point_id)
                latest_cycle = repo.get_latest_cycle_brief()
                if pub is None:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        _json_error(
                            "NO_PUBLICATION",
                            "Nenhuma publicação disponível localmente para este ponto.",
                        ),
                    )
                    return
                avail_dt = parse_utc(pub["availableAtUtc"])
                age_min = (now - avail_dt).total_seconds() / 60.0
                if age_min <= 75:
                    freshness = "fresh"
                elif age_min <= 180:
                    freshness = "pending_refresh"
                else:
                    freshness = "stale"
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "pointId": point_id,
                        "origin": pub["origin"],
                        "publication": pub,
                        "latestAttempt": latest_cycle,
                        "freshness": freshness,
                    },
                )
                return

            # 4. /api/v1/forecast/as-of
            if path == "/api/v1/forecast/as-of":
                point_id = self._require_point(query)
                at_raw = self._query_one(query, "at")
                if not at_raw:
                    raise ValueError("Parâmetro obrigatório 'at' (ISO 8601 UTC) ausente.")
                at_dt = parse_utc(at_raw)
                pub = repo.get_publication_as_of(point_id, at_dt)
                if pub is None:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        _json_error(
                            "BEFORE_ARCHIVE_START",
                            "Nenhuma publicação disponível até o instante informado.",
                        ),
                    )
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "pointId": point_id,
                        "asOfUtc": at_raw,
                        "origin": pub["origin"],
                        "publication": pub,
                    },
                )
                return

            # 5. /api/v1/history
            if path == "/api/v1/history":
                point_id = self._require_point(query)
                limit_raw = self._query_one(query, "limit")
                limit = int(limit_raw) if limit_raw is not None else 24
                if limit < 1 or limit > 100:
                    raise ValueError("Parâmetro 'limit' deve estar entre 1 e 100.")
                cursor = self._query_one(query, "cursor")
                data = repo.list_history(point_id=point_id, limit=limit, cursor=cursor)
                self._send_json(HTTPStatus.OK, data)
                return

            # 6. /api/v1/publications/{id} e /api/v1/publications/{id}/export
            if path.startswith("/api/v1/publications/"):
                rest = path[len("/api/v1/publications/"):]
                is_export = False
                if rest.endswith("/export"):
                    pub_id = rest[: -len("/export")].strip("/")
                    is_export = True
                else:
                    pub_id = rest.strip("/")
                if not pub_id or "/" in pub_id:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        _json_error("PUBLICATION_NOT_FOUND", "Identificador de publicação inválido."),
                    )
                    return
                pub = repo.get_publication(pub_id, include_raw=is_export)
                if pub is None:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        _json_error("PUBLICATION_NOT_FOUND", "Publicação não encontrada."),
                    )
                    return
                self._send_json(HTTPStatus.OK, pub)
                return

            # 7. /api/v1/revisions
            if path == "/api/v1/revisions":
                point_id = self._require_point(query)
                product = self._query_one(query, "product") or "gfs_global"
                if product not in PRODUCTS:
                    raise ValueError("Parâmetro 'product' inválido.")
                valid_raw = self._query_one(query, "valid_at")
                if not valid_raw:
                    raise ValueError("Parâmetro obrigatório 'valid_at' (ISO 8601 UTC) ausente.")
                valid_dt = parse_utc(valid_raw)
                data = repo.get_revisions(point_id=point_id, product=product, valid_at_utc=valid_dt)
                self._send_json(HTTPStatus.OK, data)
                return

            # 8. /api/v1/collector/status (e alias /api/v1/collector)
            if path in ("/api/v1/collector/status", "/api/v1/collector"):
                status_data = repo.get_collector_status(
                    now_utc=now,
                    schedule_minute_utc=settings.schedule_minute_utc,
                    daily_limit=settings.daily_request_limit,
                    monthly_limit=settings.monthly_request_limit,
                )
                self._send_json(HTTPStatus.OK, status_data)
                return

            # 9. Rotas GET somente leitura do Arquivo Histórico (Etapa 03)
            if path.startswith("/api/v1/archive/"):
                self._handle_archive_get(path, query)
                return

            # 10. Rotas GET somente leitura de Estações e Medições (Etapa 04)
            if (
                path == "/api/v1/stations"
                or path.startswith("/api/v1/stations/")
                or path == "/api/v1/station-imports"
                or path.startswith("/api/v1/station-imports/")
                or path.startswith("/api/v1/observations/")
            ):
                self._handle_stations_get(path, query)
                return

            # 11. Rotas GET somente leitura de Verificação de Precisão (Etapa 05)
            if path.startswith("/api/v1/verification/"):
                self._handle_verification_get(path, query)
                return

            # 12. Rotas GET somente leitura de IA Local (Etapa 06)
            if path.startswith("/api/v1/ml/"):
                self._handle_ml_get(path, query)
                return

            # 13. Rotas GET somente leitura de Radar/Satélite/Nowcasting (Etapa 07)
            if path.startswith("/api/v1/remote/"):
                self._handle_remote_get(path, query)
                return

            # 14. Rotas GET somente leitura de Avisos e Push (Etapa 08)
            if path in ("/api/v1/alerts", "/api/v1/alert-rules", "/api/v1/alert-preferences", "/api/v1/push/status", "/api/v1/push/subscriptions"):
                a_svc = AlertsService(repo=repo)
                if path == "/api/v1/alerts":
                    lim = int(self._query_one(query, "limit") or 50)
                    self._send_json(HTTPStatus.OK, a_svc.list_alerts(point_id=self._query_one(query, "point"), limit=lim))
                elif path == "/api/v1/alert-rules":
                    self._send_json(HTTPStatus.OK, a_svc.get_rules())
                elif path == "/api/v1/alert-preferences":
                    self._send_json(HTTPStatus.OK, a_svc.get_preferences())
                elif path == "/api/v1/push/status":
                    self._send_json(HTTPStatus.OK, a_svc.get_push_status())
                else:
                    self._send_json(HTTPStatus.OK, a_svc.list_push_subscriptions())
                return

            # Diário de chuva
            if path == "/api/v1/rain-diary":
                self._send_json(HTTPStatus.OK, RainDiaryService(repo).get_diary(self._require_point(query)))
                return

            # 15. Rotas GET somente leitura de Tendências Climáticas (Etapa 09)
            if path.startswith("/api/v1/climate/"):
                c_svc = ClimateService(repo=repo)
                pt = self._query_one(query, "point") or "buri-sede"
                try:
                    if path == "/api/v1/climate/sources":
                        self._send_json(HTTPStatus.OK, c_svc.get_sources())
                    elif path == "/api/v1/climate/status":
                        self._send_json(HTTPStatus.OK, c_svc.get_status(point_id=pt))
                    elif path == "/api/v1/climate/outlooks":
                        self._send_json(HTTPStatus.OK, c_svc.get_outlooks(point_id=pt, horizon=self._query_one(query, "horizon") or "monthly"))
                    elif path == "/api/v1/climate/baseline":
                        self._send_json(HTTPStatus.OK, c_svc.get_baseline(point_id=pt))
                    elif path == "/api/v1/climate/verification":
                        self._send_json(HTTPStatus.OK, c_svc.get_verification(point_id=pt))
                    elif path == "/api/v1/climate/bulletins":
                        self._send_json(HTTPStatus.OK, c_svc.get_bulletins(point_id=pt))
                    else:
                        self._send_json(HTTPStatus.NOT_FOUND, _json_error("NOT_FOUND", "Rota climática não encontrada."))
                except ClimateValidationError as exc:
                    self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, _json_error("INVALID_CLIMATE_REQUEST", str(exc)))
                return

            self._send_json(
                HTTPStatus.NOT_FOUND,
                _json_error("NOT_FOUND", "Rota da API não encontrada."),
            )

        def _handle_remote_get(self, path: str, query: dict[str, list[str]]) -> None:
            r_svc = RemoteService(repo=repo)
            try:
                pt = self._query_one(query, "point") or "buri-sede"
                if path == "/api/v1/remote/sources":
                    self._send_json(HTTPStatus.OK, r_svc.get_sources())
                    return
                if path == "/api/v1/remote/status":
                    self._send_json(HTTPStatus.OK, r_svc.get_status(point_id=pt, now_utc=clock()))
                    return
                if path == "/api/v1/remote/frames":
                    lim_raw = self._query_one(query, "limit")
                    self._send_json(HTTPStatus.OK, r_svc.list_frames(source_id=self._query_one(query, "source"), limit=int(lim_raw) if lim_raw else 20))
                    return
                if path == "/api/v1/remote/sample":
                    fid = self._query_one(query, "frame_id") or ""
                    rad = float(self._query_one(query, "radius_km") or 25.0)
                    self._send_json(HTTPStatus.OK, r_svc.get_sample(frame_id=fid, point_id=pt, radius_km=rad))
                    return
                if path == "/api/v1/remote/timeline":
                    rad = float(self._query_one(query, "radius_km") or 25.0)
                    lim = int(self._query_one(query, "limit") or 12)
                    self._send_json(HTTPStatus.OK, r_svc.get_timeline(point_id=pt, radius_km=rad, limit=lim))
                    return
                if path == "/api/v1/remote/nowcasts":
                    meth = self._query_one(query, "method") or "translation"
                    self._send_json(HTTPStatus.OK, r_svc.get_nowcasts(point_id=pt, method=meth, decision_utc=clock()))
                    return
                if path == "/api/v1/remote/arrival":
                    rad = float(self._query_one(query, "radius_km") or 10.0)
                    self._send_json(HTTPStatus.OK, r_svc.get_arrival(point_id=pt, radius_km=rad, decision_utc=clock()))
                    return
                if path == "/api/v1/remote/verification":
                    meth = self._query_one(query, "method") or "translation"
                    self._send_json(HTTPStatus.OK, r_svc.get_verification(point_id=pt, method=meth))
                    return
                self._send_json(HTTPStatus.NOT_FOUND, _json_error("NOT_FOUND", "Rota de sensoriamento remoto não encontrada."))
            except RemoteValidationError as exc:
                self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, _json_error("INVALID_REMOTE_REQUEST", str(exc)))

        def _handle_ml_get(self, path: str, query: dict[str, list[str]]) -> None:
            ml_svc = MlService(repo=repo)
            try:
                if path == "/api/v1/ml/readiness":
                    self._send_json(HTTPStatus.OK, ml_svc.get_readiness(point_id=self._query_one(query, "point") or "buri-sede"))
                    return
                if path == "/api/v1/ml/experiments":
                    lim_raw = self._query_one(query, "limit")
                    self._send_json(HTTPStatus.OK, ml_svc.list_experiments(limit=int(lim_raw) if lim_raw else 25))
                    return
                if path.startswith("/api/v1/ml/experiments/"):
                    exp_id = path[len("/api/v1/ml/experiments/"):].strip("/")
                    exp = ml_svc.get_experiment(exp_id)
                    if exp is None:
                        self._send_json(HTTPStatus.NOT_FOUND, _json_error("EXPERIMENT_NOT_FOUND", "Experimento não encontrado."))
                        return
                    self._send_json(HTTPStatus.OK, exp)
                    return
                if path == "/api/v1/ml/models":
                    self._send_json(
                        HTTPStatus.OK,
                        ml_svc.list_models(point_id=self._query_one(query, "point"), variable=self._query_one(query, "variable")),
                    )
                    return
                if path.startswith("/api/v1/ml/models/"):
                    mid = path[len("/api/v1/ml/models/"):].strip("/")
                    mod = ml_svc.get_model(mid)
                    if mod is None:
                        self._send_json(HTTPStatus.NOT_FOUND, _json_error("MODEL_NOT_FOUND", "Modelo não encontrado."))
                        return
                    self._send_json(HTTPStatus.OK, mod)
                    return
                if path == "/api/v1/ml/predictions":
                    lim_raw = self._query_one(query, "limit")
                    self._send_json(HTTPStatus.OK, ml_svc.list_predictions(model_id=self._query_one(query, "model_id"), limit=int(lim_raw) if lim_raw else 50))
                    return
                if path == "/api/v1/ml/monitoring":
                    lim_raw = self._query_one(query, "limit")
                    self._send_json(HTTPStatus.OK, ml_svc.get_monitoring(limit=int(lim_raw) if lim_raw else 50))
                    return
                self._send_json(HTTPStatus.NOT_FOUND, _json_error("NOT_FOUND", "Rota de IA local não encontrada."))
            except MlValidationError as exc:
                self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, _json_error("INVALID_ML_REQUEST", str(exc)))

        def _handle_verification_get(self, path: str, query: dict[str, list[str]]) -> None:
            v_svc = VerificationService(repo=repo)
            try:
                if path == "/api/v1/verification/runs":
                    lim_raw = self._query_one(query, "limit")
                    self._send_json(HTTPStatus.OK, v_svc.list_runs(limit=int(lim_raw) if lim_raw else 25))
                    return
                if path.startswith("/api/v1/verification/runs/"):
                    run_id = path[len("/api/v1/verification/runs/"):].strip("/")
                    run = v_svc.get_run(run_id)
                    if run is None:
                        self._send_json(HTTPStatus.NOT_FOUND, _json_error("RUN_NOT_FOUND", "Execução de verificação não encontrada."))
                        return
                    self._send_json(HTTPStatus.OK, run)
                    return
                if path == "/api/v1/verification/metrics":
                    run_id = self._query_one(query, "run_id")
                    if not run_id:
                        raise VerificationValidationError("Parâmetro obrigatório 'run_id' ausente.")
                    self._send_json(
                        HTTPStatus.OK,
                        v_svc.get_metrics(run_id, point_id=self._query_one(query, "point"), variable=self._query_one(query, "variable")),
                    )
                    return
                if path == "/api/v1/verification/pairs":
                    run_id = self._query_one(query, "run_id")
                    if not run_id:
                        raise VerificationValidationError("Parâmetro obrigatório 'run_id' ausente.")
                    lim_raw = self._query_one(query, "limit")
                    off_raw = self._query_one(query, "offset")
                    self._send_json(
                        HTTPStatus.OK,
                        v_svc.get_pairs(
                            run_id,
                            point_id=self._query_one(query, "point"),
                            model=self._query_one(query, "model"),
                            limit=int(lim_raw) if lim_raw else 100,
                            offset=int(off_raw) if off_raw else 0,
                        ),
                    )
                    return
                if path == "/api/v1/verification/ranking":
                    run_id = self._query_one(query, "run_id")
                    if not run_id:
                        raise VerificationValidationError("Parâmetro obrigatório 'run_id' ausente.")
                    self._send_json(
                        HTTPStatus.OK,
                        v_svc.get_ranking(run_id, point_id=self._query_one(query, "point"), variable=self._query_one(query, "variable")),
                    )
                    return
                if path == "/api/v1/verification/export":
                    run_id = self._query_one(query, "run_id")
                    if not run_id:
                        raise VerificationValidationError("Parâmetro obrigatório 'run_id' ausente.")
                    fmt = (self._query_one(query, "format") or "json").lower()
                    content, ctype = v_svc.export_run(run_id, fmt=fmt)
                    ext = "csv" if fmt == "csv" else "json"
                    self._send_text(HTTPStatus.OK, content, ctype, filename=f"buri_tempo_verificacao_{run_id}.{ext}")
                    return
                self._send_json(HTTPStatus.NOT_FOUND, _json_error("NOT_FOUND", "Rota de verificação não encontrada."))
            except VerificationValidationError as exc:
                self._send_json(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    _json_error("INVALID_VERIFICATION_REQUEST", str(exc)),
                )

        def _handle_stations_get(self, path: str, query: dict[str, list[str]]) -> None:
            st_svc = StationService(repo=repo)
            try:
                if path == "/api/v1/stations/sources":
                    self._send_json(HTTPStatus.OK, st_svc.get_sources())
                    return
                if path == "/api/v1/stations":
                    point_id = self._query_one(query, "point") or "buri-sede"
                    rad_raw = self._query_one(query, "radius_km")
                    rad = float(rad_raw) if rad_raw else 50.0
                    inc_raw = (self._query_one(query, "include_inactive") or "true").lower()
                    self._send_json(
                        HTTPStatus.OK,
                        st_svc.list_stations(
                            point_id=point_id,
                            radius_km=rad,
                            source_id=self._query_one(query, "source"),
                            include_inactive=inc_raw != "false",
                        ),
                    )
                    return
                if path.startswith("/api/v1/stations/"):
                    st_id = path[len("/api/v1/stations/"):].strip("/")
                    st = st_svc.get_station(st_id)
                    if st is None:
                        self._send_json(HTTPStatus.NOT_FOUND, _json_error("STATION_NOT_FOUND", "Estação não encontrada."))
                        return
                    self._send_json(HTTPStatus.OK, st)
                    return
                if path == "/api/v1/station-imports":
                    lim_raw = self._query_one(query, "limit")
                    self._send_json(HTTPStatus.OK, st_svc.list_imports(limit=int(lim_raw) if lim_raw else 25))
                    return
                if path.startswith("/api/v1/station-imports/"):
                    imp_id = path[len("/api/v1/station-imports/"):].strip("/")
                    imp = st_svc.get_import(imp_id)
                    if imp is None:
                        self._send_json(HTTPStatus.NOT_FOUND, _json_error("IMPORT_NOT_FOUND", "Lote de importação não encontrado."))
                        return
                    self._send_json(HTTPStatus.OK, imp)
                    return
                if path == "/api/v1/observations/latest":
                    self._send_json(
                        HTTPStatus.OK,
                        st_svc.get_latest_observations(
                            station_id=self._query_one(query, "station_id"),
                            point_id=self._query_one(query, "point"),
                        ),
                    )
                    return
                if path == "/api/v1/observations/series":
                    st_id = self._query_one(query, "station_id")
                    if not st_id:
                        raise StationValidationError("Parâmetro obrigatório 'station_id' ausente.")
                    lim_raw = self._query_one(query, "limit")
                    off_raw = self._query_one(query, "offset")
                    self._send_json(
                        HTTPStatus.OK,
                        st_svc.get_observation_series(
                            station_id=st_id,
                            variable=self._query_one(query, "variable") or "precipitation",
                            from_date=self._query_one(query, "from"),
                            to_date=self._query_one(query, "to"),
                            limit=int(lim_raw) if lim_raw else 200,
                            offset=int(off_raw) if off_raw else 0,
                        ),
                    )
                    return
                if path == "/api/v1/observations/coverage":
                    self._send_json(
                        HTTPStatus.OK,
                        st_svc.get_observation_coverage(station_id=self._query_one(query, "station_id")),
                    )
                    return
                if path == "/api/v1/observations/compatibility":
                    self._send_json(
                        HTTPStatus.OK,
                        st_svc.get_compatibility_matrix(
                            point_id=self._query_one(query, "point") or "buri-sede",
                            station_id=self._query_one(query, "station_id"),
                        ),
                    )
                    return
                self._send_json(HTTPStatus.NOT_FOUND, _json_error("NOT_FOUND", "Rota de estações não encontrada."))
            except StationValidationError as exc:
                self._send_json(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    _json_error("INVALID_STATION_REQUEST", str(exc)),
                )

        def _handle_archive_get(self, path: str, query: dict[str, list[str]]) -> None:
            archive_svc = ArchiveService(repo=repo, settings=settings)
            try:
                if path == "/api/v1/archive/catalog":
                    self._send_json(HTTPStatus.OK, archive_svc.get_catalog())
                    return

                if path == "/api/v1/archive/jobs":
                    limit_raw = self._query_one(query, "limit")
                    limit = int(limit_raw) if limit_raw else 25
                    self._send_json(HTTPStatus.OK, archive_svc.list_jobs(limit=limit))
                    return

                if path.startswith("/api/v1/archive/jobs/"):
                    job_id = path[len("/api/v1/archive/jobs/"):].strip("/")
                    job = archive_svc.get_job(job_id)
                    if job is None:
                        self._send_json(
                            HTTPStatus.NOT_FOUND,
                            _json_error("JOB_NOT_FOUND", "Job de importação não encontrado."),
                        )
                        return
                    self._send_json(HTTPStatus.OK, job)
                    return

                if path == "/api/v1/archive/coverage":
                    data = archive_svc.get_coverage(
                        point_id=self._query_one(query, "point"),
                        source=self._query_one(query, "source"),
                        model=self._query_one(query, "model"),
                        from_date=self._query_one(query, "from"),
                        to_date=self._query_one(query, "to"),
                    )
                    self._send_json(HTTPStatus.OK, data)
                    return

                if path == "/api/v1/archive/series":
                    point_id = self._query_one(query, "point") or "buri-sede"
                    source = self._query_one(query, "source") or "reanalysis"
                    model = self._query_one(query, "model") or "era5"
                    variable = self._query_one(query, "variable") or "temperature_2m"
                    lead_raw = self._query_one(query, "lead_hours")
                    lead_h = int(lead_raw) if lead_raw else -1
                    run_raw = self._query_one(query, "run") or ""
                    limit_raw = self._query_one(query, "limit")
                    offset_raw = self._query_one(query, "offset")
                    data = archive_svc.get_series_values(
                        point_id=point_id,
                        source=source,
                        model=model,
                        variable=variable,
                        from_date=self._query_one(query, "from"),
                        to_date=self._query_one(query, "to"),
                        lead_hours=lead_h,
                        run_init_at_utc=run_raw,
                        limit=int(limit_raw) if limit_raw else 200,
                        offset=int(offset_raw) if offset_raw else 0,
                    )
                    self._send_json(HTTPStatus.OK, data)
                    return

                if path == "/api/v1/archive/summary":
                    point_id = self._query_one(query, "point") or "buri-sede"
                    source = self._query_one(query, "source") or "reanalysis"
                    model = self._query_one(query, "model") or "era5"
                    variable = self._query_one(query, "variable") or "precipitation"
                    group = self._query_one(query, "group") or "daily"
                    tz_name = self._query_one(query, "timezone") or "America/Sao_Paulo"
                    lead_raw = self._query_one(query, "lead_hours")
                    lead_h = int(lead_raw) if lead_raw else -1
                    data = archive_svc.get_summary(
                        point_id=point_id,
                        source=source,
                        model=model,
                        variable=variable,
                        from_date=self._query_one(query, "from"),
                        to_date=self._query_one(query, "to"),
                        group=group,
                        tz_name=tz_name,
                        lead_hours=lead_h,
                        run_init_at_utc=self._query_one(query, "run") or "",
                    )
                    self._send_json(HTTPStatus.OK, data)
                    return

                if path == "/api/v1/archive/export":
                    fmt = (self._query_one(query, "format") or "json").lower()
                    if fmt not in ("csv", "json"):
                        raise ArchiveValidationError("Formato de exportação deve ser 'csv' ou 'json'.")
                    content, ctype = archive_svc.export_data(
                        fmt=fmt,
                        job_id=self._query_one(query, "job_id"),
                        point_id=self._query_one(query, "point"),
                        source=self._query_one(query, "source"),
                        model=self._query_one(query, "model"),
                        variable=self._query_one(query, "variable"),
                        from_date=self._query_one(query, "from"),
                        to_date=self._query_one(query, "to"),
                    )
                    ext = "csv" if fmt == "csv" else "json"
                    self._send_text(HTTPStatus.OK, content, ctype, filename=f"buri_tempo_arquivo.{ext}")
                    return

                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    _json_error("NOT_FOUND", "Rota de arquivo histórico não encontrada."),
                )
            except ArchiveValidationError as exc:
                self._send_json(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    _json_error("INVALID_ARCHIVE_REQUEST", str(exc)),
                )

        def _handle_static(self, path: str) -> None:
            static_dir = settings.static_dir
            if static_dir is None or not static_dir.exists():
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    _json_error(
                        "STATIC_NOT_BUILT",
                        "Build estática da interface não encontrada. Use /api/v1/health.",
                    ),
                )
                return

            root = static_dir.resolve()
            rel = path.lstrip("/") or "index.html"
            candidate = (root / rel).resolve()
            if not candidate.is_relative_to(root):
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    _json_error("FORBIDDEN", "Caminho inválido."),
                )
                return
            if not candidate.exists() or not candidate.is_file():
                candidate = root / "index.html"
            if not candidate.exists():
                self._send_json(HTTPStatus.NOT_FOUND, _json_error("NOT_FOUND", "Arquivo não encontrado."))
                return

            content_type, _ = mimetypes.guess_type(str(candidate))
            body = candidate.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

    return BuriTempoHandler


class LocalApiServer(ThreadingHTTPServer):
    """Servidor local que não trata a desconexão do cliente como erro."""

    # No Windows, SO_REUSEADDR deixaria duas instâncias dividirem a mesma porta.
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request: Any, client_address: Any) -> None:
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


def create_server(
    repo: Repository,
    settings: Settings,
    host: str | None = None,
    port: int | None = None,
    clock: Callable[[], Any] = utc_now,
) -> ThreadingHTTPServer:
    bind_host = host or settings.api_host
    bind_port = port if port is not None else settings.api_port
    handler = make_handler(repo, settings, clock=clock)
    return LocalApiServer((bind_host, bind_port), handler)
