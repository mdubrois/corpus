import { useTranslation } from 'react-i18next';

import type { Entry, Metric } from '../../shared/api/types';
import { formatNumber } from '../../shared/i18n/format';
import { toDisplayed, useUnits } from './metricDisplay';
import { metricStyles } from './metricStyles';

type Reading = Extract<Entry, { kind: 'reading' }>;

/** The name and the value of each metric of a reading, in the user's units. */
export function useReadingValues() {
  const { t } = useTranslation();
  const { system, unitOf } = useUnits();
  return (reading: Reading) =>
    (Object.keys(metricStyles) as Metric[]).flatMap((metric) => {
      const value = reading.values[metric];
      if (value === undefined) return [];
      const shown = formatNumber(toDisplayed(metric, value, system), metricStyles[metric].digits);
      return [{ name: t(`metric.${metric}`), value: `${shown} ${unitOf(metric)}` }];
    });
}
