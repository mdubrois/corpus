import { ArrowLeft } from 'lucide-react';
import { lazy, Suspense, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Entry, Metric } from '../../shared/api/types';
import { formatDate, formatDay, formatList, formatNumber } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { LoadError, Loading } from '../../shared/ui/States';
import { textAction } from '../../shared/ui/styles';
import AnalysisView from '../agent/AnalysisView';
import AddDocumentsButton from '../documents/AddDocumentsButton';
import { useDocuments } from '../documents/useDocuments';
import DiscussionBadge from '../entries/DiscussionBadge';
import { entryDate, formatEntryDate, isDayOnly } from '../entries/entryDate';
import { conditionIds } from '../entries/entryForm';
import { useAllEntries } from '../entries/useEntries';
import { useEntryText, useMeasurementText } from '../entries/useEntryText';
import { toDisplayed, useUnits } from '../metrics/metricDisplay';
import { useReadingValues } from '../metrics/useReadingValues';

const DocumentView = lazy(() => import('../documents/DocumentView'));

/** Everything known about an entry, read-only, with the entries linked to it. Those open
 * in the same dialog. */
export default function EntryDetails({ entry, onClose }: { entry: Entry; onClose: () => void }) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  const [followed, setFollowed] = useState<Entry[]>([]);
  const shown = followed.at(-1) ?? entry;

  return (
    <Dialog title={entryText(shown).title} onClose={onClose} wide={shown.kind === 'document'}>
      {followed.length > 0 && (
        <button
          type="button"
          className={textAction}
          onClick={() => setFollowed(followed.slice(0, -1))}
        >
          <ArrowLeft size={16} aria-hidden="true" />
          {t('details.back')}
        </button>
      )}
      <EntryContent entry={shown} onFollow={(other) => setFollowed([...followed, other])} />
    </Dialog>
  );
}

/** The fields, the content and the linked entries, in a dialog or on a page. */
export function EntryContent({
  entry: shown,
  onFollow,
}: {
  entry: Entry;
  onFollow: (entry: Entry) => void;
}) {
  const { t } = useTranslation();
  const all = useAllEntries();
  const documents = useDocuments();
  const wanted = links(shown);
  const isRelated = (other: Entry) =>
    other.id !== shown.id && (wanted.includes(other.id) || links(other).includes(shown.id));
  // Documents are listed apart. Those of an appointment or a condition have their own
  // section.
  const hasDocuments = shown.kind === 'appointment' || shown.kind === 'condition';
  const linked = hasDocuments ? [] : (documents.data ?? []).filter(isRelated);
  const related = [...(all.data ?? []).filter(isRelated), ...linked];

  return (
    <>
      <div className="mb-3">
        <p className="text-sm font-bold text-violet">{t(`kind.${shown.kind}`)}</p>
        <DiscussionBadge entry={shown} />
      </div>
      {shown.kind !== 'analysis' ? (
        <Fields entry={shown} />
      ) : (
        all.data && <AnalysisView analysis={shown} entries={all.data} />
      )}
      {shown.kind === 'document' && (
        <Suspense fallback={<Loading />}>
          <DocumentView key={shown.id} document={shown} />
        </Suspense>
      )}
      {hasDocuments && (
        <section className="mt-5">
          <h3 className="text-sm font-bold">{t('nav.documents')}</h3>
          {documents.isPending && <Loading />}
          {documents.isError && (
            <LoadError error={documents.error} onRetry={() => void documents.refetch()} />
          )}
          <EntryLinks entries={(documents.data ?? []).filter(isRelated)} onFollow={onFollow} />
          <div className="mt-2">
            <AddDocumentsButton
              key={shown.id}
              {...{ [shown.kind === 'condition' ? 'conditionIds' : 'appointmentIds']: [shown.id] }}
            />
          </div>
        </section>
      )}
      {all.isPending && <Loading />}
      {all.isError && <LoadError error={all.error} onRetry={() => void all.refetch()} />}
      {related.length > 0 && (
        <section className="mt-5">
          <h3 className="text-sm font-bold">{t('details.related')}</h3>
          <EntryLinks entries={related} onFollow={onFollow} />
        </section>
      )}
    </>
  );
}

function EntryLinks({ entries, onFollow }: { entries: Entry[]; onFollow: (entry: Entry) => void }) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  return (
    <ul className="mt-1 divide-y divide-line">
      {entries.map((entry) => (
        <li key={entry.id}>
          <button
            type="button"
            className="flex min-h-11 w-full items-center justify-between gap-3 py-2 text-start text-sm hover:text-violet"
            onClick={() => onFollow(entry)}
          >
            <span className="min-w-0 break-words">
              <span className="font-bold">{entryText(entry).title}</span>{' '}
              <span className="text-muted">{t(`kind.${entry.kind}`)}</span>
            </span>
            <span className="shrink-0 text-muted">{formatEntryDate(entry)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** Ids of the entries this one refers to. */
function links(entry: Entry): string[] {
  const lists = Object.entries(entry)
    .filter(([name]) => name.endsWith('_ids'))
    .flatMap(([, ids]) => ids as string[]);
  return [...conditionIds(entry), ...lists];
}

function Fields({ entry }: { entry: Exclude<Entry, { kind: 'analysis' }> }) {
  const rows = useRows()(entry).filter(([, value]) => value);
  return (
    <dl className="space-y-3 text-sm">
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt className="text-muted">{name}</dt>
          <dd className="break-words whitespace-pre-line">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Readable words from the code of a tag of Oura, which only exists in English. */
const tagName = (code: string) => {
  const words = code.replace(/^(tag_)?(generic_)?/, '').replaceAll('_', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
};

type Row = [name: string, value: string | false | null | undefined];

function useRows(): (entry: Exclude<Entry, { kind: 'analysis' }>) => Row[] {
  const { t } = useTranslation();
  const measurementText = useMeasurementText();
  const readingValues = useReadingValues();
  const { system, unitOf } = useUnits();
  const day = (value: string) => formatDay(value, { dateStyle: 'long' });
  const time = (value: string) => formatDate(value, { timeStyle: 'short' });
  const moment = (value: string) => formatDate(value, { dateStyle: 'long', timeStyle: 'short' });
  const kilometres = (metres: number | null | undefined) =>
    metres != null && t('entry.kilometres', { value: formatNumber(metres / 1000, 1) });
  /** The values that are known, each with its name: "min 50 · max 140 bpm". */
  const values = (unit: string, ...parts: [string, number | false | null | undefined][]) => {
    const known = parts.filter(([, value]) => value != null && value !== false);
    const text = known.map(([name, value]) => `${name} ${formatNumber(value || 0)}`).join(' · ');
    return text && `${text} ${unit}`.trim();
  };

  /** One value of a known metric, with its unit. */
  const measured = (metric: Metric, value: number | null | undefined, digits = 0) =>
    value != null &&
    `${formatNumber(toDisplayed(metric, value, system), digits)} ${unitOf(metric)}`;
  /** A time of the local clock, from seconds after midnight. */
  const clock = (seconds: number) =>
    new Date(Date.UTC(2000, 0, 1) + seconds * 1000).toISOString().slice(11, 16);

  const inMinutes = (seconds: number | null | undefined) => seconds != null && seconds / 60;
  const minutes = (seconds: number | null | undefined) =>
    seconds != null && t('entry.minutes', { value: formatNumber(seconds / 60) });
  const kmh = (speed: number | null | undefined) => speed != null && speed * 3.6;

  const when = (entry: Exclude<Entry, { kind: 'analysis' }>): Row[] => {
    if ('start_date' in entry)
      return [
        [t('entry.startDate'), day(entry.start_date)],
        [t('entry.endTime'), entry.end_date ? day(entry.end_date) : t('entry.ongoing')],
      ];
    if ('start_time' in entry)
      return [
        [t('entry.startTime'), moment(entry.start_time)],
        [t('entry.endTime'), moment(entry.end_time)],
      ];
    return [
      isDayOnly(entry)
        ? [t('details.day'), day(entryDate(entry))]
        : [t('entry.date'), moment(entryDate(entry))],
    ];
  };

  const specific = (entry: Exclude<Entry, { kind: 'analysis' }>): Row[] => {
    switch (entry.kind) {
      case 'symptom':
        return [[t('details.severity'), t('common.outOfTen', { value: entry.severity })]];
      case 'measurement':
        return [
          [t('entry.metric'), entry.metric && t(`metric.${entry.metric}`)],
          [t('entry.plainValue'), measurementText(entry)],
        ];
      case 'medication':
        return [
          [t('details.dosage'), entry.posology],
          [t('details.ingredients'), formatList(entry.ingredients)],
        ];
      case 'food_supplement':
        return [
          [t('details.brand'), entry.brand],
          [t('details.dosage'), entry.posology],
          [t('details.nutrients'), formatList(entry.nutrients)],
          [t('details.allIngredients'), formatList(entry.ingredients)],
        ];
      case 'activity': {
        const seconds = (Date.parse(entry.end_time) - Date.parse(entry.start_time)) / 1000;
        return [
          [t('details.source'), entry.source && t(`sources.${entry.source}`)],
          [t('entry.sport'), t(`sport.${entry.sport}`)],
          [t('details.duration'), minutes(seconds)],
          [t('details.movingTime'), minutes(entry.duration_s)],
          [t('details.distance'), kilometres(entry.distance_m)],
          [
            t('details.calories'),
            entry.calories_kcal !== null &&
              `${formatNumber(entry.calories_kcal)} ${t('unit.active_calories')}`,
          ],
          [
            t('details.speed'),
            values(
              t('details.speedUnit'),
              [t('details.average'), kmh(entry.average_speed_mps)],
              [t('details.max'), kmh(entry.max_speed_mps)],
            ),
          ],
          [
            t('details.elevation'),
            entry.elevation_gain_m != null &&
              t('details.metres', { value: formatNumber(entry.elevation_gain_m) }),
          ],
          [
            t('details.heartRate'),
            values(
              t('unit.resting_heart_rate'),
              [t('details.average'), entry.average_heart_rate_bpm],
              [t('details.max'), entry.max_heart_rate_bpm],
            ),
          ],
          [
            t('details.zones'),
            values(
              t('unit.intensity_minutes'),
              ...(entry.heart_rate_zones_s ?? []).map((time, index): [string, number | false] => [
                t('details.zone', { number: index + 1 }),
                inMinutes(time),
              ]),
            ),
          ],
          [
            t('metric.intensity_minutes'),
            values(
              t('unit.intensity_minutes'),
              [t('details.moderate'), entry.moderate_minutes],
              [t('details.vigorous'), entry.vigorous_minutes],
            ),
          ],
          [
            t('details.vo2Max'),
            entry.vo2_max != null && `${formatNumber(entry.vo2_max, 1)} ${t('details.vo2MaxUnit')}`,
          ],
          [
            t('details.trainingEffect'),
            [
              entry.aerobic_effect != null &&
                `${t('details.aerobic')} ${formatNumber(entry.aerobic_effect, 1)}`,
              entry.anaerobic_effect != null &&
                `${t('details.anaerobic')} ${formatNumber(entry.anaerobic_effect, 1)}`,
            ]
              .filter(Boolean)
              .join(' · '),
          ],
          [
            t('details.trainingLoad'),
            entry.training_load != null && formatNumber(entry.training_load),
          ],
          [
            t('details.bodyBatteryChange'),
            entry.body_battery_change != null && formatNumber(entry.body_battery_change),
          ],
          [t('metric.hrv'), measured('hrv', entry.average_hrv_ms)],
          [t('details.mood'), entry.mood && t(`mood.${entry.mood}`)],
        ];
      }
      case 'appointment':
        return [
          [t('entry.category'), entry.category && t(`appointmentCategory.${entry.category}`)],
          [t('details.location'), entry.location],
          [t('details.source'), entry.source && t('calendar.title')],
        ];
      case 'reading':
        return [
          [t('details.source'), t(`sources.${entry.source}`)],
          ...readingValues(entry).map(({ name, value }): Row => [name, value]),
        ];
      case 'daily_summary': {
        const { steps, floors, calories, stress, respiration, spo2, sleep, weight } = entry;
        const { heart_rate: heart, intensity_minutes: intensity, body_battery: battery } = entry;
        const [min, max, average] = [t('details.min'), t('details.max'), t('details.average')];
        const resting = t('details.resting');
        const { bedtime, readiness, resilience, movement, cardio, profile, tags } = entry;
        return [
          [t('details.source'), t(`sources.${entry.source}`)],
          [t('metric.steps'), steps?.count != null && formatNumber(steps.count)],
          [t('details.distance'), kilometres(steps?.distance_m)],
          [
            t('details.floors'),
            values(
              '',
              [t('details.ascended'), floors?.ascended],
              [t('details.descended'), floors?.descended],
            ),
          ],
          [
            t('details.calories'),
            values(
              t('unit.active_calories'),
              [t('details.active'), calories?.active_kcal],
              [resting, calories?.resting_kcal],
            ),
          ],
          [
            t('details.heartRate'),
            values(
              t('unit.resting_heart_rate'),
              [resting, heart?.resting_bpm],
              [min, heart?.min_bpm],
              [max, heart?.max_bpm],
            ),
          ],
          [
            t('metric.intensity_minutes'),
            values(
              t('unit.intensity_minutes'),
              [t('details.moderate'), intensity?.moderate],
              [t('details.vigorous'), intensity?.vigorous],
            ),
          ],
          [
            t('metric.stress'),
            values(t('unit.stress'), [average, stress?.average], [max, stress?.max]),
          ],
          [
            t('metric.body_battery'),
            values(
              '',
              [min, battery?.min],
              [max, battery?.max],
              [t('details.charged'), battery?.charged],
              [t('details.drained'), battery?.drained],
            ),
          ],
          [
            t('metric.respiration'),
            values(
              t('unit.respiration'),
              [average, respiration?.average],
              [min, respiration?.min],
              [max, respiration?.max],
            ),
          ],
          [
            t('metric.spo2'),
            values(t('unit.spo2'), [average, spo2?.average_pct], [min, spo2?.min_pct]),
          ],
          [
            t('details.night'),
            sleep?.start_time &&
              sleep.end_time &&
              t('details.nightTimes', { start: time(sleep.start_time), end: time(sleep.end_time) }),
          ],
          [
            t('metric.sleep_hours'),
            sleep?.duration_s != null &&
              `${formatNumber(sleep.duration_s / 3600, 1)} ${t('unit.sleep_hours')}`,
          ],
          [
            t('details.sleepStages'),
            values(
              t('unit.awake_minutes'),
              [t('details.deep'), inMinutes(sleep?.deep_s)],
              [t('details.light'), inMinutes(sleep?.light_s)],
              [t('details.rem'), inMinutes(sleep?.rem_s)],
            ),
          ],
          [t('metric.awake_minutes'), minutes(sleep?.awake_s)],
          [t('details.awakeCount'), sleep?.awake_count != null && formatNumber(sleep.awake_count)],
          [t('details.nap'), minutes(sleep?.nap_s)],
          [
            t('metric.sleep_score'),
            sleep?.score != null && `${formatNumber(sleep.score)} ${t('unit.sleep_score')}`,
          ],
          [
            t('metric.weight'),
            weight?.weight_kg != null &&
              `${formatNumber(toDisplayed('weight', weight.weight_kg, system), 1)} ${unitOf('weight')}`,
          ],
          [t('metric.sleep_efficiency'), measured('sleep_efficiency', sleep?.efficiency_pct)],
          [t('metric.sleep_latency'), minutes(sleep?.latency_s)],
          [
            t('metric.sleeping_heart_rate'),
            measured('sleeping_heart_rate', sleep?.average_heart_rate_bpm),
          ],
          [t('metric.hrv'), measured('hrv', sleep?.average_hrv_ms)],
          [
            t('details.restlessPeriods'),
            sleep?.restless_periods != null && formatNumber(sleep.restless_periods),
          ],
          [t('details.bedtimeAdvice'), bedtime?.advice && t(`bedtimeAdvice.${bedtime.advice}`)],
          [
            t('details.bestBedtime'),
            bedtime?.earliest_s != null &&
              bedtime.latest_s != null &&
              t('details.nightTimes', {
                start: clock(bedtime.earliest_s),
                end: clock(bedtime.latest_s),
              }),
          ],
          [t('metric.readiness_score'), measured('readiness_score', readiness?.score)],
          [
            t('metric.temperature_deviation'),
            measured('temperature_deviation', readiness?.temperature_deviation_c, 1),
          ],
          [
            t('details.temperatureTrend'),
            measured('temperature_deviation', readiness?.temperature_trend_c, 1),
          ],
          [t('details.resilience'), resilience?.level && t(`resilience.${resilience.level}`)],
          [t('details.stressLevel'), stress?.level && t(`stressLevel.${stress.level}`)],
          [t('metric.stress_minutes'), minutes(stress?.high_s)],
          [t('metric.recovery_minutes'), minutes(stress?.recovery_s)],
          [t('metric.activity_score'), measured('activity_score', movement?.score)],
          [t('details.sedentary'), minutes(movement?.sedentary_s)],
          [t('metric.vo2_max'), measured('vo2_max', cardio?.vo2_max, 1)],
          [t('metric.vascular_age'), measured('vascular_age', cardio?.vascular_age)],
          [
            t('metric.pulse_wave_velocity'),
            measured('pulse_wave_velocity', cardio?.pulse_wave_velocity_mps, 1),
          ],
          [
            t('metric.breathing_disturbance'),
            measured('breathing_disturbance', spo2?.breathing_disturbance_index),
          ],
          [t('details.restMode'), entry.rest_mode && t('details.restModeOn')],
          [
            t('details.tags'),
            tags
              .map(({ name, code, comment }) =>
                [name || tagName(code), comment].filter(Boolean).join(' : '),
              )
              .join('\n'),
          ],
          [
            t('details.profile'),
            profile &&
              [
                profile.age != null && `${formatNumber(profile.age)} ${t('unit.vascular_age')}`,
                profile.biological_sex && t(`biologicalSex.${profile.biological_sex}`),
                measured('height', profile.height_cm),
                measured('weight', profile.weight_kg, 1),
              ]
                .filter(Boolean)
                .join(' · '),
          ],
        ];
      }
      default:
        return [];
    }
  };

  return (entry) => [
    ...when(entry),
    [t('entry.zone'), 'zone' in entry && entry.zone && t(`zones.${entry.zone}`)],
    ...specific(entry),
    [t('details.description'), 'description' in entry && entry.description],
  ];
}
