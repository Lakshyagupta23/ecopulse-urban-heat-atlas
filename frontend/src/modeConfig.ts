import type { GridCell, InterventionImpact, InterventionKind, LayerId, PlanMode } from './types';

export type InterventionIconKey =
  | 'tree'
  | 'roof'
  | 'park'
  | 'drain'
  | 'bioswale'
  | 'paving'
  | 'rain_garden'
  | 'green_roof'
  | 'canopy'
  | 'mist'
  | 'shelter'
  | 'meadow'
  | 'shrub';

export interface InterventionMeta {
  id: InterventionKind;
  mode: PlanMode;
  label: string;
  shortLabel: string;
  actionVerb: string;
  defaultCost: number;
  minCost: number;
  icon: InterventionIconKey;
  colorClass: string;
  hex: string;
  primaryMetric: keyof InterventionImpact;
  subtitle: string;
  steps: [string, string, string];
  pinSvg: string;
}

export interface ModeConfig {
  id: PlanMode;
  label: string;
  title: string;
  mixToggleLabel: string;
  legendTitle: string;
  rampClass: 'is-thermal' | 'is-flood' | 'is-green' | 'is-bldg';
  lowLabel: string;
  highLabel: string;
  kinds: [InterventionKind, InterventionKind, InterventionKind];
  primaryStatLabel: string;
  secondaryStatLabel: string;
  hint: string;
}

export const INTERVENTION_META: Record<InterventionKind, InterventionMeta> = {
  tree: {
    id: 'tree',
    mode: 'temp',
    label: 'Street Trees',
    shortLabel: 'Trees',
    actionVerb: 'Plant street trees',
    defaultCost: 12000,
    minCost: 6000,
    icon: 'tree',
    colorClass: 'is-tree',
    hex: '#10b981',
    primaryMetric: 'temp_drop_c',
    subtitle: 'Native Neem, Amaltas, Jamun & Peepal',
    steps: ['Wk 1-4 Plant', 'Yr 2 Canopy', 'Yr 5 Full Shade'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22v-7"/><path d="M8 15h8l-4-6 3-1-3-5-3 5 3 1-4 6Z"/></svg>',
  },
  cool_roof: {
    id: 'cool_roof',
    mode: 'temp',
    label: 'Cool Roof',
    shortLabel: 'Cool Roof',
    actionVerb: 'Apply cool roof',
    defaultCost: 18000,
    minCost: 10000,
    icon: 'roof',
    colorClass: 'is-cool_roof',
    hex: '#0284c7',
    primaryMetric: 'temp_drop_c',
    subtitle: 'High-Albedo Reflective Coating (SRI >= 90)',
    steps: ['Wk 1-2 Coat', 'Yr 2 Wash', 'Yr 5 Recoat'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 10v10h14V10"/></svg>',
  },
  pocket_park: {
    id: 'pocket_park',
    mode: 'temp',
    label: 'Pocket Park',
    shortLabel: 'Park',
    actionVerb: 'Build pocket park',
    defaultCost: 35000,
    minCost: 20000,
    icon: 'park',
    colorClass: 'is-pocket_park',
    hex: '#0d9488',
    primaryMetric: 'temp_drop_c',
    subtitle: 'De-paved Porous Pavers & Shade Canopy',
    steps: ['Wk 1-6 Build', 'Yr 2 Establish', 'Yr 5 Mature'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>',
  },
  storm_drain: {
    id: 'storm_drain',
    mode: 'flood',
    label: 'Stormwater Drain',
    shortLabel: 'Drain',
    actionVerb: 'Upgrade storm drain',
    defaultCost: 22000,
    minCost: 12000,
    icon: 'drain',
    colorClass: 'is-storm_drain',
    hex: '#1d4ed8',
    primaryMetric: 'flood_drop_pts',
    subtitle: 'High-Capacity Grate Inlet & Desilted Culvert',
    steps: ['Wk 1-3 Civil', 'Pre-Monsoon Clean', 'Instant Relief'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h16v12H4z"/><path d="M9 6v12M15 6v12M4 12h16"/></svg>',
  },
  bioswale: {
    id: 'bioswale',
    mode: 'flood',
    label: 'Bioswale Trench',
    shortLabel: 'Bioswale',
    actionVerb: 'Build bioswale trench',
    defaultCost: 18000,
    minCost: 10000,
    icon: 'bioswale',
    colorClass: 'is-bioswale',
    hex: '#0284c7',
    primaryMetric: 'flood_drop_pts',
    subtitle: 'Planted Kerbside Stormwater Infiltration',
    steps: ['Wk 1-4 Trench', 'Monsoon 1 Active', 'Bi-annual Trim'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12c2-3 4 3 6 0s4 3 6 0 4 3 6 0"/><path d="M2 17c2-3 4 3 6 0s4 3 6 0 4 3 6 0"/></svg>',
  },
  permeable_paving: {
    id: 'permeable_paving',
    mode: 'flood',
    label: 'Permeable Paving',
    shortLabel: 'Porous Pave',
    actionVerb: 'Lay permeable pavers',
    defaultCost: 28000,
    minCost: 15000,
    icon: 'paving',
    colorClass: 'is-permeable_paving',
    hex: '#475569',
    primaryMetric: 'flood_drop_pts',
    subtitle: 'Open-Joint Blocks Over Gravel Reservoir',
    steps: ['Wk 1-4 Replace', 'Day 1 Runoff Cut', 'Annual Flush'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>',
  },
  rain_garden: {
    id: 'rain_garden',
    mode: 'combined',
    label: 'Rain-Garden Park',
    shortLabel: 'Rain Garden',
    actionVerb: 'Build rain-garden park',
    defaultCost: 38000,
    minCost: 22000,
    icon: 'rain_garden',
    colorClass: 'is-rain_garden',
    hex: '#0d9488',
    primaryMetric: 'combined_drop_pts',
    subtitle: 'Sunken Cooling Plaza + Storm Detention Bowl',
    steps: ['Wk 1-6 Grade', 'Monsoon Detention', 'Yr 3 Mature'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>',
  },
  tree_bioswale: {
    id: 'tree_bioswale',
    mode: 'combined',
    label: 'Tree-Lined Bioswale',
    shortLabel: 'Tree Swale',
    actionVerb: 'Add tree bioswale',
    defaultCost: 24000,
    minCost: 14000,
    icon: 'bioswale',
    colorClass: 'is-tree_bioswale',
    hex: '#0891b2',
    primaryMetric: 'combined_drop_pts',
    subtitle: 'Connected Shade Tree Pits & Runoff Channel',
    steps: ['Wk 1-5 Trench', 'Storm Active', 'Yr 4 Shade'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l-5 7h10l-5-7Z"/><path d="M12 10v6"/><path d="M4 19c2-2 4 2 6 0s4 2 6 0 4 2 4 0"/></svg>',
  },
  green_roof: {
    id: 'green_roof',
    mode: 'combined',
    label: 'Green / Blue Roof',
    shortLabel: 'Green Roof',
    actionVerb: 'Install green roof',
    defaultCost: 32000,
    minCost: 20000,
    icon: 'green_roof',
    colorClass: 'is-green_roof',
    hex: '#16a34a',
    primaryMetric: 'combined_drop_pts',
    subtitle: 'Vegetated Detention Tray on Flat Roofs',
    steps: ['Wk 1 Audit', 'Wk 2-5 Install', 'Quarterly Drain'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12 12 5l9 7"/><path d="M7 18c0-2.5 2-4 5-4s5 1.5 5 4"/></svg>',
  },
  shade_canopy: {
    id: 'shade_canopy',
    mode: 'health',
    label: 'Shade Canopy',
    shortLabel: 'Shade',
    actionVerb: 'Install shade canopy',
    defaultCost: 16000,
    minCost: 10000,
    icon: 'canopy',
    colorClass: 'is-shade_canopy',
    hex: '#d97706',
    primaryMetric: 'hi_drop_c',
    subtitle: 'High-UV Tensile Pergola / Walkway Arcade',
    steps: ['Wk 1-2 Fabricate', 'Wk 3 Mount', 'Day 1 Relief'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M22 12a10 10 0 0 0-20 0Z"/><path d="M12 12v8a2 2 0 0 0 4 0"/></svg>',
  },
  mist_kiosk: {
    id: 'mist_kiosk',
    mode: 'health',
    label: 'Water & Mist Kiosk',
    shortLabel: 'Mist Kiosk',
    actionVerb: 'Add water & mist kiosk',
    defaultCost: 22000,
    minCost: 14000,
    icon: 'mist',
    colorClass: 'is-mist_kiosk',
    hex: '#06b6d4',
    primaryMetric: 'hi_drop_c',
    subtitle: 'Chilled Drinking Water & Fog Cooling Station',
    steps: ['Wk 1 Plumb', 'Wk 2 Commission', 'Peak Hr Use'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/><path d="M9.5 14.5a3 3 0 0 0 5 0"/></svg>',
  },
  cool_shelter: {
    id: 'cool_shelter',
    mode: 'health',
    label: 'Cool Rest Shelter',
    shortLabel: 'Shelter',
    actionVerb: 'Set up cool shelter',
    defaultCost: 30000,
    minCost: 18000,
    icon: 'shelter',
    colorClass: 'is-cool_shelter',
    hex: '#e11d48',
    primaryMetric: 'hi_drop_c',
    subtitle: 'Ventilated Hub with Seating, Water & ORS',
    steps: ['Wk 1-3 Module', 'Wk 4 Open', 'Daily Restock'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v4M5 10h14v10H5zM9 14h6M12 11v6"/></svg>',
  },
  native_trees: {
    id: 'native_trees',
    mode: 'ndvi',
    label: 'Native Canopy Trees',
    shortLabel: 'Canopy',
    actionVerb: 'Plant native canopy',
    defaultCost: 14000,
    minCost: 8000,
    icon: 'tree',
    colorClass: 'is-native_trees',
    hex: '#15803d',
    primaryMetric: 'ndvi_gain',
    subtitle: 'Neem, Jamun & Peepal Multi-Layer Cluster',
    steps: ['Wk 1-4 Plant', 'Yr 2 Root Set', 'Yr 5 High LAI'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22v-7"/><path d="M8 15h8l-4-6 3-1-3-5-3 5 3 1-4 6Z"/></svg>',
  },
  pocket_meadow: {
    id: 'pocket_meadow',
    mode: 'ndvi',
    label: 'Pocket Meadow',
    shortLabel: 'Meadow',
    actionVerb: 'Seed pocket meadow',
    defaultCost: 20000,
    minCost: 10000,
    icon: 'meadow',
    colorClass: 'is-pocket_meadow',
    hex: '#65a30d',
    primaryMetric: 'ndvi_gain',
    subtitle: 'Native Grasses & Groundcover on Bare Lots',
    steps: ['Wk 1-2 Soil', 'Wk 3 Seed', 'Monsoon Flush'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M7 20c0-5 2-9 5-13 3 4 5 8 5 13"/><path d="M12 20V7"/></svg>',
  },
  shrub_buffer: {
    id: 'shrub_buffer',
    mode: 'ndvi',
    label: 'Shrub Verge Buffer',
    shortLabel: 'Shrubs',
    actionVerb: 'Plant shrub buffer',
    defaultCost: 9000,
    minCost: 5000,
    icon: 'shrub',
    colorClass: 'is-shrub_buffer',
    hex: '#059669',
    primaryMetric: 'ndvi_gain',
    subtitle: 'Compact Roadside Hedges for Tight Medians',
    steps: ['Wk 1 Trench', 'Wk 2 Plant', 'Twice-Wk Water'],
    pinSvg: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 17a4 4 0 0 1 1-7.8A5 5 0 0 1 15.5 7 4 4 0 0 1 19 17Z"/></svg>',
  },
};

export const MODE_CONFIG: Record<PlanMode, ModeConfig> = {
  temp: {
    id: 'temp',
    label: 'Heat',
    title: 'Heat cooling optimizer',
    mixToggleLabel: 'Mix street trees, cool roofs, and pocket parks',
    legendTitle: 'Surface Temp',
    rampClass: 'is-thermal',
    lowLabel: 'Cooler',
    highLabel: 'Hotter',
    kinds: ['tree', 'cool_roof', 'pocket_park'],
    primaryStatLabel: 'Avg cooling',
    secondaryStatLabel: 'Exposure cut',
    hint: 'Targets solar-exposed asphalt and dense rooftops.',
  },
  flood: {
    id: 'flood',
    label: 'Flood',
    title: 'Drainage budget optimizer',
    mixToggleLabel: 'Mix storm drains, bioswales, and permeable paving',
    legendTitle: 'Flood Risk',
    rampClass: 'is-flood',
    lowLabel: 'Low',
    highLabel: 'Severe',
    kinds: ['storm_drain', 'bioswale', 'permeable_paving'],
    primaryStatLabel: 'Flood risk drop',
    secondaryStatLabel: 'High-flood cut',
    hint: 'No cool roofs here: focuses strictly on sinks and runoff.',
  },
  combined: {
    id: 'combined',
    label: 'Heat+Flood',
    title: 'Dual-hazard optimizer',
    mixToggleLabel: 'Mix rain-garden parks, tree swales, and green roofs',
    legendTitle: 'Heat + Flood',
    rampClass: 'is-thermal',
    lowLabel: 'Low',
    highLabel: 'Critical',
    kinds: ['rain_garden', 'tree_bioswale', 'green_roof'],
    primaryStatLabel: 'Hazard drop',
    secondaryStatLabel: 'Avg cooling',
    hint: 'Only interventions that cool air AND detain stormwater.',
  },
  health: {
    id: 'health',
    label: 'Health',
    title: 'Heat-health relief optimizer',
    mixToggleLabel: 'Mix shade canopies, mist kiosks, and rest shelters',
    legendTitle: 'Feels-Like Tier',
    rampClass: 'is-thermal',
    lowLabel: 'Safe',
    highLabel: 'Emergency',
    kinds: ['shade_canopy', 'mist_kiosk', 'cool_shelter'],
    primaryStatLabel: 'Feels-like drop',
    secondaryStatLabel: 'Exposure cut',
    hint: 'Focuses on direct human heat-stress protection at high footfall.',
  },
  ndvi: {
    id: 'ndvi',
    label: 'NDVI',
    title: 'Green canopy optimizer',
    mixToggleLabel: 'Mix canopy trees, pocket meadows, and shrub buffers',
    legendTitle: 'NDVI Proxy',
    rampClass: 'is-green',
    lowLabel: '-0.1',
    highLabel: '+0.8',
    kinds: ['native_trees', 'pocket_meadow', 'shrub_buffer'],
    primaryStatLabel: 'Avg NDVI gain',
    secondaryStatLabel: 'Avg cooling',
    hint: 'Targets barren/low-vegetation cells with layered planting.',
  },
};

export const MODE_ORDER: PlanMode[] = ['temp', 'flood', 'combined', 'health', 'ndvi'];

export function getActiveMode(layer: LayerId): PlanMode {
  if (layer === 'flood' || layer === 'combined' || layer === 'health' || layer === 'ndvi' || layer === 'temp') {
    return layer;
  }
  return 'temp';
}

export function getDefaultCostMap(): Record<InterventionKind, number> {
  const out = {} as Record<InterventionKind, number>;
  for (const k of Object.keys(INTERVENTION_META) as InterventionKind[]) {
    out[k] = INTERVENTION_META[k].defaultCost;
  }
  return out;
}

export function formatPrimaryImpact(cell: GridCell, kind: InterventionKind): string {
  const meta = INTERVENTION_META[kind];
  const vec = cell.intervention_impacts?.[kind];
  if (!vec) {
    const fallback = (cell.cooling_potential as Record<string, number> | undefined)?.[kind] ?? 0;
    return `-${fallback.toFixed(1)}°C`;
  }
  if (meta.primaryMetric === 'flood_drop_pts') return `-${vec.flood_drop_pts.toFixed(0)} pts`;
  if (meta.primaryMetric === 'combined_drop_pts') return `-${vec.combined_drop_pts.toFixed(0)} pts`;
  if (meta.primaryMetric === 'hi_drop_c') return `-${vec.hi_drop_c.toFixed(1)}°C HI`;
  if (meta.primaryMetric === 'ndvi_gain') return `+${vec.ndvi_gain.toFixed(2)} NDVI`;
  return `-${vec.temp_drop_c.toFixed(1)}°C`;
}

export function formatMetricValue(metricKey: string | undefined, value: number): string {
  if (metricKey === 'flood_drop_pts') return `-${value.toFixed(0)} pts`;
  if (metricKey === 'combined_drop_pts') return `-${value.toFixed(0)} pts`;
  if (metricKey === 'hi_drop_c') return `-${value.toFixed(1)}°C HI`;
  if (metricKey === 'ndvi_gain') return `+${value.toFixed(2)} NDVI`;
  return `-${value.toFixed(2)}°C`;
}
