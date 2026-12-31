import { useQuery } from '@tanstack/react-query';
import { ArrowDownRight, ArrowUpRight, Maximize2, Minus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import type { Metric, MetricSeries } from '../../shared/api/types';
import { formatChange, formatDate, formatNumber } from '../../shared/i18n/format';
import { LoadError, Loading } from '../../shared/ui/States';
import { panel, sectionTitle, subtle } from '../../shared/ui/styles';
import MetricChart from './MetricChart';
import { toDisplayed, useUnits } from './metricDisplay';
import MetricDialog from './MetricDialog';
import { deviceMetrics, metricStyles } from './metricStyles';
import { ranges, type Range } from './ranges';
import RangeSelect from './RangeSelect';
import Sparkline from './Sparkline';

/** Every metric over a chosen period when detailed, except those of special devices that
 * have no measurement. Otherwise, for the home page: the last
 * 7 days, and only the metrics that have measurements. */
export default function MetricsPanel({ detailed = false }: { detailed?: boolean }) {
  const { t } = useTranslation();
  const [range, setRange] = useState<Range>('week');
  const [expanded, setExpanded] = useState<Metric | null>(null);
  const days = ranges[range];
  const metrics = useQuery({ queryKey: ['metrics', days], queryFn: () => api.metrics(days) });
  const to = new Date(metrics.dataUpdatedAt || 0);
  const from = new Date(to.getTime() - days * 86_400_000);
  const shown = metrics.data?.filter(
    ({ metric, points }) => points.length > 0 || (detailed && !deviceMetrics.has(metric)),
  );

  return (
    <section className={`${panel} p-5 sm:p-6`} aria-labelledby="metrics-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="metrics-heading" className={sectionTitle}>
            {t(detailed ? 'metrics.heading' : 'overview.vitals')}
          </h2>
          <p className="mt-1 text-sm text-muted">
            {t(detailed ? 'metrics.subtitle' : 'overview.period')}
          </p>
        </div>
        {detailed && <RangeSelect value={range} onChange={setRange} />}
      </div>
      {metrics.isPending && <Loading />}
      {metrics.isError && (
        <LoadError error={metrics.error} onRetry={() => void metrics.refetch()} />
      )}
      <div
        className={`mt-5 grid gap-3 ${detailed ? 'xl:grid-cols-3' : 'sm:grid-cols-2 xl:grid-cols-3'}`}
      >
        {shown?.map((series) => (
          <MetricCard
            key={series.metric}
            series={series}
            from={from}
            to={to}
            detailed={detailed}
            onExpand={() => setExpanded(series.metric)}
          />
        ))}
      </div>
      {shown?.length === 0 && <p className="text-sm text-muted">{t('metrics.empty')}</p>}
      {expanded && (
        <MetricDialog
          metric={expanded}
          series={metrics.data?.find(({ metric }) => metric === expanded)}
          from={from}
          to={to}
          range={range}
          onRange={setRange}
          onClose={() => setExpanded(null)}
        />
      )}
    </section>
  );
}

function MetricCard({
  series,
  from,
  to,
  detailed,
  onExpand,
}: {
  series: MetricSeries;
  from: Date;
  to: Date;
  detailed: boolean;
  onExpand: () => void;
}) {
  const { t } = useTranslation();
  const { icon: Icon, color, chip, digits } = metricStyles[series.metric];
  const { system, unitOf } = useUnits();
  const unit = unitOf(series.metric);
  const shown = (value: number) => toDisplayed(series.metric, value, system);
  const { change } = series;
  const ChangeIcon = !change ? Minus : change > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <article className="glass-layer min-w-0 rounded-[21px] p-3.5">
      <div className="flex items-center gap-2.5">
        <span className={`grid size-8 shrink-0 place-items-center rounded-[9px] ${chip}`}>
          <Icon size={17} aria-hidden="true" />
        </span>
        <h3 className="min-w-0 flex-1 text-sm font-bold">{t(`metric.${series.metric}`)}</h3>
        {detailed && series.points.length > 0 && (
          <button
            type="button"
            className={`${subtle} size-11 shrink-0 px-0`}
            aria-haspopup="dialog"
            aria-label={t('metrics.expand', { metric: t(`metric.${series.metric}`) })}
            title={t('metrics.expand', { metric: t(`metric.${series.metric}`) })}
            onClick={onExpand}
          >
            <Maximize2 size={16} aria-hidden="true" />
          </button>
        )}
      </div>
      {series.average === null ? (
        <p className="mt-2 text-sm text-muted">{t('metrics.empty')}</p>
      ) : (
        <>
          <div className="mt-2 flex flex-wrap items-end justify-between gap-1">
            <div>
              <div className="flex flex-wrap items-baseline gap-x-1.5">
                <span className="font-display text-[28px] leading-8 font-extrabold tracking-tight">
                  {formatNumber(shown(series.average), digits)}
                </span>
                <span className="text-sm text-muted">{unit}</span>
              </div>
              {change !== null && (
                <span
                  title={t('metrics.change')}
                  className={`mt-1 inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-bold ${chip}`}
                >
                  <ChangeIcon size={13} aria-hidden="true" />
                  {formatChange(shown(change), digits)} {unit}
                </span>
              )}
            </div>
            {!detailed && <Sparkline points={series.points} from={from} to={to} color={color} />}
          </div>
          {detailed && (
            <>
              <MetricChart
                points={series.points}
                from={from}
                to={to}
                color={color}
                label={t(`metric.${series.metric}`)}
                sourceName={(source) => t(`sources.${source}`)}
                formatValue={(value) => `${formatNumber(shown(value), digits)} ${unit}`}
              />
              <div className="flex justify-between text-xs text-muted">
                <span>{formatDate(from, { day: 'numeric', month: 'short' })}</span>
                <span>{t('common.today')}</span>
              </div>
            </>
          )}
        </>
      )}
    </article>
  );
}
