import type {
  AppointmentCategory,
  BodyPin,
  Entry,
  EntryKind,
  EntryRequest,
  Metric,
  NoteDraft,
  Sport,
  UnitSystem,
  Zone,
} from '../../shared/api/types';
import { toLocalInput, todayInput } from '../../shared/i18n/format';
import { hasTwoUnits, toDisplayed, toStored } from '../metrics/metricDisplay';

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
  'cardio',
  'rowing',
  'climbing',
  'winter_sports',
  'racket_sports',
  'team_sports',
  'martial_arts',
  'golf',
  'breathwork',
  'multisport',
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
  symptom_ids: 'symptom',
  document_ids: 'document',
} as const satisfies Record<string, EntryKind>;
export type NoteLink = keyof typeof noteLinks;

/** Conditions an entry is linked to: an analysis has one at most. */
export function conditionIds(entry: Entry): string[] {
  if ('condition_ids' in entry) return entry.condition_ids;
  return 'condition_id' in entry && entry.condition_id ? [entry.condition_id] : [];
}

/** Whether a note sums up a discussion, which may have been deleted since. */
export const isFromDiscussion = (entry: Entry): boolean =>
  entry.kind === 'note' && Boolean(entry.turn_id || entry.investigation_ids.length);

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
  brand: string;
  /** One per line. */
  ingredients: string;
  nutrients: string;
  conditionIds: string[];
  appointmentCategory: AppointmentCategory | '';
  links: Record<NoteLink, string[]>;
  /** Discussions a note sums up: not chosen in the form, only kept. */
  investigationIds: string[];
  /** Last turn summed up, on a note made from a discussion. */
  turnId: string | null;
}

/** The lines that are not empty, trimmed. */
export const toLines = (value: string): string[] =>
  value
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);

const text = (value: number | null | undefined) => (value == null ? '' : String(value));

/** Whether the form can show it: the others are not written there. */
const isTyped = (
  entry: Entry,
): entry is Exclude<Entry, { kind: 'analysis' | 'daily_summary' | 'reading' | 'document' }> =>
  !['analysis', 'daily_summary', 'reading', 'document'].includes(entry.kind);

type Measurement = Extract<Entry, { kind: 'measurement' }>;

/** The saved value as the input shows it, in the user's units. */
function typedValue({ metric, value }: Measurement, system: UnitSystem): string {
  if (!metric || !hasTwoUnits(metric)) return String(value);
  return String(Math.round(toDisplayed(metric, value, system) * 10) / 10);
}

/** The zone the entry will be saved with. */
export const formZone = ({ kind, zone }: EntryForm): Zone | '' =>
  zone || (kind === 'symptom' ? DEFAULT_ZONE : '');

export function initialForm(
  entry: Entry | undefined,
  zone: Zone | undefined,
  system: UnitSystem,
  draft?: NoteDraft,
): EntryForm {
  const typed =
    entry && entry.kind !== 'daily_summary' && entry.kind !== 'reading' ? entry : undefined;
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
    brand: '',
    ingredients: '',
    nutrients: '',
    conditionIds: [],
    appointmentCategory: '',
    links: {
      medication_ids: [],
      food_supplement_ids: [],
      activity_ids: [],
      appointment_ids: [],
      analysis_ids: [],
      symptom_ids: [],
      document_ids: [],
    },
    investigationIds: [],
    turnId: null,
  };
  const filled = entry && isTyped(entry) ? fromEntry(form, entry, system) : form;
  return draft ? fromDraft(filled, draft) : filled;
}

function fromEntry(
  form: EntryForm,
  entry: Extract<Entry, { kind: FormKind }>,
  system: UnitSystem,
): EntryForm {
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
      return {
        ...form,
        severity: entry.severity,
        links: { ...form.links, activity_ids: entry.activity_ids },
      };
    case 'measurement':
      return {
        ...form,
        metric: entry.metric ?? '',
        value: typedValue(entry, system),
        unit: entry.unit,
      };
    case 'medication':
      return { ...form, posology: entry.posology };
    case 'food_supplement':
      return {
        ...form,
        posology: entry.posology,
        brand: entry.brand,
        ingredients: entry.ingredients.join('\n'),
        nutrients: entry.nutrients.join('\n'),
      };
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
        investigationIds: entry.investigation_ids,
        turnId: entry.turn_id ?? null,
      };
    }
    default:
      return form;
  }
}

/** A note filled with what a discussion proposes. On the note a branch already has, the
 * links added by the user stay. */
function fromDraft(form: EntryForm, draft: NoteDraft): EntryForm {
  const union = (kept: string[], added: string[]) => [...new Set([...kept, ...added])];
  const links = [
    'symptom_ids',
    'appointment_ids',
    'document_ids',
    'activity_ids',
    'medication_ids',
    'food_supplement_ids',
  ] as const;
  return {
    ...form,
    kind: 'note',
    name: draft.name,
    description: draft.description,
    dateTime: toLocalInput(draft.date_time),
    conditionIds: union(form.conditionIds, draft.condition_ids),
    links: {
      ...form.links,
      ...Object.fromEntries(links.map((link) => [link, union(form.links[link], draft[link])])),
    },
    investigationIds: union(form.investigationIds, draft.investigation_ids),
    turnId: draft.turn_id,
  };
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
        activity_ids: form.links.activity_ids,
        severity: form.severity,
        pin,
      };
    case 'note':
      return {
        kind,
        ...common,
        ...at,
        ...place,
        ...conditions,
        ...form.links,
        investigation_ids: form.investigationIds,
        turn_id: form.turnId,
      };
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
    case 'food_supplement': {
      const details = {
        kind,
        ...period,
        description: form.description,
        posology: form.posology,
        nutrients: toLines(form.nutrients),
      };
      // The name and the ingredients of a product from a source belong to that source.
      if (entry?.kind === 'food_supplement' && entry.source !== 'manual')
        return { ...details, supplement_id: entry.supplement_id, brand: '', ingredients: [] };
      return {
        ...details,
        name: common.name,
        brand: form.brand,
        ingredients: toLines(form.ingredients),
      };
    }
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
