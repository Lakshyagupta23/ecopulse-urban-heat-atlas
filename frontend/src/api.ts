import type {
  CitySummary,
  CompareStrategiesResponse,
  GridResponse,
  InterventionKind,
  ModelsResponse,
  OptimizeResponse,
  PlanMode,
  PredictResponse,
  RouteResponse,
  ScenarioId,
} from './types';

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return (await res.json()) as T;
}

export async function fetchCities(): Promise<{ cities: CitySummary[] }> {
  return parseJson(await fetch('/api/cities'));
}

export async function postLoadCity(cityId: string): Promise<{ status: string; city_id: string; name: string }> {
  return parseJson(
    await fetch('/api/city/load', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ city_id: cityId }),
    }),
  );
}

export interface GeocodePlace {
  name: string;
  short_name: string;
  lat: number;
  lon: number;
  type: string;
}

export async function fetchGeocode(q: string): Promise<{ results: GeocodePlace[] }> {
  return parseJson(await fetch(`/api/geocode?q=${encodeURIComponent(q)}`));
}

export async function postLoadCustomCity(
  name: string,
  lat: number,
  lon: number,
): Promise<{ status: string; city_id: string; name: string; source: string }> {
  return parseJson(
    await fetch('/api/city/load_custom', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, lat, lon }),
    }),
  );
}

export async function fetchGrid(
  scenario: ScenarioId,
  city = 'cp_delhi',
  hour: number | null = null,
  rainfallMmHr = 50,
): Promise<GridResponse> {
  const qs = new URLSearchParams({ scenario, city, rainfall_mm_hr: String(rainfallMmHr) });
  if (hour !== null) qs.set('hour', String(hour));
  return parseJson<GridResponse>(await fetch(`/api/grid?${qs.toString()}`));
}

export async function fetchModels(): Promise<ModelsResponse> {
  return parseJson<ModelsResponse>(await fetch('/api/models'));
}

export async function postOptimize(
  scenario: ScenarioId,
  budgetInr: number,
  existingPlacements: Record<string, InterventionKind>,
  balancedMix: boolean,
  city = 'cp_delhi',
  hour: number | null = null,
  costOverrides?: Partial<Record<InterventionKind, number>>,
  mode: PlanMode = 'temp',
  rainfallMmHr = 50,
): Promise<OptimizeResponse> {
  return parseJson<OptimizeResponse>(
    await fetch('/api/optimize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        city,
        scenario,
        mode,
        hour,
        rainfall_mm_hr: rainfallMmHr,
        budget_inr: budgetInr,
        existing_placements: existingPlacements,
        balanced_mix: balancedMix,
        cost_overrides: costOverrides,
      }),
    }),
  );
}

export async function postCompareStrategies(
  scenario: ScenarioId,
  budgetInr: number,
  city = 'cp_delhi',
  hour: number | null = null,
  costOverrides?: Partial<Record<InterventionKind, number>>,
  mode: PlanMode = 'temp',
  rainfallMmHr = 50,
): Promise<CompareStrategiesResponse> {
  return parseJson<CompareStrategiesResponse>(
    await fetch('/api/compare_strategies', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        city,
        scenario,
        mode,
        hour,
        rainfall_mm_hr: rainfallMmHr,
        budget_inr: budgetInr,
        cost_overrides: costOverrides,
      }),
    }),
  );
}

export async function postPredict(
  scenario: ScenarioId,
  placements: Record<string, InterventionKind>,
  city = 'cp_delhi',
  hour: number | null = null,
  costOverrides?: Partial<Record<InterventionKind, number>>,
  rainfallMmHr = 50,
): Promise<PredictResponse> {
  return parseJson<PredictResponse>(
    await fetch('/api/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        city,
        scenario,
        hour,
        rainfall_mm_hr: rainfallMmHr,
        placements,
        cost_overrides: costOverrides,
      }),
    }),
  );
}

export async function postRoute(
  city: string,
  scenario: ScenarioId,
  hour: number | null,
  startId: string,
  endId: string,
  placements: Record<string, InterventionKind>,
): Promise<RouteResponse> {
  return parseJson<RouteResponse>(
    await fetch('/api/route', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ city, scenario, hour, start_id: startId, end_id: endId, placements }),
    }),
  );
}

export interface ParetoPoint {
  id: string;
  label: string;
  spent_inr: number;
  equity_weight: number;
  mean_temp_drop_c: number;
  peak_temp_drop_c: number;
  exposure_reduction_pct: number;
  flood_risk_drop_avg?: number;
  mean_hi_drop_c?: number;
  mean_ndvi_gain?: number;
  combined_drop_avg?: number;
  objective_value?: number;
  counts: Partial<Record<InterventionKind, number>>;
  placements: Record<string, InterventionKind>;
  efficiency_per_lakh: number;
  pareto_optimal: boolean;
}

export interface ParetoResponse {
  mode?: PlanMode;
  metric_key?: string;
  max_budget_inr: number;
  points: ParetoPoint[];
  optimal_count: number;
}

export async function postPareto(
  city: string,
  scenario: ScenarioId,
  hour: number | null,
  budgetInr: number,
  costOverrides?: Partial<Record<InterventionKind, number>>,
  mode: PlanMode = 'temp',
): Promise<ParetoResponse> {
  return parseJson<ParetoResponse>(
    await fetch('/api/pareto', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ city, scenario, mode, hour, budget_inr: budgetInr, cost_overrides: costOverrides }),
    }),
  );
}

export interface SensorReading {
  device_id: string;
  name: string;
  cell_id: string;
  lat: number;
  lon: number;
  observed_c: number;
  predicted_c: number;
  error_c: number;
  rh_pct: number;
  source: string;
  recorded_at_utc: string;
}

export interface SensorsResponse {
  city_id: string;
  count: number;
  mae_c: number | null;
  rmse_c: number | null;
  bias_c: number | null;
  readings: SensorReading[];
  firmware_snippet: string;
}

export async function fetchSensors(
  city: string,
  scenario: ScenarioId,
  hour: number | null,
): Promise<SensorsResponse> {
  const qs = new URLSearchParams({ city, scenario });
  if (hour !== null) qs.set('hour', String(hour));
  return parseJson<SensorsResponse>(await fetch(`/api/sensors?${qs.toString()}`));
}

export async function postSeedDemoSensors(city: string, scenario: ScenarioId): Promise<{ status: string; seeded: number }> {
  return parseJson(await fetch(`/api/sensors/demo?city=${encodeURIComponent(city)}&scenario=${scenario}`, { method: 'POST' }));
}

export async function deleteSensors(): Promise<{ status: string }> {
  return parseJson(await fetch('/api/sensors', { method: 'DELETE' }));
}

export interface CalibrateResponse {
  matched_points: number;
  slope: number;
  intercept: number;
  bias_c: number;
  rmse_before_c: number;
  rmse_after_c: number;
  formula: string;
  gee_script: string;
}

export async function postCalibrateCsv(
  city: string,
  scenario: ScenarioId,
  hour: number | null,
  csvText: string,
): Promise<CalibrateResponse> {
  return parseJson<CalibrateResponse>(
    await fetch('/api/satellite/calibrate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ city, scenario, hour, csv_text: csvText }),
    }),
  );
}

export async function fetchGeeScript(): Promise<{ script: string }> {
  return parseJson<{ script: string }>(await fetch('/api/satellite/gee_script'));
}

export interface GeeStatus {
  library_installed: boolean;
  authenticated: boolean;
  project_id_configured: boolean;
  project_id: string;
  ready: boolean;
}

export interface GeeFetchResponse extends CalibrateResponse {
  mode: 'live' | 'cached';
  collection: string;
  scene_count: number;
  date_window: string;
  csv_text: string;
  fetched_at_utc: string;
}

export async function fetchGeeStatus(projectId?: string): Promise<GeeStatus> {
  const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : '';
  return parseJson<GeeStatus>(await fetch(`/api/satellite/status${qs}`));
}

export async function postFetchGee(
  city: string,
  scenario: ScenarioId,
  hour: number | null,
  projectId: string,
  force = false,
): Promise<GeeFetchResponse> {
  return parseJson<GeeFetchResponse>(
    await fetch('/api/satellite/fetch_gee', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ city, scenario, hour, project_id: projectId.trim() || undefined, force }),
    }),
  );
}
