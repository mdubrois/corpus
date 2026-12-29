import { useTranslation } from 'react-i18next';

import type { Metric, MetricSeries } from '../../shared/api/types';
import { formatChange, formatDate, formatNumber } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { Loading } from '../../shared/ui/States';
import { CHART_HEIGHT } from './chartPoints';
import MetricChart from './MetricChart';
import { toDisplayed, useUnits } from './metricDisplay';
import { metricStyles } from './metricStyles';
import type { Range } from './ranges';
import RangeSelect from './RangeSelect';

/** One metric in detail: a large chart with its scale, and the figures of the period. */
export default function MetricDialog({
  metric,
  series,
  from,
  to,
  range,
  onRange,
  onClose,
}: {
  metric: Metric;
  /** Not there while another period loads. */
  series: MetricSeries | undefined;
  from: Date;
  to: Date;
  range: Range;
  onRange: (range: Range) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { color, digits } = metricStyles[metric];
  const { system, unitOf } = useUnits();
  const unit = unitOf(metric);
  const shown = (value: number) => toDisplayed(metric, value, system);
  const format = (value: number) => `${formatNumber(shown(value), digits)} ${unit}`;
  const day = (date: Date | string) =>
    formatDate(date, {
      day: 'numeric',
      month: 'short',
      ...(range === 'year' && { year: 'numeric' }),
    });

  const values = series?.points.map((point) => point.value) ?? [];
  const low = Math.min(...values);
  const high = Math.max(...values);
  // Where placePoints draws the highest, middle and lowest value.
  const scale =
    low === high
      ? [[low, 26]]
      : [
          [high, 9],
          [(low + high) / 2, 26],
          [low, 43],
        ];
  const middle = new Date((from.getTime() + to.getTime()) / 2);
  const latest = series?.points.at(-1);

  return (
    <Dialog wide title={t(`metric.${metric}`)} onClose={onClose}>
      <RangeSelect value={range} onChange={onRange} />
      {!series && <Loading />}
      {series && !latest && <p className="mt-4 text-sm text-muted">{t('metrics.empty')}</p>}
      {series && latest && (
        <>
          <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {[
              [t('metrics.latest'), `${format(latest.value)} · ${day(latest.occurred_at)}`],
              [t('metrics.average'), series.average === null ? null : format(series.average)],
              [t('metrics.lowest'), format(low)],
              [t('metrics.highest'), format(high)],
              [
                t('metrics.evolution'),
                series.change === null
                  ? null
                  : `${formatChange(shown(series.change), digits)} ${unit}`,
              ],
            ].map(
              ([name, value]) =>
                value && (
                  <div key={name} className="glass-layer rounded-2xl px-3 py-2">
                    <dt className="text-xs font-bold text-muted">{name}</dt>
                    <dd className="font-display text-lg font-extrabold">{value}</dd>
                  </div>
                ),
            )}
          </dl>
          {/* Room above for the value shown over the highest point. */}
          <div className="mt-12 flex gap-2">
            <div aria-hidden="true" className="relative w-14 shrink-0 text-xs text-muted">
              {scale.map(([value, y]) => (
                <span
                  key={y}
                  className="absolute end-0 -translate-y-1/2"
                  style={{ top: `${(y! / CHART_HEIGHT) * 100}%` }}
                >
                  {formatNumber(shown(value!), digits)}
                </span>
              ))}
            </div>
            <div className="min-w-0 flex-1">
              <MetricChart
                points={series.points}
                from={from}
                to={to}
                color={color}
                label={t(`metric.${metric}`)}
                sourceName={(source) => t(`sources.${source}`)}
                formatValue={format}
                height="h-[max(14rem,48dvh)]"
              />
              <div className="mt-1 flex justify-between text-xs text-muted">
                <span>{day(from)}</span>
                <span>{day(middle)}</span>
                <span>{t('common.today')}</span>
              </div>
            </div>
          </div>
        </>
      )}
    </Dialog>
  );
}
