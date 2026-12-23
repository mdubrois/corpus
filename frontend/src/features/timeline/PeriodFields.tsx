import { useTranslation } from 'react-i18next';

import { control, subtle } from '../../shared/ui/styles';
import { periods, rangeOf, type Period, type Range } from './period';

/** Filter on dates: a preset, or two days to choose. */
export default function PeriodFields({
  label,
  period,
  range,
  onChange,
}: {
  label?: string;
  period: Period;
  range: Range;
  onChange: (period: Period, range: Range) => void;
}) {
  const { t } = useTranslation();
  return (
    <>
      <select
        aria-label={label ?? t('timeline.periodLabel')}
        className={subtle}
        value={period}
        onChange={(event) => {
          const chosen = event.target.value as Period;
          onChange(chosen, rangeOf(chosen, range));
        }}
      >
        {periods.map((key) => (
          <option key={key} value={key}>
            {t(`timeline.period.${key}`)}
          </option>
        ))}
      </select>
      {period === 'custom' && (
        <>
          <label className="flex items-center gap-2 text-sm font-bold">
            {t('timeline.from')}
            <input
              type="date"
              className={control}
              max={range.to || undefined}
              value={range.from}
              onChange={(event) => onChange(period, { ...range, from: event.target.value })}
            />
          </label>
          <label className="flex items-center gap-2 text-sm font-bold">
            {t('timeline.to')}
            <input
              type="date"
              className={control}
              min={range.from || undefined}
              value={range.to}
              onChange={(event) => onChange(period, { ...range, to: event.target.value })}
            />
          </label>
        </>
      )}
    </>
  );
}
