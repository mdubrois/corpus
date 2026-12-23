import type {
  AppointmentCategory,
  BodyPin,
  Entry,
  EntryKind,
  EntryRequest,
  Metric,
  Sport,
  UnitSystem,
  Zone,
} from '../../shared/api/types';
import { toLocalInput, todayInput } from '../../shared/i18n/format';
import { toDisplayed, toStored } from '../metrics/metricDisplay';

/** Kinds offered when adding. Medications have their own page, with the reference list. */
export const formKinds = [
  'symptom',
  'condition',
  'note',
  'measurement',
  'activity',
  'food_supplement',
  'appointment',
] as const;
export type FormKind = (typeof formKinds)[number] | 'medication';

export const sports: Sport[] = [
  'running',
  'walking',
  'hiking',
  'cycling',
  'swimming',
  'open_water_swimming',
  'strength',
  'yoga',
  'pilates',
  'other',
];

export const appointmentCategories: AppointmentCategory[] = [
  'doctor',
  'physiotherapist',
  'osteopath',
  'ophthalmologist',
  'dentist',
  'dermatologist',
  'gynecologist',
  'cardiologist',
  'mental_health',
  'specialist',
  'blood_test',
  'urine_test',
  'mri',
  'ct_scan',
  'x_ray',
  'ultrasound',
  'imaging',
  'ecg',
  'endoscopy',
  'biopsy',
  'vaccination',
  'hospital',
  'travel',
  'other',
];

/** Where a symptom is until the user says otherwise: it always has a zone. */
const DEFAULT_ZONE: Zone = 'left_knee';

/** Links a note can have, and the kind of entry each one points to. */
export const noteLinks = {
  medication_ids: 'medication',
  food_supplement_ids: 'food_supplement',
  activity_ids: 'activity',
  appointment_ids: 'appointment',
  analysis_ids: 'analysis',
} as const satisfies Record<string, EntryKind>;
export type NoteLink = keyof typeof noteLinks;

/** Conditions an entry is linked to: an analysis has one at most. */
export function conditionIds(entry: Entry): string[] {
  if ('condition_ids' in entry) return entry.condition_ids;
  return 'condition_id' in entry && entry.condition_id ? [entry.condition_id] : [];
}

/** What the inputs hold: text as typed, converted when the form is sent. */
export interface EntryForm {
  kind: FormKind;
  name: string;
  description: string;
  dateTime: string;
  startDate: string;
  endDate: string;
  startTime: string;
  endTime: string;
  /** Empty when the entry is not about a part of the body. */
  zone: Zone | '';
  severity: number;
  metric: Metric | '';
  value: string;
  unit: string;
  sport: Sport;
  distanceKm: string;
  calories: string;
  posology: string;
  conditionIds: string[];
  appointmentCategory: AppointmentCategory | '';
  links: Record<NoteLink, string[]>;
}

const text = (value: number | null | undefined) => (value == null ? '' : String(value));

/** Whether the form can show it: the others are not written there. */
const isTyped = (
  entry: Entry,
): entry is Exclude<Entry, { kind: 'analysis' | 'daily_summary' | 'document' }> =>
  !['analysis', 'daily_summary', 'document'].includes(entry.kind);

type Measurement = Extract<Entry, { kind: 'measurement' }>;

/** The saved value as the input shows it, in the user's units. */
function typedValue({ metric, value }: Measurement, system: UnitSystem): string {
  if (metric !== 'height') return String(value);
  return String(Math.round(toDisplayed(metric, value, system) * 10) / 10);
}

/** The zone the entry will be saved with. */
export const formZone = ({ kind, zone }: EntryForm): Zone | '' =>
  zone || (kind === 'symptom' ? DEFAULT_ZONE : '');

export function initialForm(
  entry: Entry | undefined,
  zone: Zone | undefined,
  system: UnitSystem,
): EntryForm {
  const typed = entry && entry.kind !== 'daily_summary' ? entry : undefined;
  const now = new Date();
  const form: EntryForm = {
    kind: 'symptom',
    name: typed?.name ?? '',
    description: typed?.description ?? '',
    dateTime: toLocalInput(now),
    startDate: todayInput(),
    endDate: '',
    startTime: toLocalInput(new Date(now.getTime() - 3_600_000)),
    endTime: toLocalInput(now),
    zone: zone ?? '',
    severity: 4,
    metric: 'resting_heart_rate',
    value: '',
    unit: '',
    sport: 'running',
    distanceKm: '',
    calories: '',
    posology: '',
    conditionIds: [],
    appointmentCategory: '',
    links: {
      medication_ids: [],
      food_supplement_ids: [],
      activity_ids: [],
      appointment_ids: [],
      analysis_ids: [],
    },
  };
  if (!entry || !isTyped(entry)) return form;
  form.kind = entry.kind;
  if ('date_time' in entry) form.dateTime = toLocalInput(entry.date_time);
  if ('zone' in entry) form.zone = entry.zone ?? '';
  form.conditionIds = conditionIds(entry);
  if ('start_date' in entry) {
    form.startDate = entry.start_date;
    form.endDate = entry.end_date ?? '';
  }
  switch (entry.kind) {
    case 'symptom':
      return { ...form, severity: entry.severity };
    case 'measurement':
      return {
        ...form,
        metric: entry.metric ?? '',
        value: typedValue(entry, system),
        unit: entry.unit,
      };
    case 'medication':
      return { ...form, posology: entry.posology };
    case 'appointment':
      return { ...form, appointmentCategory: entry.category ?? '' };
    case 'activity':
      return {
        ...form,
        sport: entry.sport,
        startTime: toLocalInput(entry.start_time),
        endTime: toLocalInput(entry.end_time),
        distanceKm: text(entry.distance_m && entry.distance_m / 1000),
        calories: text(entry.calories_kcal),
      };
    case 'note': {
      const links = Object.keys(noteLinks) as NoteLink[];
      return {
        ...form,
        links: Object.fromEntries(links.map((link) => [link, entry[link]])) as EntryForm['links'],
      };
    }
    default:
      return form;
  }
}

/** `defaultName` is used when the name is left empty. */
export function toRequest(
  form: EntryForm,
  defaultName: string,
  { entry, pin, system }: { entry?: Entry; pin?: BodyPin; system: UnitSystem },
): EntryRequest {
  const { kind } = form;
  const common = { name: form.name.trim() || defaultName, description: form.description };
  const at = { date_time: new Date(form.dateTime).toISOString() };
  const period = { start_date: form.startDate, end_date: form.endDate || null };
  const conditions = { condition_ids: form.conditionIds };
  const place = { zone: formZone(form) || null, pin };
  const optional = (value: string) => (value === '' ? null : Number(value));
  switch (kind) {
    case 'symptom':
      return {
        kind,
        ...common,
        ...at,
        ...conditions,
        zone: formZone(form) || DEFAULT_ZONE,
        severity: form.severity,
        pin,
      };
    case 'note':
      return { kind, ...common, ...at, ...place, ...conditions, ...form.links };
    case 'measurement': {
      if (!form.metric)
        return { kind, ...common, ...at, value: Number(form.value), unit: form.unit };
      // A value left as it was is sent back exactly: converting it twice would change it.
      const untouched =
        entry?.kind === 'measurement' &&
        entry.metric === form.metric &&
        typedValue(entry, system) === form.value;
      const value = untouched ? entry.value : toStored(form.metric, Number(form.value), system);
      return { kind, ...common, ...at, value, metric: form.metric };
    }
    case 'appointment':
      return {
        kind,
        ...common,
        ...at,
        ...conditions,
        category: form.appointmentCategory || null,
      };
    case 'condition':
      return { kind, ...common, ...period, ...place };
    case 'food_supplement':
      return { kind, ...common, ...period };
    case 'activity': {
      const distance = optional(form.distanceKm);
      return {
        kind,
        ...common,
        sport: form.sport,
        start_time: new Date(form.startTime).toISOString(),
        end_time: new Date(form.endTime).toISOString(),
        distance_m: distance === null ? null : Math.round(distance * 1000),
        calories_kcal: optional(form.calories),
      };
    }
    case 'medication': {
      // The name of a medication from a source belongs to that source.
      const reference =
        entry?.kind === 'medication' && entry.source !== 'manual' ? entry.medication_id : null;
      return {
        kind,
        ...period,
        ...conditions,
        description: form.description,
        posology: form.posology,
        ...(reference ? { medication_id: reference } : { name: common.name }),
      };
    }
  }
}
