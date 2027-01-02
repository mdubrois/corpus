import type { components } from './schema';

type Schemas = components['schemas'];

export type AuthConfig = Schemas['AuthConfigResponse'];
export type Session = Schemas['SessionResponse'];
export type Language = Schemas['Language'];
export type BodyModel = Schemas['BodyModel'];
export type UnitSystem = Schemas['UnitSystem'];
export type Currency = Schemas['Currency'];
export type AiSettings = Schemas['AiSettingsResponse'];
export type AiUsage = Schemas['AiUsageResponse'];
export type StorageUsage = Schemas['StorageResponse'];
export type SecurityEvent = Schemas['SecurityEventResponse'];
export type SecurityEventPage = Schemas['SecurityEventPageResponse'];
export type EventSearch = Schemas['EventSearchRequest'];
export type EventFilter = Schemas['EventFilterRequest'];
export type EventOrder = Schemas['EventOrderRequest'];
export type EventPage = Schemas['EventPageRequest'];
export type EventColumn = Schemas['EventColumn'];
export type EventKind = Schemas['SecurityEventKind'];
export type UserEvent = Schemas['UserEventResponse'];
export type UserEventPage = Schemas['UserEventPageResponse'];
export type User = Schemas['UserResponse'];
export type UserPage = Schemas['UserPageResponse'];
export type ConsentPurpose = Schemas['ConsentPurpose'];
export type EntryPage = Schemas['EntryPageResponse'];
export type Entry = EntryPage['items'][number];
export type EntryKind = Entry['kind'];
export type EntrySearch = Schemas['EntrySearchRequest'];
/** An entry that stands somewhere on the body. */
export type PlacedEntry = Extract<Entry, { kind: 'symptom' | 'condition' | 'note' }> & {
  zone: Zone;
};
export type Analysis = Schemas['AnalysisResponse'];
export type Investigation = Schemas['InvestigationResponse'];
export type InvestigationSummary = Schemas['InvestigationSummaryResponse'];
export type NoteDraft = Schemas['NoteDraftResponse'];
export type Turn = Schemas['TurnResponse'];
export type Step = Schemas['StepResponse'];
export type Source = Schemas['SourceResponse'];
/** One line of what the agent is doing. */
export type ProgressLine = Schemas['ProgressLine'];
export type EntryRequest =
  | Schemas['ConditionRequest']
  | Schemas['SymptomRequest']
  | Schemas['NoteRequest']
  | Schemas['MeasurementRequest']
  | Schemas['MedicationRequest']
  | Schemas['FoodSupplementRequest']
  | Schemas['ActivityRequest']
  | Schemas['AppointmentRequest'];
export type AppointmentCategory = Schemas['AppointmentCategory'];
export type DocumentEntry = Schemas['DocumentResponse'];
export type DocumentRequest = Schemas['DocumentRequest'];
export type DocumentSearch = components['schemas']['DocumentSearchResponse'];
export type AnswerLine = components['schemas']['AnswerLine'];
export type DocumentAnswerRequest = components['schemas']['DocumentAnswerRequest'];
export type DocumentSearchRequest = components['schemas']['DocumentSearchRequest'];
export type DocumentUpdate = Schemas['DocumentUpdateRequest'];
export type MimeType = Schemas['DocumentType'];
export type Sport = Schemas['Sport'];
export type Zone = Schemas['BodyZone'];
export type BodyPin = Schemas['BodyPinRequest'];
export type Metric = Schemas['Metric'];
export type MetricSeries = Schemas['MetricSeriesResponse'];
export type Medication = Schemas['MedicationResponse'];
export type FoodSupplementProduct = Schemas['FoodSupplementProductResponse'];
export type SupplementLabel = Schemas['SupplementLabelResponse'];
/** Where reference data comes from, for food supplements too. */
export type MedicationSource = Schemas['MedicationSourceResponse'];
export type TrackerStatus = Schemas['TrackerStatusResponse'];
export type CalendarStatus = Schemas['CalendarStatusResponse'];
export type ErrorResponse = Schemas['ErrorResponse'];
