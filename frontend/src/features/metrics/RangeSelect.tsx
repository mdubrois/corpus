import { useTranslation } from 'react-i18next';

import { subtle } from '../../shared/ui/styles';
import { ranges, type Range } from './ranges';

export default function RangeSelect({
  value,
  onChange,
}: {
  value: Range;
  onChange: (range: Range) => void;
}) {
  const { t } = useTranslation();
  return (
    <select
      aria-label={t('metrics.range')}
      value={value}
      onChange={(event) => onChange(event.target.value as Range)}
      className={`${subtle} max-w-full`}
    >
      {(Object.keys(ranges) as Range[]).map((key) => (
        <option key={key} value={key}>
          {t(`metrics.${key}`)}
        </option>
      ))}
    </select>
  );
}
