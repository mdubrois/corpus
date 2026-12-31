import type { CalendarStatus, Entry, Session, TrackerStatus } from '../src/shared/api/types';

export function makeSession(overrides: Partial<Session> = {}): Session {
  return {
    name: 'Marie',
    email: 'marie@example.com',
    has_picture: false,
    language: 'fr',
    body_model: 'female',
    unit_system: 'metric',
    currency: 'EUR',
    birth_date: null,
    csrf_token: 'csrf',
    recent_sign_in: true,
    consent_version: '2026-12-24.3',
    consents: { health_storage: true, ai_analysis: false },
    agent: 'sample',
    documents_enabled: true,
    investigations_enabled: true,
    is_admin: false,
    ...overrides,
  };
}

export const symptom: Extract<Entry, { kind: 'symptom' }> = {
  id: '00000000-0000-4000-8000-000000000001',
  created_at: '2026-01-15T12:00:00Z',
  updated_at: '2026-01-15T12:00:00Z',
  kind: 'symptom',
  name: '',
  date_time: '2026-01-15T12:00:00Z',
  zone: 'left_knee',
  severity: 4,
  description: 'Gêne après une marche',
  condition_ids: [],
  activity_ids: [],
};

export const document: Extract<Entry, { kind: 'document' }> = {
  id: '00000000-0000-4000-8000-000000000004',
  created_at: '2026-01-15T12:00:00Z',
  updated_at: '2026-01-15T12:00:00Z',
  kind: 'document',
  name: 'IRM du genou',
  description: '',
  mime_type: 'image/png',
  sizes: [1_500_000, 500_000],
  appointment_ids: ['00000000-0000-4000-8000-000000000003'],
  condition_ids: [],
  text_read: false,
  text_partial: false,
};

export const garminOff: TrackerStatus = {
  connected: false,
  key_ending: null,
  last_synced_at: null,
  needs_confirmation: false,
  last_weighing: null,
  skipped: 0,
};

export const garminOn: TrackerStatus = {
  ...garminOff,
  connected: true,
  key_ending: 'xyz',
  last_synced_at: '2026-01-15T12:00:00Z',
};

export const ouraOff: TrackerStatus = garminOff;
export const ouraOn: TrackerStatus = { ...garminOn, key_ending: null };

export const withingsOff: TrackerStatus = garminOff;
export const withingsOn: TrackerStatus = { ...garminOn, key_ending: null };
export const withingsAsks: TrackerStatus = {
  ...withingsOff,
  connected: true,
  needs_confirmation: true,
  last_weighing: { date_time: '2026-01-14T07:00:00Z', weight_kg: 70.5 },
};

export const reading: Entry = {
  id: '00000000-0000-4000-8000-000000000005',
  created_at: '2026-01-15T12:00:00Z',
  updated_at: '2026-01-15T12:00:00Z',
  kind: 'reading',
  date_time: '2026-01-15T07:00:00Z',
  source: 'withings',
  values: { systolic_pressure: 121, diastolic_pressure: 80 },
};

export const garminDay: Entry = {
  id: '00000000-0000-4000-8000-000000000002',
  created_at: '2026-01-15T12:00:00Z',
  updated_at: '2026-01-15T12:00:00Z',
  kind: 'daily_summary',
  date: '2026-01-15',
  source: 'garmin',
  steps: { count: 8000, distance_m: 6100 },
  floors: null,
  calories: null,
  heart_rate: { min_bpm: 50, max_bpm: 140, resting_bpm: 55 },
  intensity_minutes: null,
  stress: null,
  body_battery: null,
  respiration: null,
  spo2: null,
  sleep: {
    start_time: '2026-01-14T22:30:00Z',
    end_time: '2026-01-15T06:30:00Z',
    duration_s: 27000,
    deep_s: 5400,
    light_s: 16200,
    rem_s: 5400,
    awake_s: 1800,
    awake_count: 2,
    nap_s: null,
    score: 81,
    efficiency_pct: null,
    latency_s: null,
    average_heart_rate_bpm: null,
    average_hrv_ms: null,
    restless_periods: null,
  },
  weight: { weight_kg: 70.5 },
  bedtime: null,
  readiness: null,
  resilience: null,
  movement: null,
  cardio: null,
  profile: null,
  tags: [],
  rest_mode: false,
};

export const ouraDay: Entry = {
  ...garminDay,
  id: '00000000-0000-4000-8000-000000000006',
  source: 'oura',
  weight: null,
  bedtime: { advice: 'earlier_bedtime', earliest_s: -5400, latest_s: 1800 },
  readiness: { score: 77, temperature_deviation_c: -0.2, temperature_trend_c: null },
  resilience: { level: 'solid' },
  profile: { age: 40, height_cm: 175, weight_kg: 70.5, biological_sex: 'female' },
  tags: [{ name: '', code: 'tag_generic_coffee', comment: '', start_time: null, end_time: null }],
  rest_mode: true,
};

/** Values that only an imported activity has. */
export const typedActivity = {
  source: null,
  source_title: '',
  source_url: null,
  duration_s: null,
  average_speed_mps: null,
  max_speed_mps: null,
  elevation_gain_m: null,
  average_heart_rate_bpm: null,
  max_heart_rate_bpm: null,
  heart_rate_zones_s: null,
  vo2_max: null,
  aerobic_effect: null,
  anaerobic_effect: null,
  training_load: null,
  moderate_minutes: null,
  vigorous_minutes: null,
  body_battery_change: null,
  average_hrv_ms: null,
  mood: null,
};

export const calendarOff: CalendarStatus = { connected: false, last_synced_at: null };
export const calendarOn: CalendarStatus = {
  connected: true,
  last_synced_at: '2026-01-15T12:00:00Z',
};

export const importedAppointment: Extract<Entry, { kind: 'appointment' }> = {
  id: '00000000-0000-4000-8000-000000000003',
  created_at: '2026-01-15T12:00:00Z',
  updated_at: '2026-01-15T12:00:00Z',
  kind: 'appointment',
  name: 'RDV Martin',
  description: '',
  date_time: '2026-01-20T12:00:00Z',
  condition_ids: [],
  hidden: false,
  all_day: false,
  category: 'physiotherapist',
  source: 'google_calendar',
  location: '12 rue de la Paix, Paris',
  calendar_url: 'https://www.google.com/calendar/event?eid=abc',
};
