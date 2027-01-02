/** One function per backend route. Components use these through feature hooks. */
import { request, requestLines, requestBlob } from './client';
import type {
  AiSettings,
  AiUsage,
  AnswerLine,
  AppointmentCategory,
  AuthConfig,
  BodyModel,
  CalendarStatus,
  ConsentPurpose,
  Currency,
  DocumentAnswerRequest,
  DocumentEntry,
  DocumentRequest,
  DocumentSearch,
  DocumentSearchRequest,
  DocumentUpdate,
  FoodSupplementProduct,
  Entry,
  EntryKind,
  EntryPage,
  EntryRequest,
  EntrySearch,
  EventFilter,
  EventOrder,
  EventPage,
  EventSearch,
  Investigation,
  InvestigationSummary,
  Language,
  Medication,
  MedicationSource,
  MetricSeries,
  NoteDraft,
  ProgressLine,
  Session,
  SecurityEventPage,
  SupplementLabel,
  StorageUsage,
  TrackerStatus,
  UnitSystem,
  UserEventPage,
  UserPage,
} from './types';

/** A page navigation, not a fetch: Google has to open in the browser. */
export const googleSignInUrl = (next: string) =>
  `/api/auth/google/start?next=${encodeURIComponent(next)}`;

/** An image address, not a fetch. Relayed by the API: the browser never calls Google. */
export const pictureUrl = '/api/session/picture';

export const api = {
  authConfig: () => request<AuthConfig>('GET', '/auth/config'),
  signInForDevelopment: (name: string) => request<void>('POST', '/auth/dev', { name }),
  session: () => request<Session>('GET', '/session'),
  signOut: () => request<void>('DELETE', '/session'),
  signOutEverywhere: () => request<void>('DELETE', '/sessions'),
  searchOwnEvents: (page: EventPage) =>
    request<SecurityEventPage>('POST', '/security-events/search', page),
  exportOwnEvents: (order: EventOrder) =>
    request<SecurityEventPage>('POST', '/security-events/export', order),
  savePreferences: (preferences: {
    language?: Language;
    body_model?: BodyModel;
    unit_system?: UnitSystem;
    currency?: Currency;
    birth_date?: string | null;
  }) => request<void>('PUT', '/preferences', preferences),
  recordConsent: (purpose: ConsentPurpose, granted: boolean, version: string) =>
    request<void>('POST', '/consents', { purpose, granted, version }),
  ai: () => request<AiSettings>('GET', '/ai'),
  aiUsage: () => request<AiUsage>('GET', '/ai/usage'),
  saveAiKey: (key: string) => request<void>('PUT', '/ai/key', { api_key: key }),
  deleteAiKey: () => request<void>('DELETE', '/ai/key'),
  saveAiLimit: (amount: number | null) => request<void>('PUT', '/ai/limit', { amount }),
  storage: () => request<StorageUsage>('GET', '/storage'),
  requestExport: () => request<{ url: string }>('POST', '/exports'),
  deleteAccount: () => request<void>('DELETE', '/account'),

  /** Only for an admin. */
  users: (limit: number, offset: number) =>
    request<UserPage>('GET', `/admin/users?limit=${limit}&offset=${offset}`),
  searchUserEvents: (search: EventSearch) =>
    request<UserEventPage>('POST', '/admin/security-events/search', search),
  exportUserEvents: (filter: EventFilter) =>
    request<UserEventPage>('POST', '/admin/security-events/export', filter),
  deleteUser: (id: string) => request<void>('DELETE', `/admin/users/${id}`),

  entries: (kind: EntryKind | null, limit: number, offset = 0, includeHidden = false) =>
    request<EntryPage>(
      'GET',
      `/entries?limit=${limit}${kind ? `&kind=${kind}` : ''}${offset ? `&offset=${offset}` : ''}${includeHidden ? '&include_hidden=true' : ''}`,
    ),
  /** A name is health data: it goes in the body, never in the address. */
  searchEntries: (search: EntrySearch) => request<EntryPage>('POST', '/entries/search', search),
  addEntry: (entry: EntryRequest) => request<Entry>('POST', '/entries', entry),
  updateEntry: (id: string, entry: EntryRequest) => request<Entry>('PUT', `/entries/${id}`, entry),
  deleteEntry: (id: string) => request<void>('DELETE', `/entries/${id}`),
  hideAppointment: (id: string, hidden: boolean) =>
    request<Entry>('PUT', `/appointments/${id}/hidden`, { hidden }),
  correctAppointment: (
    id: string,
    correction: { category: AppointmentCategory; condition_ids: string[] },
  ) => request<Entry>('PUT', `/appointments/${id}/correction`, correction),
  startDocument: (document: DocumentRequest) =>
    request<DocumentEntry>('POST', '/documents', document),
  putDocumentPart: (id: string, number: number, part: Blob) =>
    request<void>('PUT', `/documents/${id}/parts/${number}`, part),
  finishDocument: (id: string) => request<DocumentEntry>('POST', `/documents/${id}/completion`),
  /** Read its text with the AI, so that its content can be searched. */
  readDocument: (id: string) => request<DocumentEntry>('POST', `/documents/${id}/text`),
  /** What is searched is health data: in the body, never in the address. */
  searchDocuments: (search: DocumentSearchRequest) =>
    request<DocumentSearch>('POST', '/documents/search', search),
  /** Written by the AI from what a search found, and received as it is written. */
  answerFromDocuments: (
    question: DocumentAnswerRequest,
    onLine: (line: AnswerLine) => void,
    signal?: AbortSignal,
  ) => requestLines<AnswerLine>('POST', '/documents/answer', question, onLine, signal),
  documentPart: (id: string, number: number) => requestBlob(`/documents/${id}/parts/${number}`),
  updateDocument: (id: string, document: DocumentUpdate) =>
    request<DocumentEntry>('PUT', `/documents/${id}`, document),
  deleteDocument: (id: string) => request<void>('DELETE', `/documents/${id}`),
  metrics: (days: number) => request<MetricSeries[]>('GET', `/metrics?days=${days}`),

  garmin: () => request<TrackerStatus>('GET', '/trackers/garmin'),
  connectGarmin: (apiKey: string) =>
    request<TrackerStatus>('PUT', '/trackers/garmin', { api_key: apiKey }),
  disconnectGarmin: () => request<void>('DELETE', '/trackers/garmin'),
  syncGarmin: () => request<TrackerStatus>('POST', '/trackers/garmin/sync'),

  oura: () => request<TrackerStatus>('GET', '/trackers/oura'),
  authorizeOura: () => request<{ url: string }>('POST', '/trackers/oura/authorization'),
  connectOura: (code: string, state: string) =>
    request<TrackerStatus>('PUT', '/trackers/oura/authorization', { code, state }),
  disconnectOura: () => request<void>('DELETE', '/trackers/oura'),
  deleteOuraData: () => request<void>('DELETE', '/trackers/oura/data'),
  syncOura: () => request<TrackerStatus>('POST', '/trackers/oura/sync'),
  withings: () => request<TrackerStatus>('GET', '/trackers/withings'),
  authorizeWithings: () => request<{ url: string }>('POST', '/trackers/withings/authorization'),
  connectWithings: (code: string, state: string) =>
    request<TrackerStatus>('PUT', '/trackers/withings/authorization', { code, state }),
  confirmWithings: () => request<TrackerStatus>('POST', '/trackers/withings/confirmation'),
  disconnectWithings: () => request<void>('DELETE', '/trackers/withings'),
  deleteWithingsData: () => request<void>('DELETE', '/trackers/withings/data'),
  syncWithings: () => request<TrackerStatus>('POST', '/trackers/withings/sync'),

  calendar: () => request<CalendarStatus>('GET', '/calendar'),
  authorizeCalendar: () => request<{ url: string }>('POST', '/calendar/authorization'),
  connectCalendar: (code: string, state: string) =>
    request<CalendarStatus>('PUT', '/calendar', { code, state }),
  disconnectCalendar: () => request<void>('DELETE', '/calendar'),
  syncCalendar: () => request<CalendarStatus>('POST', '/calendar/sync'),

  medicationSources: () => request<MedicationSource[]>('GET', '/medication-sources'),
  searchMedications: (query: string) =>
    request<{ items: Medication[] }>('POST', '/medications/search', { query }),

  foodSupplementSources: () => request<MedicationSource[]>('GET', '/food-supplement-sources'),
  searchFoodSupplements: (query: string) =>
    request<{ items: FoodSupplementProduct[] }>('POST', '/food-supplements/search', { query }),
  /** Read a photo of the packaging with the AI. Nothing is saved. */
  readSupplementLabel: (photo: Blob) =>
    request<SupplementLabel>('POST', '/food-supplements/label', photo),

  investigations: () => request<InvestigationSummary[]>('GET', '/investigations'),
  investigation: (id: string) => request<Investigation>('GET', `/investigations/${id}`),
  startInvestigation: (entryId: string, question: string) =>
    request<Investigation>('POST', '/investigations', { entry_id: entryId, question }),
  exploreOptions: (id: string, turnId: string, options: number[]) =>
    request<Investigation>('POST', `/investigations/${id}/branches`, { turn_id: turnId, options }),
  askQuestion: (id: string, turnId: string, question: string) =>
    request<Investigation>('POST', `/investigations/${id}/questions`, {
      turn_id: turnId,
      question,
    }),
  /** Sets a branch aside, and tells the branches that end with these turns. */
  mergeBranch: (id: string, turnId: string, into: string[]) =>
    request<Investigation>('POST', `/investigations/${id}/merges`, { turn_id: turnId, into }),
  /** Answers what has no answer, and tells the reasoning as it goes. */
  draftNote: (id: string, turnId: string) =>
    request<NoteDraft>('POST', `/investigations/${id}/note-draft`, { turn_id: turnId }),
  answerInvestigation: (id: string, onLine: (line: ProgressLine) => void) =>
    requestLines<ProgressLine>('POST', `/investigations/${id}/answers`, undefined, onLine),
};
