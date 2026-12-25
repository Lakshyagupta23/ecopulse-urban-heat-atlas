import type {
  CitySummary,
  CompareStrategiesResponse,
  GridResponse,
  InterventionKind,
  ModelsResponse,
  OptimizeResponse,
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
): Promise<GridResponse> {
  const qs = new URLSearchParams({ scenario, city });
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
  costOverrides?: Record<InterventionKind, number>,
): Promise<OptimizeResponse> {
  return parseJson<OptimizeResponse>(
    await fetch('/api/optimize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        city,
        scenario,
        hour,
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
  costOverrides?: Record<InterventionKind, number>,
): Promise<CompareStrategiesResponse> {
  return parseJson<CompareStrategiesResponse>(
    await fetch('/api/compare_strategies', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ city, scenario, hour, budget_inr: budgetInr, cost_overrides: costOverrides }),
    }),
  );
}

export async function postPredict(
  scenario: ScenarioId,
  placements: Record<string, InterventionKind>,
  city = 'cp_delhi',
  hour: number | null = null,
  costOverrides?: Record<InterventionKind, number>,
): Promise<PredictResponse> {
  return parseJson<PredictResponse>(
    await fetch('/api/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ city, scenario, hour, placements, cost_overrides: costOverrides }),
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
