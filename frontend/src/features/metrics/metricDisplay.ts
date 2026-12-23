import { useTranslation } from 'react-i18next';

import type { Metric, UnitSystem } from '../../shared/api/types';
import { useSession } from '../auth/useSession';
import { metricLimits } from './metricStyles';

const CM_PER_INCH = 2.54;
const inInches = (metric: Metric, system: UnitSystem) =>
  metric === 'height' && system === 'imperial';

/** From the stored unit, always metric, to the one the user reads. */
export function toDisplayed(metric: Metric, value: number, system: UnitSystem): number {
  return inInches(metric, system) ? value / CM_PER_INCH : value;
}

/** From what the user typed to the stored unit. */
export function toStored(metric: Metric, value: number, system: UnitSystem): number {
  return inInches(metric, system) ? Math.round(value * CM_PER_INCH * 100) / 100 : value;
}

/** Limits of the input, in the unit the user types. Rounded inwards, so that what the
 * input accepts is also accepted by the backend. */
export function displayedLimits(metric: Metric, system: UnitSystem) {
  const limits = metricLimits[metric];
  if (!inInches(metric, system)) return limits;
  return {
    ...limits,
    min: Math.ceil(limits.min / CM_PER_INCH),
    max: Math.floor(limits.max / CM_PER_INCH),
  };
}

/** The user's unit system, and the name of a metric's unit in it. */
export function useUnits() {
  const { t } = useTranslation();
  const system: UnitSystem = useSession().data?.unit_system ?? 'metric';
  const unitOf = (metric: Metric) =>
    inInches(metric, system) ? t('unit.inches') : t(`unit.${metric}`);
  return { system, unitOf };
}
