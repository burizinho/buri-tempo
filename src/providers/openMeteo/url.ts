import {
  API_UNIT_PARAMS,
  OPEN_METEO_ENDPOINT,
  POINTS,
  PRODUCTS,
} from '../../config/index.ts';
import type { PointId, Product } from '../../config/index.ts';

/**
 * Monta a URL GET da Forecast API do Open-Meteo com um único parâmetro `hourly`
 * e sem `models` para o produto automático.
 */
export function buildOpenMeteoUrl(pointId: PointId, product: Product): string {
  const point = POINTS[pointId];
  const productCfg = PRODUCTS[product];

  const params = new URLSearchParams();
  params.set('latitude', String(point.latitude));
  params.set('longitude', String(point.longitude));
  params.set('timezone', API_UNIT_PARAMS.timezone);
  params.set('timeformat', API_UNIT_PARAMS.timeformat);
  params.set('forecast_days', API_UNIT_PARAMS.forecast_days);
  params.set('temperature_unit', API_UNIT_PARAMS.temperature_unit);
  params.set('wind_speed_unit', API_UNIT_PARAMS.wind_speed_unit);
  params.set('precipitation_unit', API_UNIT_PARAMS.precipitation_unit);

  if (productCfg.apiModelParam !== null) {
    params.set('models', productCfg.apiModelParam);
  }

  params.set('hourly', productCfg.variables.join(','));

  return `${OPEN_METEO_ENDPOINT}?${params.toString()}`;
}
