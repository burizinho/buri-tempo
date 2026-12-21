"""Motor de estações meteorológicas, pluviômetros e importação segura (Etapa 04).

Regras invioláveis:
- Nunca grava medições em `forecast_hours`.
- Nunca funde nem soma estações distintas (ex.: E5-051 vs E5-005, E5-074 vs E5-022).
- Nunca aplica regra de sensor travado a zeros de chuva.
- Nunca usa previsão para descartar medição observada.
- Nunca distribui totais diários em horas.
"""

from __future__ import annotations

import csv
import io
import json
import math
import sqlite3
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from buri_tempo.config import POINTS, VARIABLES
from buri_tempo.storage import Repository, sha256_bytes
from buri_tempo.time_utils import LOCAL_TZ, format_utc, parse_utc, utc_now

EARTH_RADIUS_KM = 6371.0088
MAX_FILE_BYTES = 15 * 1024 * 1024  # 15 MiB
MAX_ZIP_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MiB
MAX_ZIP_RATIO = 50.0
BLOCKED_EXTENSIONS = {".exe", ".bat", ".cmd", ".ps1", ".sh", ".dll", ".msi", ".vbs", ".js", ".xlsm", ".docm"}


class StationValidationError(ValueError):
    """Entrada ou arquivo de estação inválido/inseguro (HTTP 422)."""


class StationConflictError(RuntimeError):
    """Conflito de estado na importação (HTTP 409)."""


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância ortodrômica em km sobre esfera média WGS84 (R = 6371,0088 km)."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def classify_distance(distance_km: float | None) -> str:
    if distance_km is None:
        return "remota"
    if distance_km <= 15.0:
        return "local"
    if distance_km <= 50.0:
        return "regional"
    return "remota"


def detect_encoding(raw_bytes: bytes) -> str:
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        raw_bytes.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        raw_bytes.decode("cp1252")
        return "cp1252"
    except UnicodeDecodeError:
        return "latin-1"


def detect_delimiter(sample_text: str) -> str:
    first_lines = "\n".join(sample_text.splitlines()[:5])
    counts = {";": first_lines.count(";"), ",": first_lines.count(","), "\t": first_lines.count("\t")}
    best = max(counts, key=lambda k: counts[k])
    return best if counts[best] > 0 else ";"


def detect_decimal(sample_text: str, delimiter: str) -> str:
    if delimiter == ";":
        return ","
    return "."


def parse_numeric_value(raw: str | None, decimal_sep: str) -> float | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text or text.lower() in {"null", "nan", "na", "n/a", "-", "--", "///"}:
        return None
    if decimal_sep == ",":
        # Remove separador de milhar se houver ponto + vírgula
        if "." in text and "," in text:
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", ".")
    val = float(text)
    if not math.isfinite(val):
        raise ValueError("Valor não finito")
    return val


def validate_safe_file_path(file_path: Path, base_dir: Path | None = None) -> Path:
    """Bloqueia path traversal, symlinks e extensões perigosas."""
    raw_str = str(file_path)
    if ".." in Path(raw_str).parts:
        raise StationValidationError("Caminho inválido: path traversal ('..') bloqueado.")
    if file_path.is_symlink():
        raise StationValidationError("Symlinks não são permitidos na importação.")
    ext = file_path.suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        raise StationValidationError(f"Extensão bloqueada por segurança: {ext}")
    resolved = file_path.resolve()
    if base_dir is not None:
        base_resolved = base_dir.resolve()
        if not resolved.is_relative_to(base_resolved):
            raise StationValidationError("Arquivo fora do diretório permitido.")
    if not resolved.exists() or not resolved.is_file():
        raise StationValidationError(f"Arquivo não encontrado: {file_path.name}")
    if resolved.stat().st_size > MAX_FILE_BYTES:
        raise StationValidationError("Arquivo excede o limite máximo de 15 MiB.")
    return resolved


def read_safe_payload(file_path: Path, base_dir: Path | None = None) -> tuple[bytes, str]:
    """Lê CSV/TXT ou extrai primeiro CSV seguro de ZIP (proteção zip-bomb e HTML falso)."""
    safe_path = validate_safe_file_path(file_path, base_dir=base_dir)
    raw = safe_path.read_bytes()
    ext = safe_path.suffix.lower()
    if ext == ".zip":
        head = raw[:512].lstrip().lower()
        if head.startswith(b"<!doctype html") or head.startswith(b"<html"):
            raise StationValidationError("Arquivo .zip contém HTML disfarçado (possível página de erro/login).")
        try:
            with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
                members = [m for m in zf.infolist() if not m.is_dir()]
                if not members:
                    raise StationValidationError("Arquivo ZIP vazio.")
                total_uncomp = sum(m.file_size for m in members)
                total_comp = max(1, sum(m.compress_size for m in members))
                if total_uncomp > MAX_ZIP_UNCOMPRESSED_BYTES or (total_uncomp / total_comp) > MAX_ZIP_RATIO:
                    raise StationValidationError("Arquivo ZIP bloqueado por proteção contra zip-bomb.")
                chosen = None
                for m in members:
                    m_ext = Path(m.filename).suffix.lower()
                    if ".." in Path(m.filename).parts or m_ext in BLOCKED_EXTENSIONS:
                        raise StationValidationError(f"Entrada ZIP insegura bloqueada: {m.filename}")
                    if m_ext in (".csv", ".txt") and chosen is None:
                        chosen = m
                if chosen is None:
                    raise StationValidationError("Nenhum arquivo .csv/.txt encontrado dentro do ZIP.")
                return zf.read(chosen), Path(chosen.filename).name
        except zipfile.BadZipFile as exc:
            raise StationValidationError("Arquivo .zip inválido ou corrompido.") from exc
    return raw, safe_path.name


def convert_unit(value: float, raw_unit: str, variable: str, duration_seconds: int = 3600) -> tuple[float, str, list[tuple[str, str]]]:
    """Aplica conversões físicas documentadas (m/s->km/h, kJ/m²->W/m² só com duração)."""
    u = (raw_unit or "").strip()
    flags: list[tuple[str, str]] = []
    if variable in ("wind_speed_10m", "wind_gusts_10m") and u.lower() == "m/s":
        flags.append(("unit_converted", "Convertido de m/s para km/h (× 3,6)."))
        return round(value * 3.6, 4), "km/h", flags
    if variable == "shortwave_radiation" and u.lower() in ("kj/m2", "kj/m²"):
        if duration_seconds > 0:
            flags.append(("unit_converted", f"Convertido de kJ/m² para W/m² em {duration_seconds}s."))
            return round((value * 1000.0) / duration_seconds, 4), "W/m²", flags
        flags.append(("pending_duration", "kJ/m² sem duração de intervalo conhecida."))
        return value, u, flags
    if variable == "pressure_msl" and u.lower() in ("hpa_local", "mbar_local"):
        flags.append(("local_pressure_not_msl", "Pressão local da estação não equivale a pressão ao nível do mar (NMM)."))
        return value, "hPa", flags
    spec = VARIABLES.get(variable)
    return value, (u or (spec.unit if spec else "")), flags


def evaluate_quality(variable: str, value: float | None, flags: list[tuple[str, str]]) -> str:
    """Classifica qualidade sem NUNCA marcar zero de chuva como sensor travado."""
    if value is None:
        return "missing"
    if any(code == "pending_duration" for code, _ in flags):
        return "pending_interpretation"
    if any(code == "daily_total_not_hourly" for code, _ in flags):
        return "pending_interpretation"
    if variable == "precipitation":
        if value < 0.0:
            flags.append(("negative_precipitation", "Volume de chuva negativo é fisicamente inválido."))
            return "invalid"
        if value == 0.0:
            return "valid"  # Zeros de chuva são SEMPRE válidos!
        if value > 300.0:
            flags.append(("extreme_rain", "Chuva extrema (> 300 mm no intervalo); revisar."))
            return "suspect"
        return "valid"
    spec = VARIABLES.get(variable)
    if spec is not None:
        if spec.min_value is not None and value < spec.min_value:
            flags.append(("out_of_range", f"Valor abaixo do limite físico ({spec.min_value})."))
            return "invalid"
        if spec.max_value is not None and value > spec.max_value:
            flags.append(("out_of_range", f"Valor acima do limite físico ({spec.max_value})."))
            return "invalid"
    if any(code in ("local_pressure_not_msl", "counter_reset") for code, _ in flags):
        return "suspect"
    return "valid"


def _parse_obs_datetime(raw: str) -> datetime:
    text = raw.strip()
    if not text:
        raise ValueError("Data/hora vazia.")
    if text.endswith("Z") or ("+" in text[10:]):
        return parse_utc(text)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=LOCAL_TZ).astimezone(timezone.utc)
        except ValueError:
            continue
    return parse_utc(text + "Z")


class StationService:
    """Serviço de catálogo, preview, importação segura, consultas e compatibilidade."""

    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def get_sources(self) -> dict[str, Any]:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            rows = conn.execute("SELECT * FROM station_sources ORDER BY id").fetchall()
            return {
                "items": [
                    {
                        "id": str(r["id"]),
                        "name": str(r["name"]),
                        "shortName": str(r["short_name"]),
                        "url": str(r["url"]),
                        "license": str(r["license"]),
                        "capabilities": json.loads(r["capabilities_json"]),
                        "statusNote": str(r["status_note"]),
                        "lastVerifiedDate": str(r["last_verified_date"]),
                    }
                    for r in rows
                ]
            }
        finally:
            conn.close()

    def list_stations(
        self,
        point_id: str = "buri-sede",
        radius_km: float = 50.0,
        source_id: str | None = None,
        include_inactive: bool = True,
    ) -> dict[str, Any]:
        self.repo.migrate()
        if point_id not in POINTS:
            raise StationValidationError(f"Ponto inválido: {point_id}")
        pt = POINTS[point_id]
        eff_radius = max(1.0, min(100.0, float(radius_km)))

        clauses: list[str] = []
        params: list[Any] = []
        if source_id:
            clauses.append("source_id = ?")
            params.append(source_id)
        if not include_inactive:
            clauses.append("status != 'inactive'")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = self.repo.connect()
        try:
            rows = conn.execute(f"SELECT * FROM stations {where} ORDER BY source_id, external_code", params).fetchall()
            items = []
            for r in rows:
                dist = None
                if r["latitude"] is not None and r["longitude"] is not None:
                    dist = round(haversine_km(pt.latitude, pt.longitude, float(r["latitude"]), float(r["longitude"])), 2)
                if dist is not None and dist > eff_radius:
                    continue
                latest = conn.execute(
                    """
                    SELECT observed_at_utc, variable, value, unit, quality
                    FROM observations
                    WHERE station_id = ?
                    ORDER BY observed_at_utc DESC, id DESC
                    LIMIT 1
                    """,
                    (str(r["id"]),),
                ).fetchone()
                items.append(
                    {
                        "id": str(r["id"]),
                        "sourceId": str(r["source_id"]),
                        "externalCode": str(r["external_code"]),
                        "name": str(r["name"]),
                        "municipality": str(r["municipality"]),
                        "state": str(r["state"]),
                        "latitude": r["latitude"],
                        "longitude": r["longitude"],
                        "elevationM": r["elevation_m"],
                        "elevationReference": r["elevation_reference"],
                        "status": str(r["status"]),
                        "stationType": str(r["station_type"]),
                        "distanceKm": dist,
                        "elevationDeltaM": None,  # Só calculado com ambas altitudes + referência
                        "classification": classify_distance(dist),
                        "adapterStatus": str(r["adapter_status"]),
                        "variables": json.loads(r["variables_json"]),
                        "latestObservation": (
                            {
                                "observedAtUtc": str(latest["observed_at_utc"]),
                                "variable": str(latest["variable"]),
                                "value": latest["value"],
                                "unit": str(latest["unit"]),
                                "quality": str(latest["quality"]),
                            }
                            if latest is not None
                            else None
                        ),
                        "possibleDuplicateOf": r["possible_duplicate_of"],
                    }
                )
            items.sort(key=lambda x: (x["distanceKm"] if x["distanceKm"] is not None else 9999.0, x["externalCode"]))
            return {"pointId": point_id, "radiusKm": eff_radius, "items": items}
        finally:
            conn.close()

    def get_station(self, station_id: str) -> dict[str, Any] | None:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT * FROM stations WHERE id = ?", (station_id,)).fetchone()
            if r is None:
                return None
            versions = [
                dict(v)
                for v in conn.execute(
                    "SELECT version_number, latitude, longitude, elevation_m, status, change_note, recorded_at_utc FROM station_versions WHERE station_id = ? ORDER BY version_number DESC",
                    (station_id,),
                ).fetchall()
            ]
            latest_obs = [
                dict(o)
                for o in conn.execute(
                    "SELECT observed_at_utc, interval_start_utc, interval_end_utc, variable, value, unit, quality, current_revision FROM observations WHERE station_id = ? ORDER BY observed_at_utc DESC LIMIT 20",
                    (station_id,),
                ).fetchall()
            ]
            return {
                "id": str(r["id"]),
                "sourceId": str(r["source_id"]),
                "externalCode": str(r["external_code"]),
                "name": str(r["name"]),
                "municipality": str(r["municipality"]),
                "state": str(r["state"]),
                "latitude": r["latitude"],
                "longitude": r["longitude"],
                "elevationM": r["elevation_m"],
                "elevationReference": r["elevation_reference"],
                "status": str(r["status"]),
                "stationType": str(r["station_type"]),
                "adapterStatus": str(r["adapter_status"]),
                "variables": json.loads(r["variables_json"]),
                "possibleDuplicateOf": r["possible_duplicate_of"],
                "versions": versions,
                "latestObservations": latest_obs,
            }
        finally:
            conn.close()

    def _parse_csv_content(
        self,
        raw_bytes: bytes,
        encoding: str | None = None,
        delimiter: str | None = None,
        decimal_sep: str | None = None,
        default_variable: str = "precipitation",
    ) -> dict[str, Any]:
        enc = encoding or detect_encoding(raw_bytes)
        text = raw_bytes.decode(enc, errors="replace")
        delim = delimiter or detect_delimiter(text)
        dec = decimal_sep or detect_decimal(text, delim)

        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        columns = list(reader.fieldnames or [])
        if not columns:
            raise StationValidationError("Arquivo sem cabeçalho CSV identificável.")

        # Detecção tolerante de colunas
        col_map = {c.strip().lower(): c for c in columns}
        time_col = next((col_map[k] for k in col_map if k in ("data", "data_hora", "datetime", "observed_at", "valid_at_utc", "timestamp")), columns[0])
        val_col = next((col_map[k] for k in col_map if k in ("valor", "value", "chuva", "precipitacao", "precipitation", "mm")), columns[1] if len(columns) > 1 else columns[0])
        var_col = next((col_map[k] for k in col_map if k in ("variavel", "variable", "parametro")), None)
        unit_col = next((col_map[k] for k in col_map if k in ("unidade", "unit")), None)
        counter_col = next((col_map[k] for k in col_map if k in ("contador", "acumulado", "counter")), None)

        rows_out: list[dict[str, Any]] = []
        warnings: list[str] = []
        errors: list[str] = []
        prev_counter: float | None = None

        for idx, raw_row in enumerate(reader, start=1):
            raw_time = (raw_row.get(time_col) or "").strip()
            raw_val = (raw_row.get(val_col) or "").strip()
            var = ((raw_row.get(var_col) if var_col else None) or default_variable).strip()
            raw_unit = ((raw_row.get(unit_col) if unit_col else None) or "").strip()
            flags: list[tuple[str, str]] = []

            try:
                obs_dt = _parse_obs_datetime(raw_time)
                obs_utc = format_utc(obs_dt)
            except ValueError as exc:
                errors.append(f"Linha {idx}: data/hora inválida ('{raw_time}').")
                continue

            is_daily_only = len(raw_time) == 10 and raw_time[4] == "-" and raw_time[7] == "-"
            spec = VARIABLES.get(var)
            if is_daily_only:
                i_start = format_utc(obs_dt)
                i_end = format_utc(obs_dt + timedelta(hours=24))
                flags.append(("daily_total_not_hourly", "Total diário não pode ser distribuído em horas."))
            elif spec and spec.temporal_meaning != "instant":
                i_start = format_utc(obs_dt - timedelta(hours=1))
                i_end = obs_utc
            else:
                i_start = obs_utc
                i_end = obs_utc

            try:
                num_val = parse_numeric_value(raw_val, dec)
            except ValueError:
                num_val = None
                flags.append(("invalid_number", f"Valor não numérico: '{raw_val}'."))

            if counter_col and raw_row.get(counter_col):
                try:
                    c_val = parse_numeric_value(raw_row.get(counter_col), dec)
                    if c_val is not None and prev_counter is not None and c_val < prev_counter:
                        flags.append(("counter_reset", "Reinício detectado em contador monotônico."))
                    prev_counter = c_val
                except ValueError:
                    pass

            norm_unit = raw_unit or (spec.unit if spec else "")
            if num_val is not None:
                num_val, norm_unit, conv_flags = convert_unit(num_val, norm_unit, var)
                flags.extend(conv_flags)

            quality = evaluate_quality(var, num_val, flags)
            rows_out.append(
                {
                    "rowNumber": idx,
                    "raw": dict(raw_row),
                    "normalized": {
                        "observedAtUtc": obs_utc,
                        "intervalStartUtc": i_start,
                        "intervalEndUtc": i_end,
                        "variable": var,
                        "value": num_val,
                        "unit": norm_unit,
                        "rawValue": raw_val,
                        "rawUnit": raw_unit,
                        "quality": quality,
                        "flags": [{"code": c, "message": m} for c, m in flags],
                    },
                }
            )

        return {
            "sha256": sha256_bytes(raw_bytes),
            "detectedEncoding": enc,
            "detectedDelimiter": delim,
            "detectedDecimal": dec,
            "columns": columns,
            "rows": rows_out,
            "warnings": warnings,
            "errors": errors,
        }

    def preview_import(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Prévia sem gravar no banco (exibe até 10 linhas originais + normalizadas)."""
        content_text = spec.get("contentText")
        if content_text is None or not str(content_text).strip():
            raise StationValidationError("Conteúdo CSV/TXT ('contentText') ausente.")
        raw_bytes = str(content_text).encode(spec.get("encoding") or "utf-8")
        parsed = self._parse_csv_content(
            raw_bytes,
            encoding=spec.get("encoding"),
            delimiter=spec.get("delimiter"),
            decimal_sep=spec.get("decimal"),
            default_variable=str(spec.get("defaultVariable") or "precipitation"),
        )
        return {
            "ok": len(parsed["errors"]) == 0 or len(parsed["rows"]) > 0,
            "sha256": parsed["sha256"],
            "detectedEncoding": parsed["detectedEncoding"],
            "detectedDelimiter": parsed["detectedDelimiter"],
            "detectedDecimal": parsed["detectedDecimal"],
            "columns": parsed["columns"],
            "totalRows": len(parsed["rows"]),
            "previewRows": parsed["rows"][:10],
            "warnings": parsed["warnings"],
            "errors": parsed["errors"],
        }

    def run_import(
        self,
        spec: dict[str, Any],
        idempotency_key: str | None = None,
        dry_run: bool = False,
        raw_bytes_override: bytes | None = None,
    ) -> tuple[dict[str, Any], bool]:
        self.repo.migrate()
        source_id = str(spec.get("sourceId") or "sp-aguas").strip()
        station_id = str(spec.get("stationId") or "sp-aguas-e5-051").strip()
        filename = str(spec.get("filename") or "importacao.csv").strip()

        if raw_bytes_override is not None:
            raw_bytes = raw_bytes_override
        else:
            content_text = spec.get("contentText")
            if content_text is None or not str(content_text).strip():
                raise StationValidationError("Conteúdo CSV/TXT ausente.")
            raw_bytes = str(content_text).encode(spec.get("encoding") or "utf-8")

        parsed = self._parse_csv_content(
            raw_bytes,
            encoding=spec.get("encoding"),
            delimiter=spec.get("delimiter"),
            decimal_sep=spec.get("decimal"),
            default_variable=str(spec.get("defaultVariable") or "precipitation"),
        )

        counts = {
            "totalRows": len(parsed["rows"]),
            "validRows": 0,
            "suspectRows": 0,
            "invalidRows": 0,
            "missingRows": 0,
            "pendingRows": 0,
            "duplicateRows": 0,
            "revisedRows": 0,
        }
        for row in parsed["rows"]:
            q = row["normalized"]["quality"]
            if q == "valid":
                counts["validRows"] += 1
            elif q == "suspect":
                counts["suspectRows"] += 1
            elif q == "invalid":
                counts["invalidRows"] += 1
            elif q == "missing":
                counts["missingRows"] += 1
            else:
                counts["pendingRows"] += 1

        if dry_run:
            return {
                "id": "dry-run",
                "sourceId": source_id,
                "stationId": station_id,
                "filename": filename,
                "sha256": parsed["sha256"],
                "status": "dry_run",
                "encoding": parsed["detectedEncoding"],
                "delimiter": parsed["detectedDelimiter"],
                "decimal": parsed["detectedDecimal"],
                **counts,
                "warnings": parsed["warnings"],
                "errorSummary": "; ".join(parsed["errors"][:3]) if parsed["errors"] else None,
                "createdAtUtc": format_utc(utc_now()),
            }, False

        idem = (idempotency_key or spec.get("idempotencyKey") or "").strip() or None
        now_str = format_utc(utc_now())
        conn = self.repo.connect()
        try:
            if idem:
                existing = conn.execute(
                    "SELECT * FROM station_imports WHERE idempotency_key = ?", (idem,)
                ).fetchone()
                if existing is not None:
                    return self._format_import(existing), False

            import_id = f"simp-{uuid.uuid4().hex[:12]}"
            dup_count = 0
            rev_count = 0

            with conn:
                conn.execute(
                    """
                    INSERT INTO station_imports (
                        id, idempotency_key, source_id, station_id, filename, sha256, status,
                        encoding, delimiter, decimal_sep, total_rows, valid_rows, suspect_rows,
                        invalid_rows, missing_rows, pending_rows, duplicate_rows, revised_rows,
                        warnings_json, error_summary, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?)
                    """,
                    (
                        import_id, idem, source_id, station_id, filename, parsed["sha256"],
                        parsed["detectedEncoding"], parsed["detectedDelimiter"], parsed["detectedDecimal"],
                        counts["totalRows"], counts["validRows"], counts["suspectRows"],
                        counts["invalidRows"], counts["missingRows"], counts["pendingRows"],
                        json.dumps(parsed["warnings"], ensure_ascii=False),
                        "; ".join(parsed["errors"][:3]) if parsed["errors"] else None,
                        now_str,
                    ),
                )

                for row in parsed["rows"]:
                    n = row["normalized"]
                    lkey = f"{station_id}|{n['variable']}|{n['observedAtUtc']}|{n['intervalStartUtc']}|{n['intervalEndUtc']}"
                    existing_obs = conn.execute(
                        "SELECT id, value, quality, current_revision FROM observations WHERE logical_key = ?",
                        (lkey,),
                    ).fetchone()
                    if existing_obs is None:
                        cur = conn.execute(
                            """
                            INSERT INTO observations (
                                logical_key, station_id, variable, observed_at_utc,
                                interval_start_utc, interval_end_utc, value, unit,
                                raw_value, raw_unit, quality, current_revision,
                                import_id, payload_sha256, imported_at_utc
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                            """,
                            (
                                lkey, station_id, n["variable"], n["observedAtUtc"],
                                n["intervalStartUtc"], n["intervalEndUtc"], n["value"], n["unit"],
                                n["rawValue"], n["rawUnit"], n["quality"], import_id, parsed["sha256"], now_str,
                            ),
                        )
                        obs_id = int(cur.lastrowid)
                        conn.execute(
                            """
                            INSERT INTO observation_revisions (
                                observation_id, revision, value, raw_value, quality,
                                import_id, payload_sha256, change_reason, recorded_at_utc
                            ) VALUES (?, 1, ?, ?, ?, ?, ?, 'initial_import', ?)
                            """,
                            (obs_id, n["value"], n["rawValue"], n["quality"], import_id, parsed["sha256"], now_str),
                        )
                    else:
                        obs_id = int(existing_obs["id"])
                        if existing_obs["value"] == n["value"] and existing_obs["quality"] == n["quality"]:
                            dup_count += 1
                            continue
                        next_rev = int(existing_obs["current_revision"]) + 1
                        conn.execute(
                            """
                            UPDATE observations
                            SET value = ?, raw_value = ?, quality = ?, current_revision = ?,
                                import_id = ?, payload_sha256 = ?, imported_at_utc = ?
                            WHERE id = ?
                            """,
                            (n["value"], n["rawValue"], n["quality"], next_rev, import_id, parsed["sha256"], now_str, obs_id),
                        )
                        conn.execute(
                            """
                            INSERT INTO observation_revisions (
                                observation_id, revision, value, raw_value, quality,
                                import_id, payload_sha256, change_reason, recorded_at_utc
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'revision_import', ?)
                            """,
                            (obs_id, next_rev, n["value"], n["rawValue"], n["quality"], import_id, parsed["sha256"], now_str),
                        )
                        rev_count += 1

                    for fl in n["flags"]:
                        conn.execute(
                            "INSERT OR IGNORE INTO observation_flags (observation_id, flag_code, message) VALUES (?, ?, ?)",
                            (obs_id, fl["code"], fl["message"]),
                        )

                conn.execute(
                    "UPDATE station_imports SET duplicate_rows = ?, revised_rows = ? WHERE id = ?",
                    (dup_count, rev_count, import_id),
                )

            saved = conn.execute("SELECT * FROM station_imports WHERE id = ?", (import_id,)).fetchone()
            return self._format_import(saved), True
        finally:
            conn.close()

    def _format_import(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "sourceId": str(r["source_id"]),
            "stationId": r["station_id"],
            "filename": str(r["filename"]),
            "sha256": str(r["sha256"]),
            "status": str(r["status"]),
            "encoding": str(r["encoding"]),
            "delimiter": str(r["delimiter"]),
            "decimal": str(r["decimal_sep"]),
            "totalRows": int(r["total_rows"]),
            "validRows": int(r["valid_rows"]),
            "suspectRows": int(r["suspect_rows"]),
            "invalidRows": int(r["invalid_rows"]),
            "missingRows": int(r["missing_rows"]),
            "pendingRows": int(r["pending_rows"]),
            "duplicateRows": int(r["duplicate_rows"]),
            "revisedRows": int(r["revised_rows"]),
            "warnings": json.loads(r["warnings_json"]),
            "errorSummary": r["error_summary"],
            "createdAtUtc": str(r["created_at_utc"]),
        }

    def list_imports(self, limit: int = 25) -> dict[str, Any]:
        self.repo.migrate()
        safe = max(1, min(100, int(limit)))
        conn = self.repo.connect()
        try:
            total = int(conn.execute("SELECT COUNT(*) FROM station_imports").fetchone()[0])
            rows = conn.execute(
                "SELECT * FROM station_imports ORDER BY created_at_utc DESC LIMIT ?", (safe,)
            ).fetchall()
            return {"items": [self._format_import(r) for r in rows], "totalCount": total}
        finally:
            conn.close()

    def get_import(self, import_id: str) -> dict[str, Any] | None:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            r = conn.execute("SELECT * FROM station_imports WHERE id = ?", (import_id,)).fetchone()
            return self._format_import(r) if r else None
        finally:
            conn.close()

    def get_latest_observations(self, station_id: str | None = None, point_id: str | None = None) -> dict[str, Any]:
        self.repo.migrate()
        clauses: list[str] = []
        params: list[Any] = []
        if station_id:
            clauses.append("o.station_id = ?")
            params.append(station_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"""
                SELECT o.*, s.name AS station_name, s.external_code, s.source_id
                FROM observations o
                JOIN stations s ON s.id = o.station_id
                {where}
                ORDER BY o.observed_at_utc DESC, o.id DESC
                LIMIT 50
                """,
                params,
            ).fetchall()
            items = []
            for r in rows:
                flags = [
                    str(f["flag_code"])
                    for f in conn.execute(
                        "SELECT flag_code FROM observation_flags WHERE observation_id = ?", (int(r["id"]),)
                    ).fetchall()
                ]
                items.append(
                    {
                        "stationId": str(r["station_id"]),
                        "stationName": str(r["station_name"]),
                        "externalCode": str(r["external_code"]),
                        "sourceId": str(r["source_id"]),
                        "variable": str(r["variable"]),
                        "value": r["value"],
                        "unit": str(r["unit"]),
                        "observedAtUtc": str(r["observed_at_utc"]),
                        "intervalStartUtc": str(r["interval_start_utc"]),
                        "intervalEndUtc": str(r["interval_end_utc"]),
                        "quality": str(r["quality"]),
                        "flags": flags,
                        "revision": int(r["current_revision"]),
                    }
                )
            return {"items": items}
        finally:
            conn.close()

    def get_observation_series(
        self,
        station_id: str,
        variable: str = "precipitation",
        from_date: str | None = None,
        to_date: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        self.repo.migrate()
        clauses = ["station_id = ?", "variable = ?"]
        params: list[Any] = [station_id, variable]
        if from_date:
            clauses.append("observed_at_utc >= ?")
            params.append(f"{from_date}T00:00:00Z")
        if to_date:
            clauses.append("observed_at_utc <= ?")
            params.append(f"{to_date}T23:59:59Z")
        where = " AND ".join(clauses)
        safe_limit = max(1, min(1000, int(limit)))
        safe_offset = max(0, int(offset))

        conn = self.repo.connect()
        try:
            total = int(conn.execute(f"SELECT COUNT(*) FROM observations WHERE {where}", params).fetchone()[0])
            rows = conn.execute(
                f"SELECT * FROM observations WHERE {where} ORDER BY observed_at_utc ASC LIMIT ? OFFSET ?",
                (*params, safe_limit, safe_offset),
            ).fetchall()
            items = []
            for r in rows:
                flags = [
                    str(f["flag_code"])
                    for f in conn.execute(
                        "SELECT flag_code FROM observation_flags WHERE observation_id = ?", (int(r["id"]),)
                    ).fetchall()
                ]
                items.append(
                    {
                        "id": int(r["id"]),
                        "observedAtUtc": str(r["observed_at_utc"]),
                        "intervalStartUtc": str(r["interval_start_utc"]),
                        "intervalEndUtc": str(r["interval_end_utc"]),
                        "value": r["value"],
                        "unit": str(r["unit"]),
                        "rawValue": r["raw_value"],
                        "rawUnit": r["raw_unit"],
                        "quality": str(r["quality"]),
                        "flags": flags,
                        "revision": int(r["current_revision"]),
                        "importId": r["import_id"],
                        "payloadSha256": r["payload_sha256"],
                    }
                )
            unit = items[0]["unit"] if items else (VARIABLES[variable].unit if variable in VARIABLES else "")
            return {
                "stationId": station_id,
                "variable": variable,
                "unit": unit,
                "items": items,
                "totalCount": total,
                "limit": safe_limit,
                "offset": safe_offset,
            }
        finally:
            conn.close()

    def get_observation_coverage(self, station_id: str | None = None) -> dict[str, Any]:
        self.repo.migrate()
        clauses: list[str] = []
        params: list[Any] = []
        if station_id:
            clauses.append("o.station_id = ?")
            params.append(station_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    o.station_id, s.external_code, s.source_id, o.variable,
                    MIN(o.observed_at_utc) AS w_start, MAX(o.observed_at_utc) AS w_end,
                    COUNT(*) AS total,
                    SUM(CASE WHEN o.quality = 'valid' THEN 1 ELSE 0 END) AS valid_n,
                    SUM(CASE WHEN o.quality = 'suspect' THEN 1 ELSE 0 END) AS suspect_n,
                    SUM(CASE WHEN o.quality = 'invalid' THEN 1 ELSE 0 END) AS invalid_n,
                    SUM(CASE WHEN o.quality = 'missing' THEN 1 ELSE 0 END) AS missing_n,
                    SUM(CASE WHEN o.quality = 'pending_interpretation' THEN 1 ELSE 0 END) AS pending_n
                FROM observations o
                JOIN stations s ON s.id = o.station_id
                {where}
                GROUP BY o.station_id, o.variable
                """,
                params,
            ).fetchall()
            items = []
            for r in rows:
                total = int(r["total"])
                valid = int(r["valid_n"])
                pct = round(100.0 * valid / total, 2) if total > 0 else None
                label = "nao_aplicavel" if pct is None else ("completo" if pct >= 99.99 else ("sem_dados" if pct == 0 else "parcial"))
                items.append(
                    {
                        "stationId": str(r["station_id"]),
                        "externalCode": str(r["external_code"]),
                        "sourceId": str(r["source_id"]),
                        "variable": str(r["variable"]),
                        "windowStartUtc": str(r["w_start"]),
                        "windowEndUtc": str(r["w_end"]),
                        "expectedCount": total,
                        "validCount": valid,
                        "suspectCount": int(r["suspect_n"]),
                        "invalidCount": int(r["invalid_n"]),
                        "missingCount": int(r["missing_n"]),
                        "pendingCount": int(r["pending_n"]),
                        "coveragePct": pct,
                        "statusLabel": label,
                    }
                )
            return {"items": items}
        finally:
            conn.close()

    def get_compatibility_matrix(self, point_id: str = "buri-sede", station_id: str | None = None) -> dict[str, Any]:
        """Matriz temporal e física entre estações e previsões (contrato para Etapa 05)."""
        stations_res = self.list_stations(point_id=point_id, radius_km=100.0)
        items = []
        for st in stations_res["items"]:
            if station_id and st["id"] != station_id:
                continue
            for var in st["variables"]:
                spec = VARIABLES.get(var)
                t_rule = "(início, fim]" if (spec and spec.temporal_meaning != "instant") else "início == fim"
                items.append(
                    {
                        "stationId": st["id"],
                        "externalCode": st["externalCode"],
                        "sourceId": st["sourceId"],
                        "variable": var,
                        "forecastVariable": var if spec else None,
                        "unitCompatible": spec is not None,
                        "temporalRule": t_rule,
                        "conversionNote": "Conversões automáticas: m/s×3,6→km/h; kJ/m²→W/m² somente com duração conhecida. Pressão local ≠ NMM.",
                        "distanceKm": st["distanceKm"],
                        "elevationDeltaM": st["elevationDeltaM"],
                        "compatible": spec is not None and (st["distanceKm"] is not None and st["distanceKm"] <= 50.0),
                        "reason": (
                            "Estação local/regional compatível para conferência na Etapa 05."
                            if spec is not None
                            else "Variável sem correspondência direta."
                        ),
                    }
                )
        return {"pointId": point_id, "items": items}
