import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';

import type { Entry, Metric } from '../../shared/api/types';
import { formatBytes, formatDay, formatNumber } from '../../shared/i18n/format';
import { documentType } from '../documents/documentType';
import { hasTwoUnits, toDisplayed, useUnits } from '../metrics/metricDisplay';
import { useReadingValues } from '../metrics/useReadingValues';

/** Value of a measurement with its unit, in the user's unit system. */
export function useMeasurementText(): (entry: Extract<Entry, { kind: 'measurement' }>) => string {
  const { system, unitOf } = useUnits();
  return ({ metric, value, unit }) => {
    const shown = metric ? toDisplayed(metric, value, system) : value;
    return `${formatNumber(shown, metric && hasTwoUnits(metric) ? 1 : 2)} ${metric ? unitOf(metric) : unit}`;
  };
}

/** Title of an activity that the user has not named: its sport, then its title in the app
 * it comes from. */
export const activityTitle = (
  { sport, source_title }: Extract<Entry, { kind: 'activity' }>,
  t: TFunction,
) => [t(`sport.${sport}`), source_title].filter(Boolean).join(' - ');

/** Title and detail line of an entry, in the user's language. Old entries have no name:
 * what they are about is shown instead. */
export function useEntryText(): (entry: Entry) => { title: string; detail: string } {
  const { t } = useTranslation();
  const measurementText = useMeasurementText();
  const readingValues = useReadingValues();
  const { system, unitOf } = useUnits();
  const join = (...parts: (string | false | null | undefined)[]) =>
    parts.filter(Boolean).join(' · ');
  const period = (end: string | null) =>
    end ? t('entry.until', { date: formatDay(end, { dateStyle: 'medium' }) }) : t('entry.ongoing');

  return (entry) => {
    switch (entry.kind) {
      case 'symptom': {
        const zone = t(`zones.${entry.zone}`);
        const title = entry.name || zone;
        const severity = t('common.outOfTen', { value: entry.severity });
        return { title, detail: join(title !== zone && zone, entry.description, severity) };
      }
      case 'measurement': {
        const { metric } = entry;
        return {
          title: entry.name || (metric ? t(`metric.${metric}`) : t('kind.measurement')),
          detail: join(measurementText(entry), entry.description),
        };
      }
      case 'medication':
        return {
          title: entry.name,
          detail: join(
            entry.posology || entry.ingredients.join(', '),
            entry.description,
            period(entry.end_date),
          ),
        };
      case 'condition':
        return {
          title: entry.name,
          detail: join(
            entry.zone && t(`zones.${entry.zone}`),
            entry.description,
            period(entry.end_date),
          ),
        };
      case 'food_supplement':
        return {
          title: entry.name,
          detail: join(
            entry.brand,
            entry.posology,
            (entry.nutrients.length ? entry.nutrients : entry.ingredients).join(', '),
            entry.description,
            period(entry.end_date),
          ),
        };
      case 'activity': {
        const sport = t(`sport.${entry.sport}`);
        const minutes = (Date.parse(entry.end_time) - Date.parse(entry.start_time)) / 60_000;
        return {
          title: entry.name || activityTitle(entry, t),
          detail: join(
            entry.name && entry.name !== sport && sport,
            t('entry.minutes', { value: formatNumber(minutes) }),
            entry.distance_m !== null &&
              t('entry.kilometres', { value: formatNumber(entry.distance_m / 1000, 1) }),
            entry.average_heart_rate_bpm != null &&
              `${formatNumber(entry.average_heart_rate_bpm)} ${t('unit.resting_heart_rate')}`,
            entry.calories_kcal !== null &&
              `${formatNumber(entry.calories_kcal)} ${t('unit.active_calories')}`,
            entry.description,
          ),
        };
      }
      case 'daily_summary': {
        const value = (metric: Metric, amount: number | null | undefined, digits = 0) =>
          amount != null &&
          `${t(`metric.${metric}`)} ${formatNumber(toDisplayed(metric, amount, system), digits)} ${unitOf(metric)}`;
        const asleep = entry.sleep?.duration_s;
        const { steps, floors, intensity_minutes: intensity } = entry;
        return {
          title: t('entry.dailySummary', { source: t(`sources.${entry.source}`) }),
          detail: join(
            steps?.count != null && `${formatNumber(steps.count)} ${t('unit.steps')}`,
            steps?.distance_m != null &&
              t('entry.kilometres', { value: formatNumber(steps.distance_m / 1000, 1) }),
            floors?.ascended != null && t('entry.floors', { value: formatNumber(floors.ascended) }),
            value('resting_heart_rate', entry.heart_rate?.resting_bpm),
            value('active_calories', entry.calories?.active_kcal),
            value(
              'intensity_minutes',
              intensity && (intensity.moderate ?? 0) + (intensity.vigorous ?? 0),
            ),
            value('stress', entry.stress?.average),
            value('body_battery', entry.body_battery?.max),
            value('respiration', entry.respiration?.average),
            value('spo2', entry.spo2?.average_pct),
            value('sleep_hours', asleep && asleep / 3600, 1),
            value('weight', entry.weight?.weight_kg, 1),
            value('readiness_score', entry.readiness?.score),
            value('hrv', entry.sleep?.average_hrv_ms),
          ),
        };
      }
      case 'reading':
        return {
          title: t('entry.reading', { source: t(`sources.${entry.source}`) }),
          detail: join(...readingValues(entry).map(({ name, value }) => `${name} ${value}`)),
        };
      case 'analysis':
        return {
          title: entry.name || t('kind.analysis'),
          detail: entry.is_sample ? t('agent.sampleText') : entry.description,
        };
      case 'note':
        return {
          title: entry.name || t('kind.note'),
          detail: join(entry.zone && t(`zones.${entry.zone}`), entry.description) || t('kind.note'),
        };
      case 'appointment': {
        const kind = entry.category
          ? t(`appointmentCategory.${entry.category}`)
          : t('kind.appointment');
        return {
          title: entry.name || kind,
          detail:
            join(entry.hidden && t('calendar.hidden'), entry.category && kind, entry.description) ||
            kind,
        };
      }
      case 'document': {
        const type = documentType(entry);
        return {
          title: entry.name,
          detail: join(
            t(`documents.type.${type}`),
            type === 'sequence' && t('documents.images', { count: entry.sizes.length }),
            formatBytes(entry.sizes.reduce((total, size) => total + size, 0)),
            entry.description,
          ),
        };
      }
    }
  };
}
