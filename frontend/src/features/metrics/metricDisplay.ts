import { useTranslation } from 'react-i18next';

import type { Metric, UnitSystem } from '../../shared/api/types';
import { useSession } from '../auth/useSession';
import { metricLimits } from './metricStyles';

/** Metrics with another unit in the imperial system: its name, and its size in the
 * stored unit. */
const imperial: Partial<Record<Metric, { unit: 'inches' | 'pounds'; size: number }>> = {
  height: { unit: 'inches', size: 2.54 },
  weight: { unit: 'pounds', size: 0.45359237 },
  fat_mass: { unit: 'pounds', size: 0.45359237 },
  fat_free_mass: { unit: 'pounds', size: 0.45359237 },
  muscle_mass: { unit: 'pounds', size: 0.45359237 },
  bone_mass: { unit: 'pounds', size: 0.45359237 },
};
const converted = (metric: Metric, system: UnitSystem) =>
  system === 'imperial' ? imperial[metric] : undefined;

/** Whether its unit depends on the user's unit system. */
export const hasTwoUnits = (metric: Metric): boolean => metric in imperial;

/** From the stored unit, always metric, to the one the user reads. */
export function toDisplayed(metric: Metric, value: number, system: UnitSystem): number {
  return value / (converted(metric, system)?.size ?? 1);
}

/** From what the user typed to the stored unit. */
export function toStored(metric: Metric, value: number, system: UnitSystem): number {
  const other = converted(metric, system);
  return other ? Math.round(value * other.size * 100) / 100 : value;
}

/** Limits of the input, in the unit the user types. Rounded inwards, so that what the
 * input accepts is also accepted by the backend. */
export function displayedLimits(metric: Metric, system: UnitSystem) {
  const limits = metricLimits[metric];
  const other = converted(metric, system);
  if (!other) return limits;
  return {
    ...limits,
    min: Math.ceil(limits.min / other.size),
    max: Math.floor(limits.max / other.size),
  };
}

/** The user's unit system, and the name of a metric's unit in it. */
export function useUnits() {
  const { t } = useTranslation();
  const system: UnitSystem = useSession().data?.unit_system ?? 'metric';
  const unitOf = (metric: Metric) => t(`unit.${converted(metric, system)?.unit ?? metric}`);
  return { system, unitOf };
}
