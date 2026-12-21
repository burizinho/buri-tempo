"""Configurações e metadados de domínio do Buri Tempo (Etapa 02)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

OPEN_METEO_ENDPOINT_DEFAULT = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_DOCS_URL = "https://open-meteo.com/en/docs"
OPEN_METEO_TERMS_URL = "https://open-meteo.com/en/terms"
OPEN_METEO_UPDATES_URL = "https://open-meteo.com/en/docs/model-updates"
OPEN_METEO_VERIFIED_DATE = "2026-12-21"
TIMEZONE_LOCAL = "America/Sao_Paulo"
CONFIG_VERSION = "2026-12-21.1"
OPERATIONAL_WINDOW_HOURS = 168

POINT_IDS: tuple[str, ...] = ("buri-sede", "aracacu")
MODEL_PRODUCTS: tuple[str, ...] = (
    "ecmwf_ifs",
    "gfs_global",
    "icon_global",
    "gem_global",
)
ALL_PRODUCTS: tuple[str, ...] = (*MODEL_PRODUCTS, "auto")

MODEL_VARIABLES: tuple[str, ...] = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "apparent_temperature",
    "precipitation",
    "pressure_msl",
    "cloud_cover",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "shortwave_radiation",
    "cape",
)

ALL_VARIABLES: tuple[str, ...] = (*MODEL_VARIABLES, "precipitation_probability")


@dataclass(frozen=True)
class PointConfig:
    id: str
    name: str
    short_name: str
    latitude: float
    longitude: float
    cadastral_ref: str
    alt_cadastral_refs: tuple[str, ...]
    timezone: str = TIMEZONE_LOCAL
    config_version: str = CONFIG_VERSION


POINTS: dict[str, PointConfig] = {
    "buri-sede": PointConfig(
        id="buri-sede",
        name="Buri • Sede",
        short_name="Buri Sede",
        latitude=-23.80000,
        longitude=-48.58333,
        cadastral_ref="E5-051",
        alt_cadastral_refs=("E5-005",),
    ),
    "aracacu": PointConfig(
        id="aracacu",
        name="Aracaçu",
        short_name="Aracaçu",
        latitude=-23.71667,
        longitude=-48.48333,
        cadastral_ref="E5-074",
        alt_cadastral_refs=("E5-022",),
    ),
}


@dataclass(frozen=True)
class ProductConfig:
    id: str
    label: str
    short_label: str
    provider: str
    role: str  # "comparison" | "probability_only"
    api_model_param: str | None
    variables: tuple[str, ...]
    attribution: str


PRODUCTS: dict[str, ProductConfig] = {
    "ecmwf_ifs": ProductConfig(
        id="ecmwf_ifs",
        label="ECMWF IFS",
        short_label="ECMWF",
        provider="ECMWF (via Open-Meteo)",
        role="comparison",
        api_model_param="ecmwf_ifs",
        variables=MODEL_VARIABLES,
        attribution="ECMWF IFS aberto via Open-Meteo (CC BY 4.0)",
    ),
    "gfs_global": ProductConfig(
        id="gfs_global",
        label="NOAA GFS",
        short_label="GFS",
        provider="NOAA (via Open-Meteo)",
        role="comparison",
        api_model_param="gfs_global",
        variables=MODEL_VARIABLES,
        attribution="NOAA GFS domínio público via Open-Meteo",
    ),
    "icon_global": ProductConfig(
        id="icon_global",
        label="DWD ICON",
        short_label="ICON",
        provider="DWD (via Open-Meteo)",
        role="comparison",
        api_model_param="icon_global",
        variables=MODEL_VARIABLES,
        attribution="DWD ICON aberto via Open-Meteo (CC BY 4.0)",
    ),
    "gem_global": ProductConfig(
        id="gem_global",
        label="ECCC GEM",
        short_label="GEM",
        provider="ECCC (via Open-Meteo)",
        role="comparison",
        api_model_param="gem_global",
        variables=MODEL_VARIABLES,
        attribution="ECCC GEM via Open-Meteo (Open Government Licence - Canada)",
    ),
    "auto": ProductConfig(
        id="auto",
        label="Automático Open-Meteo",
        short_label="Auto",
        provider="Open-Meteo (best match)",
        role="probability_only",
        api_model_param=None,
        variables=("precipitation_probability",),
        attribution=(
            "Open-Meteo Forecast API (produto automático usado exclusivamente "
            "para probabilidade de precipitação)"
        ),
    ),
}


@dataclass(frozen=True)
class VariableSpec:
    key: str
    label: str
    unit: str
    accepted_units: tuple[str, ...]
    temporal_meaning: str
    aggregation: str
    duration_seconds: int
    min_value: float | None = None
    max_value: float | None = None
    is_angular: bool = False
    is_model_variable: bool = True


VARIABLES: dict[str, VariableSpec] = {
    "temperature_2m": VariableSpec(
        key="temperature_2m",
        label="Temperatura",
        unit="°C",
        accepted_units=("°C", "C"),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=-90.0,
        max_value=65.0,
    ),
    "relative_humidity_2m": VariableSpec(
        key="relative_humidity_2m",
        label="Umidade relativa",
        unit="%",
        accepted_units=("%",),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=0.0,
        max_value=100.0,
    ),
    "dew_point_2m": VariableSpec(
        key="dew_point_2m",
        label="Ponto de orvalho",
        unit="°C",
        accepted_units=("°C", "C"),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=-100.0,
        max_value=50.0,
    ),
    "apparent_temperature": VariableSpec(
        key="apparent_temperature",
        label="Sensação térmica",
        unit="°C",
        accepted_units=("°C", "C"),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=-110.0,
        max_value=75.0,
    ),
    "precipitation": VariableSpec(
        key="precipitation",
        label="Precipitação",
        unit="mm",
        accepted_units=("mm",),
        temporal_meaning="previous_hour_sum",
        aggregation="sum",
        duration_seconds=3600,
        min_value=0.0,
        max_value=500.0,
    ),
    "precipitation_probability": VariableSpec(
        key="precipitation_probability",
        label="Chance de precipitação",
        unit="%",
        accepted_units=("%",),
        temporal_meaning="previous_hour_event",
        aggregation="probability",
        duration_seconds=3600,
        min_value=0.0,
        max_value=100.0,
        is_model_variable=False,
    ),
    "pressure_msl": VariableSpec(
        key="pressure_msl",
        label="Pressão ao nível do mar",
        unit="hPa",
        accepted_units=("hPa",),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=850.0,
        max_value=1100.0,
    ),
    "cloud_cover": VariableSpec(
        key="cloud_cover",
        label="Nebulosidade",
        unit="%",
        accepted_units=("%",),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=0.0,
        max_value=100.0,
    ),
    "wind_speed_10m": VariableSpec(
        key="wind_speed_10m",
        label="Vento a 10 m",
        unit="km/h",
        accepted_units=("km/h",),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=0.0,
        max_value=450.0,
    ),
    "wind_direction_10m": VariableSpec(
        key="wind_direction_10m",
        label="Direção do vento",
        unit="°",
        accepted_units=("°", "deg"),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=0.0,
        max_value=360.0,
        is_angular=True,
    ),
    "wind_gusts_10m": VariableSpec(
        key="wind_gusts_10m",
        label="Rajadas (máx. hora anterior)",
        unit="km/h",
        accepted_units=("km/h",),
        temporal_meaning="previous_hour_max",
        aggregation="max",
        duration_seconds=3600,
        min_value=0.0,
        max_value=500.0,
    ),
    "shortwave_radiation": VariableSpec(
        key="shortwave_radiation",
        label="Radiação solar (média hora anterior)",
        unit="W/m²",
        accepted_units=("W/m²", "W/m2"),
        temporal_meaning="previous_hour_mean",
        aggregation="mean",
        duration_seconds=3600,
        min_value=0.0,
        max_value=1600.0,
    ),
    "cape": VariableSpec(
        key="cape",
        label="CAPE",
        unit="J/kg",
        accepted_units=("J/kg",),
        temporal_meaning="instant",
        aggregation="instant",
        duration_seconds=0,
        min_value=0.0,
        max_value=15000.0,
    ),
}

ATTRIBUTIONS: list[dict[str, Any]] = [
    {
        "name": "Open-Meteo Forecast API",
        "url": OPEN_METEO_DOCS_URL,
        "license": "CC BY 4.0 (uso não comercial gratuito)",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "note": (
            f"Endpoint, termos ({OPEN_METEO_TERMS_URL}) e atualizações de modelos "
            f"({OPEN_METEO_UPDATES_URL}) verificados em {OPEN_METEO_VERIFIED_DATE}."
        ),
    },
    {
        "name": "ECMWF IFS",
        "url": "https://www.ecmwf.int/",
        "license": "CC BY 4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "note": "Modelo global europeu acessado via Open-Meteo.",
    },
    {
        "name": "NOAA GFS",
        "url": "https://www.ncei.noaa.gov/",
        "license": "Domínio público (EUA)",
        "licenseUrl": None,
        "note": "Modelo global norte-americano acessado via Open-Meteo.",
    },
    {
        "name": "DWD ICON",
        "url": "https://www.dwd.de/",
        "license": "CC BY 4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "note": "Modelo global alemão acessado via Open-Meteo.",
    },
    {
        "name": "ECCC GEM",
        "url": "https://weather.gc.ca/",
        "license": "Open Government Licence - Canada",
        "licenseUrl": None,
        "note": "Modelo global canadense acessado via Open-Meteo.",
    },
]

DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
)


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    db_path: Path = Path("data/buri_tempo.db")
    backup_dir: Path = Path("data/backups")
    log_dir: Path = Path("data/logs")
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    static_dir: Path | None = Path("dist")
    schedule_minute_utc: int = 10
    open_meteo_endpoint: str = OPEN_METEO_ENDPOINT_DEFAULT
    request_timeout_seconds: float = 25.0
    max_retries: int = 1
    concurrency: int = 3
    global_cycle_timeout_seconds: float = 300.0
    lease_ttl_seconds: int = 600
    default_quota_pause_seconds: int = 3600
    daily_request_limit: int = 360
    monthly_request_limit: int = 10000
    min_free_bytes: int = 100 * 1024 * 1024
    extra: dict[str, str] = field(default_factory=dict)


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def load_settings() -> Settings:
    data_dir = Path(os.environ.get("BURI_DATA_DIR", "data"))
    db_path = Path(os.environ.get("BURI_DB_PATH", str(data_dir / "buri_tempo.db")))
    backup_dir = Path(os.environ.get("BURI_BACKUP_DIR", str(data_dir / "backups")))
    log_dir = Path(os.environ.get("BURI_LOG_DIR", str(data_dir / "logs")))
    cors_raw = os.environ.get("BURI_CORS_ORIGINS")
    if cors_raw and cors_raw.strip():
        cors_origins = tuple(item.strip() for item in cors_raw.split(",") if item.strip())
    else:
        cors_origins = DEFAULT_CORS_ORIGINS
    static_raw = os.environ.get("BURI_STATIC_DIR", "dist").strip()
    static_dir = Path(static_raw) if static_raw else None
    schedule_minute = max(0, min(59, _env_int("BURI_SCHEDULE_MINUTE_UTC", 10)))
    return Settings(
        data_dir=data_dir,
        db_path=db_path,
        backup_dir=backup_dir,
        log_dir=log_dir,
        api_host=os.environ.get("BURI_API_HOST", "127.0.0.1").strip() or "127.0.0.1",
        api_port=_env_int("BURI_API_PORT", 8000),
        cors_origins=cors_origins,
        static_dir=static_dir,
        schedule_minute_utc=schedule_minute,
        open_meteo_endpoint=(
            os.environ.get("BURI_OPEN_METEO_ENDPOINT", OPEN_METEO_ENDPOINT_DEFAULT).strip()
            or OPEN_METEO_ENDPOINT_DEFAULT
        ),
        request_timeout_seconds=max(1.0, _env_float("BURI_REQUEST_TIMEOUT_SECONDS", 25.0)),
        max_retries=max(0, min(3, _env_int("BURI_MAX_RETRIES", 1))),
        concurrency=max(1, min(10, _env_int("BURI_CONCURRENCY", 3))),
        global_cycle_timeout_seconds=max(
            10.0, _env_float("BURI_GLOBAL_CYCLE_TIMEOUT_SECONDS", 300.0)
        ),
        lease_ttl_seconds=max(30, _env_int("BURI_LEASE_TTL_SECONDS", 600)),
        default_quota_pause_seconds=max(
            60, _env_int("BURI_DEFAULT_QUOTA_PAUSE_SECONDS", 3600)
        ),
        daily_request_limit=max(10, _env_int("BURI_DAILY_REQUEST_LIMIT", 360)),
        monthly_request_limit=max(10, _env_int("BURI_MONTHLY_REQUEST_LIMIT", 10000)),
        min_free_bytes=max(0, _env_int("BURI_MIN_FREE_BYTES", 100 * 1024 * 1024)),
    )


def get_variable_dictionary() -> list[dict[str, Any]]:
    """Retorna dicionário versionado de variáveis para API e documentação."""
    return [
        {
            "key": spec.key,
            "label": spec.label,
            "unit": spec.unit,
            "temporalMeaning": spec.temporal_meaning,
            "aggregation": spec.aggregation,
            "durationSeconds": spec.duration_seconds,
            "isAngular": spec.is_angular,
            "isModelVariable": spec.is_model_variable,
        }
        for spec in VARIABLES.values()
    ]
