export type ScenarioId = 'live' | 'plus3h' | 'summer';
export type PlanMode = 'temp' | 'flood' | 'combined' | 'health' | 'ndvi';
export type InterventionKind =
  | 'tree'
  | 'cool_roof'
  | 'pocket_park'
  | 'storm_drain'
  | 'bioswale'
  | 'permeable_paving'
  | 'rain_garden'
  | 'tree_bioswale'
  | 'green_roof'
  | 'shade_canopy'
  | 'mist_kiosk'
  | 'cool_shelter'
  | 'native_trees'
  | 'pocket_meadow'
  | 'shrub_buffer';
export type LayerId = 'temp' | 'health' | 'flood' | 'combined' | 'ndvi' | 'plan';
export type ViewTab = 'map' | 'guide' | 'lab' | 'models';
export type BasemapId = 'atlas' | 'streets' | 'satellite';

export interface InterventionImpact {
  temp_drop_c: number;
  flood_drop_pts: number;
  hi_drop_c: number;
  ndvi_gain: number;
  combined_drop_pts: number;
}

export interface CitySummary {
  id: string;
  name: string;
  short_name: string;
  center: { lat: number; lon: number };
  cached: boolean;
}

export interface WeatherScenario {
  label: string;
  time_label: string;
  temp_c: number;
  rh_pct: number;
  wind_kmh: number;
  solar_wm2: number;
  prev_solar_wm2: number;
  hour_local: number;
}

export interface HeatAdvisory {
  tier: 'Safe' | 'Caution' | 'Danger' | 'Emergency';
  heat_index_c: number;
  hydration_ml_hr: number;
  rest_min_hr: number;
  groups: {
    outdoor_workers: string;
    seniors: string;
    commuters: string;
  };
}

export interface InterventionSpec {
  label: string;
  cost_inr: number;
  spillover: number;
  max_green: number;
  min_building: number;
  description: string;
}

export interface DeployGuideItem {
  title: string;
  where: string;
  how: string;
  timeline: string;
  maintenance: string;
}

export interface GridCell {
  id: string;
  row: number;
  col: number;
  lat: number;
  lon: number;
  bounds: [[number, number], [number, number]];
  zone_name: string;
  landmark_near: string;
  why_hot: string;
  best_action_hint: string;
  footfall_label: string;
  building_count: number;
  building_density: number;
  road_impervious: number;
  green_cover: number;
  water_proximity: number;
  elevation_m: number;
  central_canyon_index: number;
  exposure_weight: number;
  dist_from_cp_m: number;
  delta_t_c: number;
  predicted_temp_c: number;
  heat_index_c: number;
  ndvi_proxy: number;
  s2_ndvi?: number;
  summer_lst_c?: number;
  flood_risk_score: number;
  flood_risk_level: string;
  sink_depth_m: number;
  runoff_pct: number;
  combined_hazard_score: number;
  combined_hazard_tier: string;
  risk_score: number;
  risk_level: string;
  cooling_potential: Record<string, number>;
  intervention_impacts?: Partial<Record<InterventionKind, InterventionImpact>>;
}

export interface GridSummary {
  ambient_temp_c: number;
  peak_temp_c: number;
  peak_heat_index_c: number;
  min_temp_c: number;
  mean_temp_c: number;
  max_delta_t_c: number;
  mean_delta_t_c: number;
  high_risk_cells: number;
  extreme_cells: number;
  flood_risk_cells: number;
}

export interface HourlyPreviewItem {
  time: string;
  temp_c: number;
  rh_pct: number;
  wind_kmh: number;
  solar_wm2: number;
}

export interface CityLandmark {
  label: string;
  full_name: string;
  lat: number;
  lon: number;
}

export interface DataQuality {
  osm_real: boolean;
  elevation_real: boolean;
  landmarks_source: string;
}

export interface GridResponse {
  city_id: string;
  zone: string;
  center: { lat: number; lon: number };
  bbox: { south: number; north: number; west: number; east: number };
  rows: number;
  cols: number;
  cell_size_m: { width: number; height: number };
  sources: {
    osm_mirror: string;
    elevation: string;
    counts: { buildings: number; roads: number; green: number; water: number };
  };
  weather_mode: string;
  weather_source: string;
  summer_peak_source?: string;
  data_quality?: DataQuality;
  scenario: ScenarioId;
  hour: number | null;
  rainfall_mm_hr?: number;
  ndvi_source?: string;
  weather: WeatherScenario;
  hourly_preview?: HourlyPreviewItem[];
  landmarks?: CityLandmark[];
  advisory: HeatAdvisory;
  summary: GridSummary;
  satellite_note: string;
  interventions: Record<InterventionKind, InterventionSpec>;
  how_to_deploy: Record<InterventionKind, DeployGuideItem>;
  cells: GridCell[];
}

export interface CellAfterState {
  cooling_applied_c: number;
  delta_t_c: number;
  predicted_temp_c: number;
  risk_score: number;
  risk_level: string;
  flood_drop_pts?: number;
  flood_risk_score?: number;
  flood_risk_level?: string;
  hi_drop_c?: number;
  heat_index_c?: number;
  ndvi_gain?: number;
  ndvi_proxy?: number;
  combined_hazard_score?: number;
  combined_hazard_tier?: string;
  intervention: InterventionKind | null;
}

export interface RoiYear {
  year: number;
  kwh_saved: number;
  inr_saved: number;
  co2_kg: number;
  cumulative_inr: number;
}

export interface RoiSummary {
  tariff_inr_per_kwh: number;
  spent_inr: number;
  total_5yr_kwh_saved: number;
  total_5yr_inr_saved: number;
  total_5yr_co2_tonnes: number;
  estimated_payback_years: number;
  yearly: RoiYear[];
  note: string;
}

export interface OptimizeAction {
  cell_id: string;
  intervention: InterventionKind;
  label: string;
  cost_inr: number;
  direct_cooling_c: number;
  primary_metric?: string;
  primary_value?: number;
  impacts?: InterventionImpact;
}

export interface OptimizeResponse {
  mode?: PlanMode;
  budget_inr: number;
  spent_inr: number;
  remaining_inr: number;
  counts: Partial<Record<InterventionKind, number>>;
  placements: Record<string, InterventionKind>;
  actions: OptimizeAction[];
  before: {
    peak_temp_c: number;
    mean_temp_c: number;
    peak_delta_t_c: number;
    mean_delta_t_c: number;
    high_risk_cells: number;
    weighted_heat_exposure: number;
  };
  after: {
    peak_temp_c: number;
    mean_temp_c: number;
    peak_delta_t_c: number;
    mean_delta_t_c: number;
    high_risk_cells: number;
    weighted_heat_exposure: number;
  };
  impact: {
    peak_temp_drop_c: number;
    mean_temp_drop_c: number;
    high_risk_cells_reduced: number;
    exposure_reduction_pct: number;
    flood_risk_drop_avg?: number;
    flood_high_reduced?: number;
    mean_hi_drop_c?: number;
    mean_ndvi_gain?: number;
    combined_drop_avg?: number;
  };
  costs_used: Partial<Record<InterventionKind, number>>;
  roi_5yr: RoiSummary;
  cells_after: Record<string, CellAfterState>;
}

export interface StrategyCardData {
  spent_inr: number;
  counts: Partial<Record<InterventionKind, number>>;
  impact: {
    peak_temp_drop_c: number;
    mean_temp_drop_c: number;
    high_risk_cells_reduced: number;
    exposure_reduction_pct: number;
    flood_risk_drop_avg?: number;
    flood_high_reduced?: number;
    mean_hi_drop_c?: number;
    mean_ndvi_gain?: number;
    combined_drop_avg?: number;
  };
  roi_5yr: {
    total_5yr_inr_saved: number;
    total_5yr_co2_tonnes: number;
    estimated_payback_years: number;
  };
}

export interface CompareStrategiesResponse {
  mode?: PlanMode;
  budget_inr: number;
  cost_optimal: StrategyCardData;
  balanced_mix: StrategyCardData;
}

export interface PredictResponse {
  scenario: ScenarioId;
  spent_inr: number;
  placement_count: number;
  impact: {
    peak_temp_drop_c: number;
    mean_temp_drop_c: number;
    high_risk_cells_reduced: number;
    flood_risk_drop_avg?: number;
    flood_high_reduced?: number;
    mean_hi_drop_c?: number;
    mean_ndvi_gain?: number;
  };
  roi_5yr: RoiSummary;
  cells_after: Record<string, CellAfterState>;
}

export interface RoutePath {
  cell_ids: string[];
  coords: Array<[number, number]>;
  distance_m: number;
  walk_minutes: number;
  avg_temp_c: number;
  peak_temp_c: number;
  avg_green_pct: number;
}

export interface RouteResponse {
  start_id: string;
  end_id: string;
  route_mode?: 'street_graph' | 'grid_corridor';
  fastest: RoutePath;
  coolest: RoutePath;
  comparison: {
    temp_saved_c: number;
    peak_saved_c: number;
    extra_minutes: number;
    extra_distance_m: number;
    same_route: boolean;
  };
}

export interface ModelMetric {
  name: string;
  family: string;
  mae_c: number;
  rmse_c: number;
  r2: number;
  loco_mae_c?: number;
  loco_rmse_c?: number;
  loco_r2?: number;
  train_seconds: number;
  val_inference_ms: number;
}

export interface FeatureImportanceItem {
  feature: string;
  importance_pct: number;
  mae_impact_c: number;
}

export interface SatelliteLstModelMetric {
  name: string;
  mae_c: number;
  rmse_c: number;
  r2: number;
  pearson_r: number;
  loco_mae_c: number;
  loco_rmse_c: number;
  loco_r2: number;
  loco_pearson_r: number;
}

export interface PerCitySatelliteSignal {
  city_id: string;
  name: string;
  cells: number;
  lst_min_c: number;
  lst_max_c: number;
  r_s2_ndvi_vs_lst: number;
  r_osm_green_vs_s2_ndvi: number;
}

export interface ModelsResponse {
  best_model_name: string;
  dataset_rows: number;
  train_rows: number;
  val_rows: number;
  cities_trained?: number;
  grid_cells_used: number;
  features: string[];
  provenance: {
    real_inputs: string[];
    target_label_note: string;
  };
  models: ModelMetric[];
  feature_importance: FeatureImportanceItem[];
  satellite_lst_benchmark?: {
    rows: number;
    cities: number;
    features: string[];
    models: SatelliteLstModelMetric[];
    feature_importance: Array<{ feature: string; importance_pct: number }>;
    per_city_signal: PerCitySatelliteSignal[];
  };
}
