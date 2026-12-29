import {
  AlarmClock,
  BatteryCharging,
  BedDouble,
  Brain,
  Droplets,
  Flame,
  Footprints,
  Gauge,
  HeartPulse,
  Moon,
  Ruler,
  Scale,
  Star,
  Timer,
  Wind,
  type LucideIcon,
} from 'lucide-react';

import type { Metric } from '../../shared/api/types';

/** Metrics offered when typing a measurement. The others come from a tracker. */
export const metricKeys: Metric[] = [
  'resting_heart_rate',
  'sleep_hours',
  'steps',
  'weight',
  'height',
];

const heart = {
  color: 'var(--chart-heart)',
  chip: 'bg-(--chip-heart) text-(--chip-heart-ink)',
  digits: 0,
};
const rest = {
  color: 'var(--chart-sleep)',
  chip: 'bg-(--chip-sleep) text-(--chip-sleep-ink)',
  digits: 0,
};
const effort = {
  color: 'var(--chart-steps)',
  chip: 'bg-(--chip-steps) text-(--chip-steps-ink)',
  digits: 0,
};

export const metricStyles: Record<
  Metric,
  { icon: LucideIcon; color: string; chip: string; digits: number }
> = {
  resting_heart_rate: { icon: HeartPulse, ...heart },
  sleep_hours: { icon: Moon, ...rest, digits: 1 },
  deep_sleep_hours: { icon: BedDouble, ...rest, digits: 1 },
  rem_sleep_hours: { icon: Brain, ...rest, digits: 1 },
  awake_minutes: { icon: AlarmClock, ...rest },
  sleep_score: { icon: Star, ...rest },
  steps: { icon: Footprints, ...effort },
  active_calories: { icon: Flame, ...effort },
  intensity_minutes: { icon: Timer, ...effort },
  stress: { icon: Gauge, ...rest },
  body_battery: { icon: BatteryCharging, ...rest },
  respiration: { icon: Wind, ...heart },
  spo2: { icon: Droplets, ...heart },
  weight: { icon: Scale, ...effort, digits: 1 },
  height: { icon: Ruler, ...effort, digits: 1 },
};

/** Same limits as METRIC_BOUNDS in the backend, which has the last word. */
export const metricLimits: Record<Metric, { min: number; max: number; step: number }> = {
  resting_heart_rate: { min: 20, max: 250, step: 1 },
  sleep_hours: { min: 0, max: 24, step: 0.1 },
  deep_sleep_hours: { min: 0, max: 24, step: 0.1 },
  rem_sleep_hours: { min: 0, max: 24, step: 0.1 },
  awake_minutes: { min: 0, max: 1440, step: 1 },
  sleep_score: { min: 0, max: 100, step: 1 },
  steps: { min: 0, max: 200_000, step: 1 },
  active_calories: { min: 0, max: 50_000, step: 1 },
  intensity_minutes: { min: 0, max: 1440, step: 1 },
  stress: { min: 0, max: 100, step: 1 },
  body_battery: { min: 0, max: 100, step: 1 },
  respiration: { min: 1, max: 100, step: 1 },
  spo2: { min: 1, max: 100, step: 1 },
  weight: { min: 1, max: 500, step: 0.1 },
  height: { min: 30, max: 280, step: 0.1 },
};
