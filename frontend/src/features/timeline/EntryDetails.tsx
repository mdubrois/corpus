import { ArrowLeft } from 'lucide-react';
import { lazy, Suspense, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Entry } from '../../shared/api/types';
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

type Row = [name: string, value: string | false | null | undefined];

function useRows(): (entry: Exclude<Entry, { kind: 'analysis' }>) => Row[] {
  const { t } = useTranslation();
  const measurementText = useMeasurementText();
  const day = (value: string) => formatDay(value, { dateStyle: 'long' });
  const moment = (value: string) => formatDate(value, { dateStyle: 'long', timeStyle: 'short' });
  const kilometres = (metres: number | null | undefined) =>
    metres != null && t('entry.kilometres', { value: formatNumber(metres / 1000, 1) });
  /** The values that are known, each with its name: "min 50 · max 140 bpm". */
  const values = (unit: string, ...parts: [string, number | null | undefined][]) => {
    const known = parts.filter(([, value]) => value != null);
    const text = known.map(([name, value]) => `${name} ${formatNumber(value ?? 0)}`).join(' · ');
    return text && `${text} ${unit}`.trim();
  };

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
      case 'activity': {
        const minutes = (Date.parse(entry.end_time) - Date.parse(entry.start_time)) / 60_000;
        return [
          [t('entry.sport'), t(`sport.${entry.sport}`)],
          [t('details.duration'), t('entry.minutes', { value: formatNumber(minutes) })],
          [t('details.distance'), kilometres(entry.distance_m)],
          [
            t('details.calories'),
            entry.calories_kcal !== null &&
              `${formatNumber(entry.calories_kcal)} ${t('unit.active_calories')}`,
          ],
        ];
      }
      case 'appointment':
        return [
          [t('entry.category'), entry.category && t(`appointmentCategory.${entry.category}`)],
          [t('details.location'), entry.location],
          [t('details.source'), entry.source && t('calendar.title')],
        ];
      case 'daily_summary': {
        const { steps, floors, calories, stress, respiration, spo2 } = entry;
        const { heart_rate: heart, intensity_minutes: intensity, body_battery: battery } = entry;
        const [min, max, average] = [t('details.min'), t('details.max'), t('details.average')];
        const resting = t('details.resting');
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
