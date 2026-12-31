import {
  Bike,
  createLucideIcon,
  Dumbbell,
  Flower2,
  Footprints,
  HeartPulse,
  LandPlot,
  Medal,
  Mountain,
  MountainSnow,
  Sailboat,
  Snowflake,
  StretchHorizontal,
  Swords,
  Timer,
  Volleyball,
  Waves,
  WavesLadder,
  Wind,
  type LucideIcon,
} from 'lucide-react';

import type { Sport } from '../../shared/api/types';

// Lucide has no runner and no tennis ball: these are drawn in its style.
const Runner = createLucideIcon('Runner', [
  ['circle', { cx: '15.5', cy: '4', r: '2', key: 'head' }],
  ['path', { d: 'M6 10.5 9 7.5l4.5 1-3 6 4 2.5-1 5', key: 'body' }],
  ['path', { d: 'm13.5 8.5 2 3.5h4', key: 'arm' }],
  ['path', { d: 'M9.5 16.5 8 18.5H3.5', key: 'leg' }],
]);
const TennisBall = createLucideIcon('TennisBall', [
  ['circle', { cx: '12', cy: '12', r: '10', key: 'ball' }],
  ['path', { d: 'M5 5a10 10 0 0 1 0 14', key: 'left' }],
  ['path', { d: 'M19 5a10 10 0 0 0 0 14', key: 'right' }],
]);

export const sportIcons: Record<Sport, LucideIcon> = {
  running: Runner,
  walking: Footprints,
  hiking: Mountain,
  cycling: Bike,
  swimming: WavesLadder,
  open_water_swimming: Waves,
  strength: Dumbbell,
  yoga: Flower2,
  pilates: StretchHorizontal,
  cardio: HeartPulse,
  rowing: Sailboat,
  climbing: MountainSnow,
  winter_sports: Snowflake,
  racket_sports: TennisBall,
  team_sports: Volleyball,
  martial_arts: Swords,
  golf: LandPlot,
  breathwork: Wind,
  multisport: Medal,
  other: Timer,
};
