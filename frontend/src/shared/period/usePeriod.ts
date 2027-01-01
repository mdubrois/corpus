import { useState } from 'react';

import type { Period, Range } from './period';

/** State of a filter on dates: what `PeriodFields` needs, no limit at first. */
export function usePeriod() {
  const [period, setPeriod] = useState<Period>('all');
  const [range, setRange] = useState<Range>({ from: '', to: '' });
  const onChange = (chosen: Period, days: Range) => {
    setPeriod(chosen);
    setRange(days);
  };
  return { period, range, onChange };
}
