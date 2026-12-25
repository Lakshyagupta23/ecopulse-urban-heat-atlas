import type {
  GridResponse,
  InterventionKind,
  ModelsResponse,
  OptimizeResponse,
  PredictResponse,
  ScenarioId,
} from './types';

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return (await res.json()) as T;
}

export async function fetchGrid(scenario: ScenarioId): Promise<GridResponse> {
  return parseJson<GridResponse>(await fetch(`/api/grid?scenario=${scenario}`));
}

export async function fetchModels(): Promise<ModelsResponse> {
  return parseJson<ModelsResponse>(await fetch('/api/models'));
}

export async function postOptimize(
  scenario: ScenarioId,
  budgetInr: number,
  existingPlacements: Record<string, InterventionKind>,
  balancedMix: boolean,
): Promise<OptimizeResponse> {
  return parseJson<OptimizeResponse>(
    await fetch('/api/optimize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        scenario,
        budget_inr: budgetInr,
        existing_placements: existingPlacements,
        balanced_mix: balancedMix,
      }),
    }),
  );
}

export async function postPredict(
  scenario: ScenarioId,
  placements: Record<string, InterventionKind>,
): Promise<PredictResponse> {
  return parseJson<PredictResponse>(
    await fetch('/api/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scenario, placements }),
    }),
  );
}
