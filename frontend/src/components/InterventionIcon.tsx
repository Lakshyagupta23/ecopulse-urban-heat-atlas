import {
  Building2,
  CloudRain,
  Droplets,
  Fence,
  Grid2x2,
  Leaf,
  ShieldPlus,
  Sprout,
  Trees,
  Umbrella,
  Waves,
} from 'lucide-react';
import { INTERVENTION_META } from '../modeConfig';
import type { InterventionKind } from '../types';

interface InterventionIconProps {
  kind: InterventionKind;
  size?: number;
}

export default function InterventionIcon({ kind, size = 14 }: InterventionIconProps) {
  const icon = INTERVENTION_META[kind]?.icon ?? 'tree';
  switch (icon) {
    case 'tree':
      return <Trees size={size} />;
    case 'roof':
      return <Building2 size={size} />;
    case 'park':
      return <Leaf size={size} />;
    case 'drain':
      return <Grid2x2 size={size} />;
    case 'bioswale':
      return <Waves size={size} />;
    case 'paving':
      return <Grid2x2 size={size} />;
    case 'rain_garden':
      return <CloudRain size={size} />;
    case 'green_roof':
      return <Building2 size={size} />;
    case 'canopy':
      return <Umbrella size={size} />;
    case 'mist':
      return <Droplets size={size} />;
    case 'shelter':
      return <ShieldPlus size={size} />;
    case 'meadow':
      return <Sprout size={size} />;
    case 'shrub':
      return <Fence size={size} />;
    default:
      return <Trees size={size} />;
  }
}
