"""CLI operacional do Buri Tempo: migrate, collect, status, serve, doctor, backup, verify-backup, restore, slots."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from buri_tempo import APP_VERSION, SCHEMA_VERSION
from buri_tempo.alerts import AlertValidationError, AlertsService
from buri_tempo.api import create_server
from buri_tempo.archive import (
    ArchiveConflictError,
    ArchiveService,
    ArchiveValidationError,
    ArchiveWorker,
)
from buri_tempo.audit import run_doctor, run_inventory, run_restore_check
from buri_tempo.climate import ClimateService, ClimateValidationError
from buri_tempo.collector import Collector
from buri_tempo.config import POINT_IDS, load_settings
from buri_tempo.ml import MlConflictError, MlService, MlValidationError
from buri_tempo.operations import run_after_collect
from buri_tempo.remote import RemoteService, RemoteValidationError
from buri_tempo.stations import (
    StationConflictError,
    StationService,
    StationValidationError,
    read_safe_payload,
)
from buri_tempo.storage import Repository, StorageError
from buri_tempo.time_utils import format_utc, utc_now
from buri_tempo.verification import VerificationService, VerificationValidationError


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="buri_tempo",
        description="Buri Tempo — Coletor horário, banco SQLite WAL e API local /api/v1.",
    )
    parser.add_argument("--db", type=Path, default=None, help="Caminho do arquivo SQLite.")
    sub = parser.add_subparsers(dest="command", required=True)

    # migrate
    sub.add_parser("migrate", help="Executa migrações pendentes de forma idempotente.")

    # collect
    p_collect = sub.add_parser("collect", help="Executa um ciclo único de coleta Open-Meteo.")
    p_collect.add_argument("--once", action="store_true", help="Executa um único ciclo e sai.")
    p_collect.add_argument(
        "--point",
        choices=POINT_IDS,
        action="append",
        help="Filtra ponto específico (pode repetir).",
    )
    p_collect.add_argument(
        "--trigger",
        choices=("scheduled", "manual"),
        default="scheduled",
        help="Tipo de disparo registrado no ciclo.",
    )

    # status
    p_status = sub.add_parser("status", help="Exibe estado do coletor, cobertura e lacunas.")
    p_status.add_argument("--json", action="store_true", help="Saída em JSON.")

    # slots
    p_slots = sub.add_parser("slots", help="Lista slots devidos vs coletados (acompanhamento 24h).")
    p_slots.add_argument("--hours", type=int, default=24, help="Janela em horas (padrão 24).")
    p_slots.add_argument("--json", action="store_true", help="Saída em JSON.")

    # serve
    p_serve = sub.add_parser("serve", help="Inicia API HTTP local somente leitura (/api/v1).")
    p_serve.add_argument("--host", default=None, help="Endereço de escuta (padrão 127.0.0.1).")
    p_serve.add_argument("--port", type=int, default=None, help="Porta HTTP (padrão 8000).")

    # doctor
    p_doctor = sub.add_parser("doctor", help="Diagnostica Python, banco, WAL, migração e disco.")
    p_doctor.add_argument("--json", action="store_true", help="Saída em JSON.")

    # backup
    p_backup = sub.add_parser("backup", help="Cria backup consistente SQLite com manifesto SHA-256.")
    p_backup.add_argument("--dest", type=Path, default=None, help="Diretório de destino do backup.")
    p_backup.add_argument("--daily", action="store_true", help="Evita duas cópias no mesmo dia UTC.")

    # verify-backup
    p_verify = sub.add_parser("verify-backup", help="Verifica hash, integridade e contagens do backup.")
    p_verify.add_argument("target", type=Path, help="Manifesto (.manifest.json) ou diretório de backups.")

    # restore
    p_restore = sub.add_parser("restore", help="Restaura backup verificado para um novo arquivo.")
    p_restore.add_argument("target", type=Path, help="Manifesto (.manifest.json) ou diretório de backups.")
    p_restore.add_argument("--dest", type=Path, required=True, help="Novo caminho do banco restaurado.")

    # archive (Etapa 03)
    p_arch = sub.add_parser("archive", help="Arquivo meteorológico histórico (Etapa 03).")
    arch_sub = p_arch.add_subparsers(dest="archive_cmd", required=True)

    arch_sub.add_parser("catalog", help="Lista fontes, perfis e capacidades verificadas.")

    p_aplan = arch_sub.add_parser("plan", help="Simula ou salva um plano de importação histórica.")
    p_aplan.add_argument("--profile", required=True, choices=("piloto", "base-climatica", "previsoes", "rodadas"))
    p_aplan.add_argument("--points", default=None, help="Pontos separados por vírgula (ex.: buri-sede,aracacu).")
    p_aplan.add_argument("--source", default=None, help="Fonte histórica (ex.: reanalysis, fixed_lead_forecast).")
    p_aplan.add_argument("--model", default=None, help="Modelo (ex.: era5, gfs_global, ecmwf_ifs).")
    p_aplan.add_argument("--from", dest="start_date", default=None, help="Data inicial AAAA-MM-DD.")
    p_aplan.add_argument("--to", dest="end_date", default=None, help="Data final AAAA-MM-DD.")
    p_aplan.add_argument("--leads", default=None, help="Antecedências em horas separadas por vírgula (ex.: 24,48,72).")
    p_aplan.add_argument("--run", dest="run_utc", default=None, help="Rodada UTC (ex.: 2026-06-01T00:00Z).")
    p_aplan.add_argument("--fields", default=None, help="Variáveis separadas por vírgula.")
    p_aplan.add_argument("--dry-run", action="store_true", help="Apenas simula sem gravar no banco.")
    p_aplan.add_argument("--save", action="store_true", help="Salva o plano como job 'planned' sem iniciar.")

    p_astart = arch_sub.add_parser("start", help="Coloca um plano salvo em fila ('queued').")
    p_astart.add_argument("--plan-id", required=True, help="Identificador do plano/job salvo.")

    p_aworker = arch_sub.add_parser("worker", help="Processa fila histórica (1 requisição por vez).")
    p_aworker.add_argument("--until-idle", action="store_true", help="Executa até esvaziar fila ou pausar por cota.")
    p_aworker.add_argument("--max-chunks", type=int, default=500, help="Limite de blocos nesta execução.")

    p_astatus = arch_sub.add_parser("status", help="Consulta status de um job de importação.")
    p_astatus.add_argument("--job-id", default=None, help="ID do job (omite para listar recentes).")

    for act in ("pause", "resume", "cancel"):
        p_act = arch_sub.add_parser(act, help=f"Aplica ação '{act}' em um job histórico.")
        p_act.add_argument("--job-id", required=True, help="ID do job.")

    p_acov = arch_sub.add_parser("coverage", help="Calcula cobertura histórica por série.")
    p_acov.add_argument("--point", default=None)
    p_acov.add_argument("--source", default=None)
    p_acov.add_argument("--model", default=None)
    p_acov.add_argument("--from", dest="from_date", default=None)
    p_acov.add_argument("--to", dest="to_date", default=None)
    p_acov.add_argument("--timezone", default="UTC")

    p_aexp = arch_sub.add_parser("export", help="Exporta arquivo histórico em CSV ou JSON.")
    p_aexp.add_argument("--format", choices=("csv", "json"), default="csv")
    p_aexp.add_argument("--job-id", default=None)
    p_aexp.add_argument("--point", default=None)
    p_aexp.add_argument("--source", default=None)
    p_aexp.add_argument("--model", default=None)
    p_aexp.add_argument("--variable", default=None)
    p_aexp.add_argument("--from", dest="from_date", default=None)
    p_aexp.add_argument("--to", dest="to_date", default=None)
    p_aexp.add_argument("--output", type=Path, required=True, help="Arquivo de saída.")

    # stations (Etapa 04)
    p_st = sub.add_parser("stations", help="Estações meteorológicas e pluviômetros (Etapa 04).")
    st_sub = p_st.add_subparsers(dest="stations_cmd", required=True)
    st_sub.add_parser("sources", help="Lista fontes oficiais e capacidades honestas.")
    p_slist = st_sub.add_parser("list", help="Lista estações por ponto e raio.")
    p_slist.add_argument("--point", default="buri-sede")
    p_slist.add_argument("--radius-km", type=float, default=50.0)
    p_sprev = st_sub.add_parser("preview", help="Prévia segura de arquivo CSV/ZIP sem gravar.")
    p_sprev.add_argument("--file", type=Path, required=True)
    p_sprev.add_argument("--variable", default="precipitation")
    p_simp = st_sub.add_parser("import", help="Importa arquivo CSV/ZIP de estação de forma segura.")
    p_simp.add_argument("--file", type=Path, required=True)
    p_simp.add_argument("--source", default="sp-aguas")
    p_simp.add_argument("--station", default="sp-aguas-e5-051")
    p_simp.add_argument("--variable", default="precipitation")
    p_simp.add_argument("--dry-run", action="store_true")
    p_sstat = st_sub.add_parser("status", help="Lista lotes de importação de estações.")
    p_sstat.add_argument("--import-id", default=None)
    p_sobs = st_sub.add_parser("observations", help="Consulta série de medições.")
    p_sobs.add_argument("--station", required=True)
    p_sobs.add_argument("--variable", default="precipitation")
    p_scov = st_sub.add_parser("coverage", help="Cobertura de medições por estação.")
    p_scov.add_argument("--station", default=None)
    p_scomp = st_sub.add_parser("compatibility", help="Matriz de compatibilidade para Etapa 05.")
    p_scomp.add_argument("--point", default="buri-sede")

    # verify (Etapa 05)
    p_ver = sub.add_parser("verify", help="Avaliação da precisão das previsões (Etapa 05).")
    ver_sub = p_ver.add_subparsers(dest="verify_cmd", required=True)
    p_vrun = ver_sub.add_parser("run", help="Executa avaliação local sobre dados já gravados.")
    p_vrun.add_argument("--point", default="buri-sede")
    p_vrun.add_argument("--source", default="prospective_live")
    p_vrun.add_argument("--station", default=None)
    p_vrun.add_argument("--variable", default="precipitation")
    p_vrun.add_argument("--threshold-mm", type=float, default=0.1)
    p_vrun.add_argument("--min-sample", type=int, default=20)
    p_vrun.add_argument("--cutoff", default=None)
    ver_sub.add_parser("runs", help="Lista execuções de verificação.")
    p_vmet = ver_sub.add_parser("metrics", help="Exibe métricas de uma execução.")
    p_vmet.add_argument("--run-id", required=True)
    p_vpair = ver_sub.add_parser("pairs", help="Exibe pares previsão × observado.")
    p_vpair.add_argument("--run-id", required=True)
    p_vrank = ver_sub.add_parser("ranking", help="Exibe ranking (somente se amostra suficiente).")
    p_vrank.add_argument("--run-id", required=True)
    p_vexp = ver_sub.add_parser("export", help="Exporta execução em CSV ou JSON.")
    p_vexp.add_argument("--run-id", required=True)
    p_vexp.add_argument("--format", choices=("csv", "json"), default="csv")
    p_vexp.add_argument("--output", type=Path, required=True)

    # ml (Etapa 06)
    p_ml = sub.add_parser("ml", help="IA meteorológica local em CPU (Etapa 06).")
    ml_sub = p_ml.add_subparsers(dest="ml_cmd", required=True)
    p_mlr = ml_sub.add_parser("readiness", help="Verifica prontidão de pares por ponto/variável.")
    p_mlr.add_argument("--point", default="buri-sede")
    p_mlt = ml_sub.add_parser("train", help="Executa experimento local em CPU.")
    p_mlt.add_argument("--point", default="buri-sede")
    p_mlt.add_argument("--variable", default="temperature_2m")
    p_mlt.add_argument("--candidate", default="auto")
    p_mlt.add_argument("--seed", type=int, default=42)
    p_mlt.add_argument("--min-pairs", type=int, default=40)
    ml_sub.add_parser("models", help="Lista modelos treinados e elegibilidade.")
    p_mlsh = ml_sub.add_parser("shadow", help="Coloca modelo em modo sombra.")
    p_mlsh.add_argument("--model-id", required=True)
    p_mlac = ml_sub.add_parser("activate", help="Ativa modelo elegível (exige --authorized).")
    p_mlac.add_argument("--model-id", required=True)
    p_mlac.add_argument("--authorized", action="store_true")
    p_mlrb = ml_sub.add_parser("rollback", help="Reverte deployment auditado.")
    p_mlrb.add_argument("--deployment-id", required=True)
    ml_sub.add_parser("monitoring", help="Exibe deployments e eventos de monitoramento.")

    # remote (Etapa 07)
    p_rem = sub.add_parser("remote", help="Radar, satélite e nowcasting 0–120 min (Etapa 07).")
    rem_sub = p_rem.add_subparsers(dest="remote_cmd", required=True)
    rem_sub.add_parser("sources", help="Lista fontes de radar e satélite.")
    p_rs = rem_sub.add_parser("status", help="Status de cobertura remota.")
    p_rs.add_argument("--point", default="buri-sede")
    rem_sub.add_parser("frames", help="Lista quadros ingeridos.")
    p_rn = rem_sub.add_parser("nowcast", help="Gera projeção 0–120 min.")
    p_rn.add_argument("--point", default="buri-sede")
    p_rn.add_argument("--method", default="translation")
    p_ra = rem_sub.add_parser("arrival", help="Janela estimada de chegada.")
    p_ra.add_argument("--point", default="buri-sede")
    p_rv = rem_sub.add_parser("verify", help="Verifica nowcast contra persistência.")
    p_rv.add_argument("--point", default="buri-sede")
    p_rv.add_argument("--method", default="translation")

    # alerts (Etapa 08)
    p_al = sub.add_parser("alerts", help="Central de avisos e Web Push dry_run (Etapa 08).")
    al_sub = p_al.add_subparsers(dest="alerts_cmd", required=True)
    al_sub.add_parser("rules", help="Lista regras padrão de aviso.")
    p_ale = al_sub.add_parser("evaluate", help="Avalia regras em modo dry_run.")
    p_ale.add_argument("--point", default=None)
    al_sub.add_parser("list", help="Lista eventos gerados.")
    al_sub.add_parser("preferences", help="Exibe preferências e horário de silêncio.")
    al_sub.add_parser("push-status", help="Exibe status do Web Push (PUSH_ENABLED=false).")

    # climate (Etapa 09)
    p_cl = sub.add_parser("climate", help="Tendências climáticas (Etapa 09).")
    cl_sub = p_cl.add_subparsers(dest="climate_cmd", required=True)
    cl_sub.add_parser("sources", help="Lista fontes climáticas.")
    p_cls = cl_sub.add_parser("status", help="Status climático por ponto.")
    p_cls.add_argument("--point", default="buri-sede")
    p_clo = cl_sub.add_parser("outlooks", help="Lista tendências por horizonte.")
    p_clo.add_argument("--point", default="buri-sede")
    p_clo.add_argument("--horizon", default="monthly")
    p_clb = cl_sub.add_parser("bulletin", help="Gera boletim determinístico climate_bulletin.")
    p_clb.add_argument("--point", default="buri-sede")

    # audit (Etapa 10)
    p_aud = sub.add_parser("audit", help="Auditoria final somente leitura (Etapa 10).")
    aud_sub = p_aud.add_subparsers(dest="audit_cmd", required=True)
    aud_sub.add_parser("doctor", help="Verifica ambiente, SQLite WAL, migração v8 e flags.")
    aud_sub.add_parser("inventory", help="Conta registros por tabela (read-only).")
    aud_sub.add_parser("restore-check", help="Testa backup + SHA-256 + restore em diretório temporário.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    settings = load_settings()
    db_path = args.db or settings.db_path
    repo = Repository(db_path=db_path, min_free_bytes=settings.min_free_bytes)

    try:
        if args.command == "migrate":
            ver = repo.migrate()
            _print_json({"ok": True, "dbPath": str(db_path), "migrationVersion": ver})
            return 0

        if args.command == "collect":
            collector = Collector(repo=repo, settings=settings)
            pts = tuple(args.point) if args.point else None
            res = collector.run_once(trigger_type=args.trigger, points=pts)
            # Com a trava ocupada, a outra coleta cuida da rotina
            after = None
            if res.outcome != "skipped_locked":
                after = run_after_collect(repo, settings, collector.logger)
            _print_json(
                {
                    "outcome": res.outcome,
                    "cycleId": res.cycle_id,
                    "slotUtc": res.slot_utc,
                    "httpRequests": res.http_requests,
                    "succeededProducts": res.succeeded_products,
                    "failedProducts": res.failed_products,
                    "publicationsCreated": res.publications_created,
                    "bytesRaw": res.bytes_raw,
                    "bytesCompressed": res.bytes_compressed,
                    "errorSummary": res.error_summary,
                    "afterCollect": after,
                }
            )
            return 0 if res.outcome in ("completed", "partial", "skipped_done", "skipped_locked") else 1

        if args.command == "status":
            repo.migrate()
            data = repo.get_collector_status(
                now_utc=utc_now(),
                schedule_minute_utc=settings.schedule_minute_utc,
                daily_limit=settings.daily_request_limit,
                monthly_limit=settings.monthly_request_limit,
            )
            if args.json:
                _print_json(data)
            else:
                print(f"Estado do coletor: {data['state']}")
                print(f"Próximo slot devido (UTC): {data['nextDueSlotUtc']}")
                lc = data["lastCycle"]
                if lc:
                    print(
                        f"Último ciclo: {lc['slotUtc']} ({lc['status']}) — "
                        f"{lc['succeededProducts']} ok / {lc['failedProducts']} falhas"
                    )
                else:
                    print("Último ciclo: nenhum ainda")
                for pid, info in data["byPoint"].items():
                    print(
                        f"  • {pid}: modelos={info['modelsReceived']}/4 "
                        f"auto={'sim' if info['autoReceived'] else 'não'} "
                        f"última={info['lastSuccessAtUtc'] or 'nunca'}"
                    )
                print(
                    f"Orçamento HTTP: diário {data['budget']['dailyUsed']}/{data['budget']['dailyLimit']} "
                    f"| mensal {data['budget']['monthlyUsed']}/{data['budget']['monthlyLimit']}"
                )
                print(f"Lacunas registradas: {len(data['gaps'])}")
            return 0

        if args.command == "slots":
            repo.migrate()
            report = repo.get_slots_report(now_utc=utc_now(), hours=max(1, min(168, args.hours)))
            if args.json:
                _print_json(report)
            else:
                print(f"Slots nas últimas {report['windowHours']}h: {report['counts']}")
                for item in report["slots"]:
                    print(
                        f"  {item['slotUtc']} | {item['status']:8s} | "
                        f"ok={item['succeededProducts']} falhas={item['failedProducts']}"
                    )
            return 0

        if args.command == "serve":
            repo.migrate()
            host = args.host or settings.api_host
            port = args.port if args.port is not None else settings.api_port
            server = create_server(repo=repo, settings=settings, host=host, port=port)
            print(
                f"Buri Tempo API v{APP_VERSION} ouvindo em http://{host}:{port} "
                f"(somente leitura, banco: {db_path})",
                flush=True,
            )
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
            return 0

        if args.command == "doctor":
            repo.migrate()
            db_info = repo.db_info()
            disk = repo.check_disk_space()
            report = {
                "ok": bool(db_info["ok"] and db_info["walMode"] and db_info["foreignKeys"] and disk["ok"]),
                "appVersion": APP_VERSION,
                "schemaVersion": SCHEMA_VERSION,
                "python": sys.version.split()[0],
                "checkedAtUtc": format_utc(utc_now()),
                "db": db_info,
                "disk": disk,
                "scheduleMinuteUtc": settings.schedule_minute_utc,
                "apiDefault": f"http://{settings.api_host}:{settings.api_port}",
            }
            _print_json(report)
            return 0 if report["ok"] else 1

        if args.command == "backup":
            repo.migrate()
            dest = args.dest or settings.backup_dir
            manifest = repo.backup(dest_dir=dest, daily_dedup=args.daily)
            _print_json(manifest)
            return 0

        if args.command == "verify-backup":
            res = Repository.verify_backup(args.target)
            _print_json(res)
            return 0 if res["ok"] else 1

        if args.command == "restore":
            res = Repository.restore(args.target, dest_db_path=args.dest)
            _print_json(res)
            return 0

        if args.command == "archive":
            svc = ArchiveService(repo=repo, settings=settings)
            acmd = args.archive_cmd
            if acmd == "catalog":
                _print_json(svc.get_catalog())
                return 0
            if acmd == "plan":
                spec: dict[str, object] = {"profile": args.profile}
                if args.points:
                    spec["points"] = [p.strip() for p in args.points.split(",") if p.strip()]
                if args.source:
                    spec["source"] = args.source
                if args.model:
                    spec["model"] = args.model
                if args.start_date:
                    spec["startDate"] = args.start_date
                if args.end_date:
                    spec["endDate"] = args.end_date
                if args.leads:
                    spec["leads"] = [int(x.strip()) for x in args.leads.split(",") if x.strip()]
                if args.run_utc:
                    spec["runInitAtUtc"] = args.run_utc
                if args.fields:
                    spec["fields"] = [f.strip() for f in args.fields.split(",") if f.strip()]
                if args.save and not args.dry_run:
                    job, created = svc.create_job(spec, status="planned")
                    _print_json({"job": job, "created": created})
                else:
                    _print_json(svc.preview_plan(spec))
                return 0
            if acmd == "start":
                job = svc.transition_job(args.plan_id, "resume")
                _print_json({"job": job})
                return 0
            if acmd == "worker":
                worker = ArchiveWorker(repo=repo, settings=settings)
                _print_json(worker.run_until_idle(max_chunks=max(1, args.max_chunks)))
                return 0
            if acmd == "status":
                if args.job_id:
                    job = svc.get_job(args.job_id)
                    if job is None:
                        _print_json({"ok": False, "error": "Job não encontrado."})
                        return 1
                    _print_json(job)
                else:
                    _print_json(svc.list_jobs())
                return 0
            if acmd in ("pause", "resume", "cancel"):
                _print_json({"job": svc.transition_job(args.job_id, acmd)})
                return 0
            if acmd == "coverage":
                _print_json(
                    svc.get_coverage(
                        point_id=args.point,
                        source=args.source,
                        model=args.model,
                        from_date=args.from_date,
                        to_date=args.to_date,
                    )
                )
                return 0
            if acmd == "export":
                content, _ = svc.export_data(
                    fmt=args.format,
                    job_id=args.job_id,
                    point_id=args.point,
                    source=args.source,
                    model=args.model,
                    variable=args.variable,
                    from_date=args.from_date,
                    to_date=args.to_date,
                )
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(content, encoding="utf-8")
                _print_json({"ok": True, "output": str(args.output), "bytes": len(content.encode("utf-8"))})
                return 0

        if args.command == "stations":
            st_svc = StationService(repo=repo)
            scmd = args.stations_cmd
            if scmd == "sources":
                _print_json(st_svc.get_sources())
                return 0
            if scmd == "list":
                _print_json(st_svc.list_stations(point_id=args.point, radius_km=args.radius_km))
                return 0
            if scmd == "preview":
                raw, fname = read_safe_payload(args.file)
                _print_json(
                    st_svc.preview_import(
                        {"filename": fname, "contentText": raw.decode("utf-8", errors="replace"), "defaultVariable": args.variable}
                    )
                )
                return 0
            if scmd == "import":
                raw, fname = read_safe_payload(args.file)
                batch, created = st_svc.run_import(
                    {"sourceId": args.source, "stationId": args.station, "filename": fname, "defaultVariable": args.variable},
                    dry_run=args.dry_run,
                    raw_bytes_override=raw,
                )
                _print_json({"importBatch": batch, "created": created})
                return 0
            if scmd == "status":
                if args.import_id:
                    imp = st_svc.get_import(args.import_id)
                    _print_json(imp if imp else {"ok": False, "error": "Lote não encontrado."})
                    return 0 if imp else 1
                _print_json(st_svc.list_imports())
                return 0
            if scmd == "observations":
                _print_json(st_svc.get_observation_series(station_id=args.station, variable=args.variable))
                return 0
            if scmd == "coverage":
                _print_json(st_svc.get_observation_coverage(station_id=args.station))
                return 0
            if scmd == "compatibility":
                _print_json(st_svc.get_compatibility_matrix(point_id=args.point))
                return 0

        if args.command == "verify":
            v_svc = VerificationService(repo=repo)
            vcmd = args.verify_cmd
            if vcmd == "run":
                run = v_svc.create_run(
                    {
                        "pointId": args.point,
                        "source": args.source,
                        "stationId": args.station,
                        "variable": args.variable,
                        "thresholdMm": args.threshold_mm,
                        "minSampleSize": args.min_sample,
                        "cutoffUtc": args.cutoff,
                    }
                )
                _print_json({"run": run})
                return 0
            if vcmd == "runs":
                _print_json(v_svc.list_runs())
                return 0
            if vcmd == "metrics":
                _print_json(v_svc.get_metrics(args.run_id))
                return 0
            if vcmd == "pairs":
                _print_json(v_svc.get_pairs(args.run_id))
                return 0
            if vcmd == "ranking":
                _print_json(v_svc.get_ranking(args.run_id))
                return 0
            if vcmd == "export":
                content, _ = v_svc.export_run(args.run_id, fmt=args.format)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(content, encoding="utf-8")
                _print_json({"ok": True, "output": str(args.output), "bytes": len(content.encode("utf-8"))})
                return 0

        if args.command == "ml":
            ml_svc = MlService(repo=repo)
            mcmd = args.ml_cmd
            if mcmd == "readiness":
                _print_json(ml_svc.get_readiness(point_id=args.point))
                return 0
            if mcmd == "train":
                exp, model = ml_svc.run_experiment(
                    {"pointId": args.point, "variable": args.variable, "candidateType": args.candidate, "seed": args.seed, "minPairs": args.min_pairs}
                )
                _print_json({"experiment": exp, "model": model})
                return 0
            if mcmd == "models":
                _print_json(ml_svc.list_models())
                return 0
            if mcmd == "shadow":
                dep, model = ml_svc.start_shadow(args.model_id)
                _print_json({"deployment": dep, "model": model})
                return 0
            if mcmd == "activate":
                dep, model = ml_svc.activate_model(args.model_id, authorized=bool(args.authorized))
                _print_json({"deployment": dep, "model": model})
                return 0
            if mcmd == "rollback":
                dep, model = ml_svc.rollback_deployment(args.deployment_id)
                _print_json({"deployment": dep, "model": model})
                return 0
            if mcmd == "monitoring":
                _print_json(ml_svc.get_monitoring())
                return 0

        if args.command == "remote":
            r_svc = RemoteService(repo=repo)
            rcmd = args.remote_cmd
            if rcmd == "sources":
                _print_json(r_svc.get_sources())
                return 0
            if rcmd == "status":
                _print_json(r_svc.get_status(point_id=args.point))
                return 0
            if rcmd == "frames":
                _print_json(r_svc.list_frames())
                return 0
            if rcmd == "nowcast":
                _print_json(r_svc.get_nowcasts(point_id=args.point, method=args.method))
                return 0
            if rcmd == "arrival":
                _print_json(r_svc.get_arrival(point_id=args.point))
                return 0
            if rcmd == "verify":
                _print_json(r_svc.get_verification(point_id=args.point, method=args.method))
                return 0

        if args.command == "alerts":
            a_svc = AlertsService(repo=repo)
            acmd = args.alerts_cmd
            if acmd == "rules":
                _print_json(a_svc.get_rules())
            elif acmd == "evaluate":
                _print_json(a_svc.evaluate(point_id=args.point))
            elif acmd == "list":
                _print_json(a_svc.list_alerts())
            elif acmd == "preferences":
                _print_json(a_svc.get_preferences())
            elif acmd == "push-status":
                _print_json(a_svc.get_push_status())
            return 0

        if args.command == "climate":
            c_svc = ClimateService(repo=repo)
            ccmd = args.climate_cmd
            if ccmd == "sources":
                _print_json(c_svc.get_sources())
            elif ccmd == "status":
                _print_json(c_svc.get_status(point_id=args.point))
            elif ccmd == "outlooks":
                _print_json(c_svc.get_outlooks(point_id=args.point, horizon=args.horizon))
            elif ccmd == "bulletin":
                _print_json(c_svc.generate_bulletin(point_id=args.point))
            return 0

        if args.command == "audit":
            acmd = args.audit_cmd
            if acmd == "doctor":
                res = run_doctor(repo)
            elif acmd == "inventory":
                res = run_inventory(repo)
            else:
                res = run_restore_check(repo)
            _print_json(res)
            return 0 if res.get("ok") else 1

        return 1
    except (
        StorageError,
        ArchiveValidationError,
        ArchiveConflictError,
        StationValidationError,
        StationConflictError,
        VerificationValidationError,
        MlValidationError,
        MlConflictError,
        RemoteValidationError,
        AlertValidationError,
        ClimateValidationError,
    ) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
