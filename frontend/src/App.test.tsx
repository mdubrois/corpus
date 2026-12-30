import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  calendarOff,
  calendarOn,
  garminDay,
  garminOff,
  garminOn,
  importedAppointment,
  makeSession,
  ouraDay,
  ouraOff,
  ouraOn,
  reading,
  symptom,
  typedActivity,
  withingsAsks,
  withingsOff,
  withingsOn,
} from '../tests/fixtures';
import { renderWithProviders } from '../tests/render';
import { AppRoutes } from './App';
import { ApiError } from './shared/api/client';
import { api } from './shared/api/endpoints';
import { entryDate } from './features/entries/entryDate';
import type { BodyPin, Entry, Zone } from './shared/api/types';

interface SceneProps {
  command: { type: string } | null;
  pins: { id: string; pin?: BodyPin | null }[];
  onPick: (selection: { zone: Zone; pin?: BodyPin }) => void;
}

// jsdom has no WebGL: the 3D scene is replaced by a stand-in that records the camera command.
const scene = vi.hoisted(() => ({
  command: null as { type: string } | null,
  props: null as SceneProps | null,
  lastCommand() {
    return this.command;
  },
}));
vi.mock('./features/body/three/webgl', () => ({ hasWebGL: () => true }));
vi.mock('./features/body/three/BodyScene', () => ({
  default: (props: SceneProps) => {
    scene.command = props.command;
    scene.props = props;
    return null;
  },
}));

vi.mock('./shared/api/endpoints', () => ({
  pictureUrl: '/picture',
  googleSignInUrl: (next: string) => `/google?next=${next}`,
  api: {
    authConfig: vi.fn(),
    signInForDevelopment: vi.fn(),
    session: vi.fn(),
    signOut: vi.fn(),
    savePreferences: vi.fn(),
    recordConsent: vi.fn(),
    ai: vi.fn(),
    aiUsage: vi.fn(),
    saveAiKey: vi.fn(),
    deleteAiKey: vi.fn(),
    saveAiLimit: vi.fn(),
    storage: vi.fn(),
    requestExport: vi.fn(),
    deleteAccount: vi.fn(),
    entries: vi.fn(),
    searchEntries: vi.fn(),
    addEntry: vi.fn(),
    updateEntry: vi.fn(),
    deleteEntry: vi.fn(),
    startDocument: vi.fn(),
    putDocumentPart: vi.fn(),
    finishDocument: vi.fn(),
    documentPart: vi.fn(),
    updateDocument: vi.fn(),
    deleteDocument: vi.fn(),
    metrics: vi.fn(),
    medicationSources: vi.fn(),
    searchMedications: vi.fn(),
    investigations: vi.fn(),
    investigation: vi.fn(),
    garmin: vi.fn(),
    connectGarmin: vi.fn(),
    disconnectGarmin: vi.fn(),
    syncGarmin: vi.fn(),
    oura: vi.fn(),
    authorizeOura: vi.fn(),
    connectOura: vi.fn(),
    disconnectOura: vi.fn(),
    deleteOuraData: vi.fn(),
    syncOura: vi.fn(),
    withings: vi.fn(),
    authorizeWithings: vi.fn(),
    connectWithings: vi.fn(),
    confirmWithings: vi.fn(),
    disconnectWithings: vi.fn(),
    deleteWithingsData: vi.fn(),
    syncWithings: vi.fn(),
    hideAppointment: vi.fn(),
    correctAppointment: vi.fn(),
    calendar: vi.fn(),
    authorizeCalendar: vi.fn(),
    connectCalendar: vi.fn(),
    disconnectCalendar: vi.fn(),
    syncCalendar: vi.fn(),
  },
}));
const mocked = vi.mocked(api);
const open = (route: string) => renderWithProviders(<AppRoutes />, { route });

beforeEach(() => {
  scene.command = null;
  vi.resetAllMocks();
  mocked.session.mockResolvedValue(makeSession());
  mocked.authConfig.mockResolvedValue({ google_enabled: true, dev_login_enabled: false });
  mocked.entries.mockResolvedValue({ items: [symptom], total: 1 });
  mocked.metrics.mockResolvedValue([]);
  mocked.medicationSources.mockResolvedValue([]);
  mocked.garmin.mockResolvedValue(garminOff);
  mocked.oura.mockResolvedValue(ouraOff);
  mocked.withings.mockResolvedValue(withingsOff);
  mocked.calendar.mockResolvedValue(calendarOff);
  mocked.investigations.mockResolvedValue([]);
});

describe('signed out', () => {
  beforeEach(() => {
    mocked.session.mockRejectedValue(new ApiError(401, 'authentication_required'));
  });

  it('asks to sign in, then comes back to the page', async () => {
    open('/timeline');
    const link = await screen.findByRole('link', { name: 'Continuer avec Google' });
    expect(link).toHaveAttribute('href', '/google?next=/timeline');
    expect(mocked.entries).not.toHaveBeenCalled();
  });

  it('comes back to the settings section it was sent to', async () => {
    open('/?settings=connectors');
    const link = await screen.findByRole('link', { name: 'Continuer avec Google' });
    expect(link).toHaveAttribute('href', '/google?next=/?settings=connectors');
  });

  it('explains a refused account and ignores foreign return addresses', async () => {
    open('/login?error=account_not_allowed&next=https://evil.example');
    expect(await screen.findByRole('alert')).toHaveTextContent('n’a pas accès à Corpus');
    const link = await screen.findByRole('link', { name: 'Continuer avec Google' });
    expect(link).toHaveAttribute('href', '/google?next=/');
  });
});

describe('consent', () => {
  it('hides health pages until storage is accepted', async () => {
    mocked.session.mockResolvedValue(
      makeSession({ consents: { health_storage: false, ai_analysis: false } }),
    );
    open('/');
    await userEvent.click(await screen.findByRole('button', { name: 'J’accepte' }));
    expect(mocked.recordConsent).toHaveBeenCalledWith('health_storage', true, '2026-12-30.1');
    expect(mocked.entries).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: 'Ajouter une entrée' })).toBeNull();
  });
});

describe('home', () => {
  const empty = { points: [], average: null, change: null };

  it('greets the user and shows only the metrics measured in the last 7 days', async () => {
    mocked.metrics.mockResolvedValue([
      {
        metric: 'resting_heart_rate',
        points: [{ occurred_at: new Date().toISOString(), value: 62, source: null }],
        average: 62,
        change: null,
      },
      { metric: 'sleep_hours', ...empty },
      { metric: 'steps', ...empty },
    ]);
    open('/');
    expect(await screen.findByRole('heading', { level: 1, name: 'Bonjour Marie' })).toBeVisible();
    const vitals = screen.getByRole('region', { name: 'Constantes' });
    expect(await within(vitals).findByText('Fréquence au repos')).toBeInTheDocument();
    expect(within(vitals).getAllByRole('article')).toHaveLength(1);
    expect(mocked.metrics).toHaveBeenCalledWith(7);
    expect(within(screen.getByRole('main')).getAllByRole('region')).toEqual([vitals]);
    expect(within(screen.getByRole('main')).queryByRole('button')).toBeNull();
    expect(mocked.entries).not.toHaveBeenCalled();
  });

  it('says so when nothing was measured', async () => {
    mocked.metrics.mockResolvedValue([{ metric: 'steps', ...empty }]);
    open('/');
    expect(await screen.findByText('Aucune mesure sur la période')).toBeInTheDocument();
    expect(screen.queryByRole('article')).toBeNull();
  });
});

describe('signed in', () => {
  it('shows the latest symptom on the body', async () => {
    open('/body');
    expect(await screen.findByText('Douleur · 4/10')).toBeInTheDocument();
    expect(screen.getByLabelText('Zones du corps')).toHaveValue('left_knee');
  });

  it('centres the camera on the pin with the F key and the button', async () => {
    open('/body');
    await screen.findByText('Douleur · 4/10');
    expect(scene.lastCommand()).toBeNull();
    await userEvent.keyboard('f');
    expect(scene.lastCommand()?.type).toBe('focus');
    await userEvent.click(screen.getByRole('button', { name: 'Zoom avant' }));
    expect(scene.lastCommand()?.type).toBe('zoomIn');
    await userEvent.click(screen.getByRole('button', { name: 'Centrer sur la punaise' }));
    expect(scene.lastCommand()?.type).toBe('focus');
  });

  it('does not take the F key while typing in a field', async () => {
    open('/body');
    const panel = await screen.findByRole('region', { name: 'Jumeau numérique' });
    await userEvent.click(within(panel).getByRole('button', { name: 'Ajouter une entrée' }));
    await userEvent.type(screen.getByLabelText('Description (facultatif)'), 'f');
    expect(scene.lastCommand()).toBeNull();
  });

  it('shows the figure chosen in the settings, without a switch on the body map', async () => {
    mocked.session.mockResolvedValue(makeSession({ body_model: 'male' }));
    open('/body');
    expect(await screen.findByText(/Homme · Face/)).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'Silhouette' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Femme' })).toBeNull();
  });

  it('adds a symptom on the selected zone', async () => {
    mocked.addEntry.mockResolvedValue(symptom);
    open('/body');
    await userEvent.selectOptions(
      await screen.findByLabelText('Zones du corps'),
      'Épaule droite (région deltoïdienne)',
    );
    const panel = screen.getByRole('region', { name: 'Jumeau numérique' });
    await userEvent.click(within(panel).getByRole('button', { name: 'Ajouter une entrée' }));
    await userEvent.type(screen.getByLabelText('Description (facultatif)'), 'Raideur');
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.addEntry).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: 'symptom',
        zone: 'right_shoulder',
        severity: 4,
        name: 'Épaule droite (région deltoïdienne)',
        condition_ids: [],
        description: 'Raideur',
      }),
    );
    expect(await screen.findByText('Entrée ajoutée à la chronologie.')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  const pin: BodyPin = { position: [0.1, 1.2, 0.08], normal: [0, 0, 1] };

  it.each([
    ['Symptôme', 'symptom'],
    ['Maladie', 'condition'],
    ['Note', 'note'],
  ])('saves the 3D pin of a new entry: %s', async (name, kind) => {
    mocked.addEntry.mockResolvedValue(symptom);
    open('/body');
    await screen.findByText('Douleur · 4/10');
    act(() => scene.props?.onPick({ zone: 'right_shoulder', pin }));
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter une entrée ici' }));
    const form = within(screen.getByRole('dialog'));
    await userEvent.selectOptions(form.getByLabelText('Type d’entrée'), name);
    expect(form.getByText('Point précis placé sur le jumeau 3D')).toBeInTheDocument();
    await userEvent.type(form.getByLabelText('Nom'), 'Test');
    await userEvent.click(form.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.addEntry).toHaveBeenCalledWith(
      expect.objectContaining({ kind, zone: 'right_shoulder', pin }),
    );
  });

  it('does not place a note on the body unless asked to', async () => {
    mocked.addEntry.mockResolvedValue(symptom);
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Ajouter une entrée' }));
    const form = within(screen.getByRole('dialog'));
    await userEvent.selectOptions(form.getByLabelText('Type d’entrée'), 'Note');
    await userEvent.type(form.getByLabelText('Nom'), 'Conseils');
    await userEvent.click(form.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.addEntry.mock.lastCall?.[0]).toMatchObject({ kind: 'note', zone: null });
  });

  it('shows the pins of every kind, on every page of entries', async () => {
    const base = { description: '', created_at: null, updated_at: null };
    const at = '2026-01-10T09:00:00Z';
    const condition: Entry = {
      ...base,
      id: 'c1',
      kind: 'condition',
      name: 'Tendinite',
      start_date: '2026-01-20',
      end_date: null,
      zone: 'right_shoulder',
      pin,
    };
    const links = {
      condition_ids: [],
      activity_ids: [],
      medication_ids: [],
      food_supplement_ids: [],
      analysis_ids: [],
      symptom_ids: [],
      document_ids: [],
      investigation_ids: [],
      turn_id: null,
      appointment_ids: [],
    };
    const note = { ...base, ...links, kind: 'note', name: 'Bleu', date_time: at } as const;
    const notes: Entry[] = [
      { ...note, id: 'n1' }, // not on the body
      { ...note, id: 'n2', zone: 'right_shoulder', pin },
    ];
    mocked.entries.mockImplementation((kind, _limit, offset = 0) => {
      const all = kind === 'note' ? notes : kind === 'condition' ? [condition] : [symptom];
      return Promise.resolve({ total: all.length, items: all.slice(offset, offset + 1) });
    });
    open('/body');
    expect(await screen.findByText('Maladie · Tendinite')).toBeInTheDocument();
    expect(scene.props?.pins.map(({ id }) => id)).toEqual(['c1', symptom.id, 'n2']);
    const legend = within(screen.getByRole('list', { name: 'Types de punaises' }));
    expect(legend.getAllByRole('listitem')).toHaveLength(3);
  });

  it('keeps the form open when saving fails', async () => {
    mocked.addEntry.mockRejectedValue(new ApiError(422, 'future_date'));
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Ajouter une entrée' }));
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('dans le futur');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('adds a temperature with its own name and unit', async () => {
    mocked.addEntry.mockResolvedValue(symptom);
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Ajouter une entrée' }));
    const form = within(screen.getByRole('dialog'));
    await userEvent.selectOptions(form.getByLabelText('Type d’entrée'), 'Mesure');
    await userEvent.selectOptions(form.getByLabelText('Indicateur'), 'Autre (ex. température)');
    await userEvent.type(form.getByLabelText('Nom'), 'Température');
    await userEvent.type(form.getByLabelText('Valeur'), '37.5');
    await userEvent.type(form.getByLabelText('Unité'), '°C');
    await userEvent.click(form.getByRole('button', { name: 'Enregistrer' }));
    const sent = mocked.addEntry.mock.lastCall?.[0];
    expect(sent).toMatchObject({ name: 'Température', value: 37.5, unit: '°C' });
    expect(sent).not.toHaveProperty('metric');
  });

  it('links a note to several conditions and an appointment', async () => {
    const period = { start_date: '2026-01-01', end_date: null };
    const base = { description: '', created_at: null, updated_at: null };
    mocked.addEntry.mockResolvedValue(symptom);
    mocked.entries.mockImplementation((kind) =>
      Promise.resolve({
        total: 1,
        items:
          kind === 'condition'
            ? [
                { ...base, ...period, id: 'i1', kind, name: 'Tendinite' },
                { ...base, ...period, id: 'i2', kind, name: 'Arthrose' },
              ]
            : kind === 'appointment'
              ? [
                  {
                    ...base,
                    id: 'a1',
                    kind,
                    name: 'Kiné',
                    date_time: '2026-01-10T09:00:00Z',
                    condition_ids: [],
                    hidden: false,
                    all_day: false,
                    category: null,
                    source: null,
                    location: '',
                    calendar_url: null,
                  },
                ]
              : [],
      }),
    );
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Ajouter une entrée' }));
    const form = within(screen.getByRole('dialog'));
    await userEvent.selectOptions(form.getByLabelText('Type d’entrée'), 'Note');
    await userEvent.type(form.getByLabelText('Nom'), 'Conseils');
    const conditions = within(form.getByRole('group', { name: 'Maladies liées (facultatif)' }));
    await userEvent.click(conditions.getByText('Maladie · 0 sélection'));
    await userEvent.click(await conditions.findByRole('checkbox', { name: /Tendinite/ }));
    await userEvent.click(conditions.getByRole('checkbox', { name: /Arthrose/ }));
    await userEvent.click(form.getByText('Rendez-vous · 0 sélection'));
    await userEvent.click(await form.findByRole('checkbox', { name: /Kiné/ }));
    await userEvent.click(form.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.addEntry.mock.lastCall?.[0]).toMatchObject({
      kind: 'note',
      name: 'Conseils',
      condition_ids: ['i1', 'i2'],
      appointment_ids: ['a1'],
      medication_ids: [],
    });
  });

  it('keeps what an entry already has when it is corrected', async () => {
    mocked.entries.mockResolvedValue({
      total: 1,
      items: [
        {
          id: 'x1',
          created_at: null,
          updated_at: null,
          kind: 'activity',
          name: 'Sortie du dimanche',
          description: 'Facile',
          sport: 'cycling',
          start_time: '2026-01-11T09:00:00Z',
          end_time: '2026-01-11T10:30:00Z',
          distance_m: 32500,
          calories_kcal: null,
          ...typedActivity,
        },
      ],
    });
    mocked.updateEntry.mockResolvedValue(symptom);
    open('/timeline');
    expect(await screen.findByText('Vélo · 90 min · 32,5 km · Facile')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Modifier : Sortie du dimanche' }));
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.updateEntry).toHaveBeenCalledWith('x1', {
      kind: 'activity',
      name: 'Sortie du dimanche',
      description: 'Facile',
      sport: 'cycling',
      start_time: '2026-01-11T09:00:00.000Z',
      end_time: '2026-01-11T10:30:00.000Z',
      distance_m: 32500,
      calories_kcal: null,
    });
  });

  it('asks before deleting an entry', async () => {
    open('/timeline');
    await userEvent.click(
      await screen.findByRole('button', { name: 'Supprimer : Genou gauche (face antérieure)' }),
    );
    expect(mocked.deleteEntry).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Supprimer' }));
    await waitFor(() => expect(mocked.deleteEntry.mock.lastCall?.[0]).toBe(symptom.id));
  });

  it('falls back to typing a medication when the source is down', async () => {
    mocked.searchMedications.mockRejectedValue(new ApiError(503, 'medications_unavailable'));
    mocked.addEntry.mockResolvedValue(symptom);
    open('/medications');
    await userEvent.type(await screen.findByLabelText('Nom du médicament'), 'doliprane');
    await userEvent.click(screen.getByRole('button', { name: 'Rechercher' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('ne répond pas');
    await userEvent.click(screen.getByRole('button', { name: 'Saisir à la main' }));
    await userEvent.type(screen.getByLabelText('Nom'), 'Doliprane');
    mocked.entries.mockResolvedValue({
      items: [
        {
          id: 'c1',
          created_at: null,
          updated_at: null,
          kind: 'condition',
          name: 'Tendinite',
          description: '',
          start_date: '2026-01-01',
          end_date: null,
        },
      ],
      total: 1,
    });
    await userEvent.click(screen.getByText('Maladie · 0 sélection'));
    await userEvent.click(await screen.findByRole('checkbox', { name: /Tendinite/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer ce médicament' }));
    expect(mocked.addEntry).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Doliprane', condition_ids: ['c1'] }),
    );
  });

  it('shows sources, doubts, urgency and the disclaimer of an analysis', async () => {
    mocked.entries.mockResolvedValue({
      total: 2,
      items: [
        symptom,
        {
          id: '00000000-0000-4000-8000-000000000002',
          created_at: '2026-01-15T13:00:00Z',
          updated_at: '2026-01-15T13:00:00Z',
          kind: 'analysis',
          name: 'Genou à surveiller',
          date_time: '2026-01-15T13:00:00Z',
          description: 'Résumé',
          findings: [
            {
              title: 'Genou',
              explanation: 'Revient après la marche',
              uncertainty: 'peu de données',
              evidence: [symptom.id],
            },
          ],
          questions: ['Faut-il un examen ?'],
          urgent: true,
          urgent_reason: 'Douleur forte',
          is_sample: false,
          condition_id: null,
          symptom_ids: [symptom.id],
          measurement_ids: [],
          appointment_ids: [],
          medication_ids: [],
          food_supplement_ids: [],
          note_ids: [],
          activity_ids: [],
        },
      ],
    });
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Genou à surveiller' }));
    expect(
      await screen.findByText(/S’appuie sur 1 entrée : Genou gauche \(face antérieure\)/),
    ).toBeInTheDocument();
    expect(screen.getByText('Incertitude : peu de données')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('15 ou le 112');
    expect(screen.getByText(/ni un diagnostic ni un avis médical/)).toBeInTheDocument();
  });

  it('offers to sign in again when an export needs it', async () => {
    mocked.requestExport.mockRejectedValue(new ApiError(403, 'recent_sign_in_required'));
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Paramètres' }));
    await userEvent.click(screen.getByRole('button', { name: 'Export' }));
    await userEvent.click(screen.getByRole('button', { name: 'Télécharger' }));
    const link = await screen.findByRole('link', { name: 'Se reconnecter' });
    expect(link).toHaveAttribute('href', '/google?next=/timeline?settings=export');
  });

  it('switches the language from the settings and saves it', async () => {
    mocked.session.mockResolvedValue(makeSession({ language: 'en' }));
    mocked.savePreferences.mockResolvedValue();
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Settings' }));
    const dialog = screen.getByRole('dialog', { name: 'Settings' });
    expect(within(dialog).getByText('marie@example.com')).toBeInTheDocument();
    await userEvent.selectOptions(within(dialog).getByLabelText('Language'), 'Français');
    expect(await screen.findByRole('dialog', { name: 'Paramètres' })).toBeInTheDocument();
    expect(mocked.savePreferences).toHaveBeenCalledWith({ language: 'fr' });
    expect(screen.getByRole('heading', { level: 1, name: 'Chronologie' })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe('fr');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Fermer' }));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('saves the body model chosen in the settings', async () => {
    mocked.session.mockResolvedValue(makeSession({ language: 'en', body_model: 'female' }));
    mocked.savePreferences.mockResolvedValue();
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Settings' }));
    const dialog = screen.getByRole('dialog', { name: 'Settings' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Appearance' }));
    await userEvent.selectOptions(within(dialog).getByLabelText('Body model'), 'Male');
    expect(mocked.savePreferences).toHaveBeenCalledWith({ body_model: 'male' });
    expect(within(dialog).getByLabelText('Body model')).toHaveValue('male');
  });

  it('saves the measurement system chosen in the settings', async () => {
    mocked.savePreferences.mockResolvedValue();
    open('/timeline?settings=user');
    const units = await screen.findByLabelText('Système de mesure');
    expect(units).toHaveValue('metric');
    await userEvent.selectOptions(units, 'Impérial (pouces)');
    expect(mocked.savePreferences).toHaveBeenCalledWith({ unit_system: 'imperial' });
    await waitFor(() => expect(units).toHaveValue('imperial'));
  });

  it('saves the currency chosen in the settings', async () => {
    mocked.savePreferences.mockResolvedValue();
    open('/timeline?settings=user');
    const currency = await screen.findByLabelText('Devise');
    expect(currency).toHaveValue('EUR');
    await userEvent.selectOptions(currency, 'USD');
    expect(mocked.savePreferences).toHaveBeenCalledWith({ currency: 'USD' });
    await waitFor(() => expect(currency).toHaveValue('USD'));
  });

  it('saves an OpenRouter key, then shows what the month costs', async () => {
    mocked.ai.mockResolvedValueOnce({ key_ending: null, limit: null });
    mocked.ai.mockResolvedValue({ key_ending: 'xyz', limit: { amount: 20, currency: 'EUR' } });
    mocked.aiUsage.mockResolvedValue({
      month: '2026-01-01',
      currency: 'EUR',
      spent: 5,
      limit: 20,
      input_tokens: 12345,
      output_tokens: 678,
    });
    mocked.saveAiKey.mockResolvedValue();
    open('/timeline?settings=ai');
    const field = await screen.findByLabelText('Clé d’API OpenRouter');
    expect(field).toHaveAttribute('type', 'password');
    expect(mocked.aiUsage).not.toHaveBeenCalled();
    await userEvent.type(field, 'made-up-openrouter-key');
    await userEvent.click(screen.getAllByRole('button', { name: 'Enregistrer' })[0]!);
    expect(await screen.findByText('Clé utilisée : …xyz')).toBeInTheDocument();
    expect(mocked.saveAiKey.mock.calls[0]?.[0]).toBe('made-up-openrouter-key');
    expect(await screen.findByText(/^5,00\s€$/)).toBeInTheDocument();
    expect(screen.getByText(/^12\s345$/)).toBeInTheDocument();
    expect(screen.getByText(/^25\s% de la limite de 20,00\s€$/)).toBeInTheDocument();
  });

  it('shows the space that the data takes', async () => {
    const usage = {
      total: 600 * 1024 ** 2,
      documents: 512 * 1024 ** 2,
      documents_limit: 1024 ** 3,
      records: 80 * 1024 ** 2,
      search_index: 8 * 1024 ** 2,
      investigations: 0,
    };
    mocked.storage.mockResolvedValueOnce(usage);
    open('/timeline?settings=storage');
    expect(await screen.findByText(/^600\sMo$/)).toBeInTheDocument();
    expect(screen.getByText(/^0\sko$/)).toBeInTheDocument();
    expect(
      screen.getByText(/^Documents : 512\sMo utilisés sur 1\sGo \(50\s%\)$/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/est plein/)).toBeNull();
  });

  it('says when the space for documents is full', async () => {
    mocked.storage.mockResolvedValueOnce({
      total: 1024 ** 3,
      documents: 1024 ** 3,
      documents_limit: 1024 ** 3,
      records: 0,
      search_index: 0,
      investigations: 0,
    });
    open('/timeline?settings=storage');
    expect(await screen.findByText(/est plein/)).toBeInTheDocument();
  });

  it('sets and removes the monthly limit of the AI', async () => {
    mocked.ai.mockResolvedValue({ key_ending: null, limit: { amount: 20, currency: 'USD' } });
    mocked.saveAiLimit.mockResolvedValue();
    open('/timeline?settings=ai');
    // Typed in dollars: it is not offered as if it were euros.
    const field = await screen.findByLabelText('Prix maximum par mois (EUR)');
    expect(field).toHaveValue(null);
    expect(screen.getByText(/Limite actuelle : 20,00\s\$US/)).toBeInTheDocument();
    await userEvent.type(field, '12.5');
    await userEvent.click(screen.getAllByRole('button', { name: 'Enregistrer' })[1]!);
    expect(mocked.saveAiLimit.mock.calls[0]?.[0]).toBe(12.5);
    await userEvent.click(await screen.findByRole('button', { name: 'Retirer la limite' }));
    expect(mocked.saveAiLimit.mock.calls[1]?.[0]).toBeNull();
  });

  it.each([
    ['metric', 'Valeur (cm)', '180.5', 180.5],
    ['imperial', 'Valeur (po)', '70.9', 180.09],
  ] as const)('adds a height typed in %s units', async (unit_system, label, typed, value) => {
    mocked.session.mockResolvedValue(makeSession({ unit_system }));
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Ajouter une entrée' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Ajouter une entrée' }));
    await userEvent.selectOptions(dialog.getByLabelText('Type d’entrée'), 'measurement');
    await userEvent.selectOptions(dialog.getByLabelText('Indicateur'), 'Taille');
    await userEvent.type(dialog.getByLabelText(label), typed);
    await userEvent.click(dialog.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.addEntry).toHaveBeenCalledWith(
      expect.objectContaining({ kind: 'measurement', metric: 'height', name: 'Taille', value }),
    );
  });

  it('shows a height in inches and keeps its exact value when it is not changed', async () => {
    const { id, created_at, updated_at, date_time } = symptom as Extract<
      Entry,
      { kind: 'symptom' }
    >;
    const height: Entry = {
      id,
      created_at,
      updated_at,
      date_time,
      kind: 'measurement',
      name: 'Taille',
      description: '',
      metric: 'height',
      value: 180,
      unit: 'cm',
    };
    mocked.session.mockResolvedValue(makeSession({ unit_system: 'imperial' }));
    mocked.entries.mockResolvedValue({ items: [height], total: 1 });
    open('/timeline');
    expect(await screen.findByText('70,9 po')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Modifier : Taille' }));
    expect(screen.getByLabelText('Valeur (po)')).toHaveValue(70.9);
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.updateEntry).toHaveBeenCalledWith(
      height.id,
      expect.objectContaining({ metric: 'height', value: 180 }),
    );
  });

  it('applies the saved theme on load, without opening the settings', async () => {
    localStorage.setItem('corpus.theme', 'lirk');
    open('/timeline');
    await screen.findByRole('heading', { level: 1, name: 'Chronologie' });
    expect(document.documentElement.dataset.theme).toBe('lirk');
    localStorage.removeItem('corpus.theme');
  });

  it('shows one settings section at a time, chosen in the left panel', async () => {
    mocked.savePreferences.mockResolvedValue();
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Paramètres' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Paramètres' }));
    fireEvent.change(dialog.getByLabelText('Date de naissance'), {
      target: { value: '1980-05-17' },
    });
    await userEvent.click(dialog.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.savePreferences).toHaveBeenCalledWith({ birth_date: '1980-05-17' });
    await waitFor(() => expect(dialog.queryByRole('button', { name: 'Enregistrer' })).toBeNull());

    await userEvent.click(dialog.getByRole('button', { name: 'Apparence' }));
    await userEvent.selectOptions(dialog.getByLabelText('Thème'), 'Sombre');
    expect(document.documentElement.dataset.theme).toBe('dark');
    await userEvent.selectOptions(dialog.getByLabelText('Thème'), 'Lirk (doux)');
    expect(document.documentElement.dataset.theme).toBe('lirk');
    expect(localStorage.getItem('corpus.theme')).toBe('lirk');
    await userEvent.click(dialog.getByRole('button', { name: 'Connecteurs' }));
    expect(dialog.getByRole('heading', { name: 'Garmin Connect' })).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Consentements' }));
    expect(dialog.getByRole('heading', { name: 'Conserver mes données de santé' })).toBeVisible();
    expect(dialog.queryByLabelText('Date de naissance')).toBeNull();

    await userEvent.click(dialog.getByRole('button', { name: 'Suppression' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Supprimer' }));
    const confirm = screen.getByRole('dialog', { name: /Supprimer mon compte/ });
    fireEvent(confirm, new Event('cancel', { bubbles: false, cancelable: true })); // Escape
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    expect(mocked.deleteAccount).not.toHaveBeenCalled();
  });

  it('opens the settings section named in the URL', async () => {
    open('/timeline?settings=export');
    const dialog = within(await screen.findByRole('dialog', { name: 'Paramètres' }));
    expect(dialog.getByRole('button', { name: 'Export' })).toHaveAttribute('aria-current', 'page');
    expect(dialog.getByRole('button', { name: 'Télécharger' })).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Fermer' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('heading', { level: 1, name: 'Chronologie' })).toBeInTheDocument();
  });

  it('shows the first section when the URL names an unknown one', async () => {
    open('/?settings=toString');
    const dialog = within(await screen.findByRole('dialog', { name: 'Paramètres' }));
    expect(dialog.getByLabelText('Langue')).toBeInTheDocument();
  });

  it('keeps the language when it cannot be saved', async () => {
    mocked.savePreferences.mockRejectedValue(new ApiError(0, 'network_error'));
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Paramètres' }));
    await userEvent.selectOptions(screen.getByLabelText('Langue'), 'English');
    expect(await screen.findByRole('alert')).toHaveTextContent('Connexion perdue');
    expect(screen.getByLabelText('Langue')).toHaveValue('fr');
  });

  it('shows the Google picture, or the initial when it does not load', async () => {
    mocked.session.mockResolvedValue(makeSession({ has_picture: true }));
    const { container } = open('/timeline');
    await screen.findByRole('button', { name: 'Paramètres' });
    const image = container.querySelector('img[src="/picture"]')!;
    fireEvent.error(image);
    expect(container.querySelector('img[src="/picture"]')).toBeNull();
    expect(screen.getByText('M')).toBeInTheDocument();
  });

  it('forgets health data on sign-out', async () => {
    mocked.signOut.mockImplementation(() => {
      mocked.session.mockRejectedValue(new ApiError(401, 'authentication_required'));
      return Promise.resolve();
    });
    const { queryClient } = open('/timeline');
    await screen.findByText('Genou gauche (face antérieure)');
    await userEvent.click(screen.getByRole('button', { name: 'Paramètres' }));
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }));
    const confirm = screen.getByRole('dialog', { name: 'Se déconnecter de Corpus ?' });
    expect(mocked.signOut).not.toHaveBeenCalled();
    await userEvent.click(within(confirm).getByRole('button', { name: 'Se déconnecter' }));
    await screen.findByRole('link', { name: 'Continuer avec Google' });
    expect(queryClient.getQueriesData({ queryKey: ['entries'] })).toEqual([]);
  });
});

describe('oura', () => {
  it('syncs by itself once the access is given', async () => {
    mocked.connectOura.mockResolvedValue(ouraOn);
    mocked.oura.mockResolvedValue(ouraOn);
    mocked.syncOura.mockResolvedValue(ouraOn);
    open('/oura?code=made-up&state=abc');
    const dialog = within(await screen.findByRole('dialog', { name: 'Paramètres' }));
    expect(await dialog.findByText('Connecté, en lecture seule')).toBeInTheDocument();
    expect(mocked.connectOura.mock.calls).toEqual([['made-up', 'abc']]);
    await waitFor(() => expect(mocked.syncOura).toHaveBeenCalledTimes(1));
  });

  it('explains a failed sync', async () => {
    mocked.oura.mockResolvedValue(ouraOn);
    mocked.syncOura.mockRejectedValue(new ApiError(409, 'oura_access_incomplete'));
    open('/');
    const title = 'La synchronisation avec Oura a échoué';
    const popup = within(await screen.findByRole('dialog', { name: title }));
    expect(popup.getByRole('alert')).toHaveTextContent('abonnement Oura');
  });

  it('deletes the data only after a confirmation', async () => {
    mocked.deleteOuraData.mockResolvedValue();
    open('/timeline?settings=connectors');
    const name = 'Supprimer les données Oura';
    await userEvent.click(await screen.findByRole('button', { name }));
    expect(mocked.deleteOuraData).not.toHaveBeenCalled();
    const confirm = screen.getByRole('dialog', { name: `${name} ?` });
    await userEvent.click(within(confirm).getByRole('button', { name }));
    await waitFor(() => expect(mocked.deleteOuraData).toHaveBeenCalledTimes(1));
  });

  it('shows everything about a day', async () => {
    mocked.entries.mockResolvedValue({ items: [ouraDay], total: 1 });
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: /Oura/ }));
    const details = within(await screen.findByRole('dialog', { name: /Oura/ }));
    for (const text of ['77 /100', 'Solide', 'Coffee', 'Activé', 'Se coucher plus tôt'])
      expect(details.getByText(text)).toBeInTheDocument();
    expect(details.getByText(/22:30.*00:30/)).toBeInTheDocument();
    expect(details.getByText('40 ans · Femme · 175 cm · 70,5 kg')).toBeInTheDocument();
  });
});

describe('withings', () => {
  const connectors = async () => {
    open('/timeline?settings=connectors');
    return within(await screen.findByRole('dialog', { name: 'Paramètres' }));
  };

  it('asks whose data it is before the first import', async () => {
    mocked.connectWithings.mockResolvedValue(withingsAsks);
    mocked.withings.mockResolvedValue(withingsAsks);
    open('/withings?code=made-up&state=abc');
    const dialog = within(await screen.findByRole('dialog', { name: 'Paramètres' }));
    expect(await dialog.findByText('Est-ce bien vous ?')).toBeInTheDocument();
    expect(dialog.getByText(/70,5 kg, le 14 janvier 2026/)).toBeInTheDocument();
    expect(mocked.connectWithings.mock.calls).toEqual([['made-up', 'abc']]);
    expect(mocked.syncWithings).not.toHaveBeenCalled();

    mocked.confirmWithings.mockResolvedValue(withingsOn);
    mocked.withings.mockResolvedValue(withingsOn);
    mocked.syncWithings.mockResolvedValue(withingsOn);
    await userEvent.click(dialog.getByRole('button', { name: 'Oui, importer mes données' }));
    await waitFor(() => expect(mocked.syncWithings).toHaveBeenCalledTimes(1));
    expect(await dialog.findByText('Connecté, en lecture seule')).toBeInTheDocument();
  });

  it('disconnects when it is someone else', async () => {
    mocked.withings.mockResolvedValue(withingsAsks);
    mocked.disconnectWithings.mockResolvedValue();
    const dialog = await connectors();
    const refuse = await dialog.findByRole('button', { name: 'Non, déconnecter' });
    mocked.withings.mockResolvedValue(withingsOff);
    await userEvent.click(refuse);
    expect(await dialog.findByRole('button', { name: 'Connecter Withings' })).toBeEnabled();
    expect(mocked.syncWithings).not.toHaveBeenCalled();
  });

  it('syncs on arrival, and says what was left out', async () => {
    const partial = { ...withingsOn, skipped: 2 };
    mocked.withings.mockResolvedValue(partial);
    mocked.syncWithings.mockResolvedValue(partial);
    const dialog = await connectors();
    await waitFor(() => expect(mocked.syncWithings).toHaveBeenCalledTimes(1));
    expect(await dialog.findByText(/^2 mesures/)).toBeInTheDocument();
  });

  it('explains a failed sync', async () => {
    mocked.withings.mockResolvedValue(withingsOn);
    mocked.syncWithings.mockRejectedValue(new ApiError(409, 'withings_access_expired'));
    open('/');
    const title = 'La synchronisation avec Withings a échoué';
    const popup = within(await screen.findByRole('dialog', { name: title }));
    expect(popup.getByRole('alert')).toHaveTextContent('ne donne plus accès');
  });

  it('refuses another person', async () => {
    mocked.connectWithings.mockRejectedValue(new ApiError(409, 'tracker_other_person'));
    open('/withings?code=made-up&state=abc');
    expect(await screen.findByRole('alert')).toHaveTextContent('Ce n’est pas la personne');
  });

  it('says so when the access was refused', async () => {
    open('/withings?error=access_denied&state=abc');
    expect(await screen.findByRole('alert')).toHaveTextContent('n’a pas donné accès');
    expect(mocked.connectWithings).not.toHaveBeenCalled();
  });

  it('deletes the data only after a confirmation', async () => {
    mocked.deleteWithingsData.mockResolvedValue();
    const dialog = await connectors();
    const name = 'Supprimer les données Withings';
    await userEvent.click(await dialog.findByRole('button', { name }));
    expect(mocked.deleteWithingsData).not.toHaveBeenCalled();
    const confirm = screen.getByRole('dialog', { name: `${name} ?` });
    await userEvent.click(within(confirm).getByRole('button', { name }));
    await waitFor(() => expect(mocked.deleteWithingsData).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(confirm).not.toBeInTheDocument());
  });

  it('shows a reading in the timeline', async () => {
    mocked.entries.mockResolvedValue({ items: [reading], total: 1 });
    open('/timeline');
    expect(await screen.findByText('Mesure · Withings')).toBeInTheDocument();
    const detail = 'Tension systolique 121 mmHg · Tension diastolique 80 mmHg';
    expect(screen.getByText(detail)).toBeInTheDocument();
  });
});

describe('garmin', () => {
  const connectors = async () => {
    open('/timeline?settings=connectors');
    return within(await screen.findByRole('dialog', { name: 'Paramètres' }));
  };

  it('syncs on arrival when connected, then refreshes the data', async () => {
    mocked.garmin.mockResolvedValue(garminOn);
    mocked.syncGarmin.mockResolvedValue(garminOn);
    open('/');
    await waitFor(() => expect(mocked.syncGarmin).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(mocked.metrics).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('does not sync when Garmin is not connected', async () => {
    open('/');
    await waitFor(() => expect(mocked.garmin).toHaveBeenCalled());
    await screen.findByText('Aucune mesure sur la période');
    expect(mocked.syncGarmin).not.toHaveBeenCalled();
  });

  it('explains a failed sync in a pop-up and keeps the app usable', async () => {
    mocked.garmin.mockResolvedValue(garminOn);
    mocked.syncGarmin.mockRejectedValue(new ApiError(409, 'garmin_key_refused'));
    open('/timeline');
    const popup = await screen.findByRole('dialog', { name: /synchronisation.*échoué/ });
    expect(within(popup).getByRole('alert')).toHaveTextContent('Garmin a refusé votre clé');
    expect(screen.getByText('Genou gauche (face antérieure)')).toBeInTheDocument();
    await userEvent.click(within(popup).getByRole('button', { name: 'Réglages Garmin' }));
    expect(screen.queryByRole('dialog', { name: /échoué/ })).toBeNull();
    const settings = within(screen.getByRole('dialog', { name: 'Paramètres' }));
    expect(await settings.findByText('Clé utilisée : …xyz')).toBeInTheDocument();
  });

  it('retries from the pop-up', async () => {
    mocked.garmin.mockResolvedValue(garminOn);
    mocked.syncGarmin.mockRejectedValueOnce(new ApiError(503, 'garmin_unavailable'));
    mocked.syncGarmin.mockResolvedValueOnce(garminOn);
    open('/');
    const popup = await screen.findByRole('dialog');
    await userEvent.click(within(popup).getByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(mocked.syncGarmin).toHaveBeenCalledTimes(2);
  });

  it('saves the key, starts the first sync and shows only the end of the key', async () => {
    mocked.connectGarmin.mockResolvedValue(garminOn);
    mocked.syncGarmin.mockResolvedValue(garminOn);
    const dialog = await connectors();
    const field = await dialog.findByLabelText('Clé d’API personnelle');
    expect(field).toHaveAttribute('type', 'password');
    mocked.garmin.mockResolvedValue(garminOn);
    await userEvent.type(field, ' made-up-key-for-this-test-xyz ');
    await userEvent.click(dialog.getByRole('button', { name: 'Connecter' }));
    expect(mocked.connectGarmin.mock.lastCall?.[0]).toBe('made-up-key-for-this-test-xyz');
    expect(await dialog.findByText('Clé utilisée : …xyz')).toBeInTheDocument();
    expect(mocked.syncGarmin).toHaveBeenCalledTimes(1);
    expect(dialog.queryByLabelText('Clé d’API personnelle')).toBeNull();
  });

  it('shows and hides the key while it is typed', async () => {
    const dialog = await connectors();
    const field = await dialog.findByLabelText('Clé d’API personnelle');
    await userEvent.type(field, 'made-up-key');
    await userEvent.click(dialog.getByRole('button', { name: 'Afficher la clé' }));
    expect(field).toHaveAttribute('type', 'text');
    expect(field).toHaveValue('made-up-key');
    await userEvent.click(dialog.getByRole('button', { name: 'Masquer la clé' }));
    expect(field).toHaveAttribute('type', 'password');
    expect(mocked.connectGarmin).not.toHaveBeenCalled();
  });

  it('says when the key is refused, and does not sync', async () => {
    mocked.connectGarmin.mockRejectedValue(new ApiError(409, 'garmin_key_refused'));
    const dialog = await connectors();
    await userEvent.type(
      await dialog.findByLabelText('Clé d’API personnelle'),
      'made-up-key-for-this-test',
    );
    await userEvent.click(dialog.getByRole('button', { name: 'Connecter' }));
    expect(await dialog.findByRole('alert')).toHaveTextContent('Garmin a refusé votre clé');
    expect(mocked.syncGarmin).not.toHaveBeenCalled();
  });

  it('disconnects', async () => {
    mocked.garmin.mockResolvedValue(garminOn);
    mocked.syncGarmin.mockResolvedValue(garminOn);
    mocked.disconnectGarmin.mockResolvedValue();
    const dialog = await connectors();
    const button = await dialog.findByRole('button', { name: 'Déconnecter' });
    mocked.garmin.mockResolvedValue(garminOff);
    await userEvent.click(button);
    expect(await dialog.findByLabelText('Clé d’API personnelle')).toBeInTheDocument();
  });

  it('shows an imported day in the timeline, read-only', async () => {
    mocked.entries.mockResolvedValue({ items: [garminDay], total: 1 });
    open('/timeline');
    expect(await screen.findByText('Bilan quotidien · Garmin Connect')).toBeInTheDocument();
    expect(screen.getByText(/Fréquence au repos 55 bpm/)).toHaveTextContent(/pas · 6,1 km/);
    expect(screen.queryByRole('button', { name: /^(Modifier|Supprimer) :/ })).toBeNull();
  });
});

describe('google calendar', () => {
  const withAi = makeSession({ consents: { health_storage: true, ai_analysis: true } });
  const connectors = async () => {
    open('/timeline?settings=connectors');
    return within(await screen.findByRole('dialog', { name: 'Paramètres' }));
  };

  it('gives the code to the API, then imports the appointments', async () => {
    mocked.session.mockResolvedValue(withAi);
    mocked.connectCalendar.mockResolvedValue(calendarOn);
    mocked.calendar.mockResolvedValue(calendarOn);
    mocked.syncCalendar.mockResolvedValue(calendarOn);
    open('/google-calendar?code=made-up&state=abc');
    const dialog = within(await screen.findByRole('dialog', { name: 'Paramètres' }));
    expect(await dialog.findByText('Connecté, en lecture seule')).toBeInTheDocument();
    expect(mocked.connectCalendar.mock.calls).toEqual([['made-up', 'abc']]);
    await waitFor(() => expect(mocked.syncCalendar).toHaveBeenCalledTimes(1));
  });

  it('explains a refused access', async () => {
    open('/google-calendar?error=access_denied&state=abc');
    expect(await screen.findByRole('alert')).toHaveTextContent('n’a pas donné accès');
    expect(mocked.connectCalendar).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('link', { name: 'Retour aux paramètres' }));
    expect(await screen.findByRole('dialog', { name: 'Paramètres' })).toBeInTheDocument();
  });

  it('explains a failed connection', async () => {
    mocked.connectCalendar.mockRejectedValue(new ApiError(409, 'calendar_connection_failed'));
    open('/google-calendar?code=made-up&state=abc');
    expect(await screen.findByRole('alert')).toHaveTextContent('n’a pas abouti');
  });

  it('needs the AI consent to connect and to import', async () => {
    mocked.calendar.mockResolvedValue(calendarOn);
    const dialog = await connectors();
    expect(await dialog.findByText(/Acceptez d’abord l’analyse par IA/)).toBeInTheDocument();
    expect(await dialog.findByRole('button', { name: 'Déconnecter' })).toBeEnabled();
    expect(dialog.queryByRole('button', { name: 'Synchroniser' })).toBeNull();
    expect(mocked.syncCalendar).not.toHaveBeenCalled();
  });

  it('says why the connection cannot start', async () => {
    mocked.session.mockResolvedValue(withAi);
    mocked.authorizeCalendar.mockRejectedValue(new ApiError(403, 'google_disabled'));
    const dialog = await connectors();
    await userEvent.click(await dialog.findByRole('button', { name: 'Connecter Google Agenda' }));
    expect(await dialog.findByRole('alert')).toHaveTextContent('Google n’est pas configuré');
    expect(mocked.syncCalendar).not.toHaveBeenCalled();
  });

  it('explains a failed import in a pop-up', async () => {
    mocked.session.mockResolvedValue(withAi);
    mocked.calendar.mockResolvedValue(calendarOn);
    mocked.syncCalendar.mockRejectedValue(new ApiError(409, 'calendar_access_expired'));
    open('/timeline');
    const popup = await screen.findByRole('dialog', { name: /Google Agenda a échoué/ });
    await userEvent.click(within(popup).getByRole('button', { name: 'Réglages Google Agenda' }));
    expect(await screen.findByRole('button', { name: 'Redonner l’accès' })).toBeInTheDocument();
  });

  it('shows an imported appointment with its category and link, and hides it', async () => {
    mocked.entries.mockResolvedValue({ items: [importedAppointment], total: 1 });
    mocked.hideAppointment.mockResolvedValue({ ...importedAppointment, hidden: true });
    open('/timeline');
    expect(await screen.findByText('Kinésithérapeute')).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: 'Ouvrir dans Google Agenda : RDV Martin' }),
    ).toHaveAttribute('href', importedAppointment.calendar_url);
    expect(screen.getByText('12 rue de la Paix, Paris')).toBeInTheDocument();
    const map = screen.getByRole('link', { name: 'Ouvrir dans Google Maps : RDV Martin' });
    expect(map).toHaveAttribute(
      'href',
      'https://www.google.com/maps/search/?api=1&query=12%20rue%20de%20la%20Paix%2C%20Paris',
    );
    expect(map).toHaveAttribute('rel', 'noreferrer');
    expect(screen.queryByRole('button', { name: /^Supprimer :/ })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Masquer : RDV Martin' }));
    expect(mocked.hideAppointment).toHaveBeenCalledWith(importedAppointment.id, true);
  });

  it('corrects the category and the condition of an imported appointment only', async () => {
    const condition: Entry = {
      id: 'i1',
      created_at: null,
      updated_at: null,
      kind: 'condition',
      name: 'Tendinite',
      description: '',
      start_date: '2026-01-01',
      end_date: null,
    };
    mocked.entries.mockImplementation((kind) =>
      Promise.resolve({
        items: [kind === 'condition' ? condition : importedAppointment],
        total: 1,
      }),
    );
    mocked.correctAppointment.mockResolvedValue({ ...importedAppointment, condition_ids: ['i1'] });
    open('/timeline');
    await userEvent.click(await screen.findByRole('button', { name: 'Modifier : RDV Martin' }));
    const dialog = within(screen.getByRole('dialog'));
    expect(dialog.queryByLabelText('Nom')).toBeNull();
    await userEvent.click(dialog.getByText('Maladie · 0 sélection'));
    await userEvent.click(await dialog.findByRole('checkbox', { name: /Tendinite/ }));
    expect(dialog.getByLabelText('Catégorie')).toHaveValue('physiotherapist');
    await userEvent.selectOptions(dialog.getByLabelText('Catégorie'), 'Ostéopathe');
    await userEvent.click(dialog.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.correctAppointment).toHaveBeenCalledWith(importedAppointment.id, {
      category: 'osteopath',
      condition_ids: ['i1'],
    });
    expect(await screen.findByText('Entrée modifiée.')).toBeInTheDocument();
  });

  it('shows hidden appointments on request, to bring them back', async () => {
    const hidden = { ...importedAppointment, hidden: true };
    mocked.entries.mockImplementation((_kind, _limit, _offset, includeHidden) =>
      Promise.resolve(includeHidden ? { items: [hidden], total: 1 } : { items: [], total: 0 }),
    );
    mocked.hideAppointment.mockResolvedValue(importedAppointment);
    open('/timeline');
    await userEvent.click(await screen.findByLabelText('Afficher les rendez-vous masqués'));
    expect(await screen.findByText('Masqué · Kinésithérapeute')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Afficher de nouveau : RDV Martin' }));
    expect(mocked.hideAppointment).toHaveBeenCalledWith(importedAppointment.id, false);
  });
});

describe('calendar', () => {
  const at = (id: string, name: string, days: number): Entry => ({
    ...importedAppointment,
    id,
    name,
    date_time: new Date(Date.now() + days * 86_400_000).toISOString(),
  });

  /** Answers a search with the entries of its range of dates. */
  const serve = (entries: Entry[]) =>
    mocked.searchEntries.mockImplementation(({ start, end }) => {
      const items = entries.filter((entry) => {
        const time = Date.parse(entryDate(entry));
        return time >= Date.parse(start!) && time <= Date.parse(end!);
      });
      return Promise.resolve({ items, total: items.length });
    });

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-01-15T12:00:00Z') });
    const items = [at('a1', 'Dentiste', 5), at('a2', 'Bilan sanguin', -5), at('a3', 'IRM', 30)];
    serve(items);
  });
  afterEach(() => {
    localStorage.removeItem('corpus.calendarView');
    vi.useRealTimers();
  });

  it('shows the month, then the chosen day, with past and upcoming apart', async () => {
    open('/');
    await userEvent.click(await screen.findByRole('link', { name: 'Calendrier' }));
    const list = within(await screen.findByRole('region', { name: 'janvier 2026' }));
    await list.findByRole('button', { name: 'Dentiste' });
    expect(list.getAllByRole('heading', { level: 3 }).map((item) => item.textContent)).toEqual([
      'À venir',
      'Passés',
    ]);
    expect(list.queryByRole('button', { name: 'IRM' })).toBeNull();
    expect(mocked.searchEntries.mock.lastCall?.[0]).toMatchObject({ kind: null, name: '' });

    await userEvent.click(
      screen.getByRole('button', { name: 'samedi 10 janvier 2026 · 1 événement' }),
    );
    expect(list.getByRole('button', { name: 'Bilan sanguin' })).toBeInTheDocument();
    expect(list.queryByRole('button', { name: 'Dentiste' })).toBeNull();
    await userEvent.click(list.getByRole('button', { name: 'Voir tout le mois' }));
    expect(list.getByRole('button', { name: 'Dentiste' })).toBeInTheDocument();
  });

  it('moves between months and comes back to today', async () => {
    open('/appointments');
    await userEvent.click(await screen.findByRole('button', { name: 'Mois suivant' }));
    const february = within(screen.getByRole('region', { name: 'février 2026' }));
    expect(await february.findByRole('button', { name: 'IRM' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Mois suivant' }));
    expect(await screen.findByText('Aucun événement ce mois-ci.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Aujourd’hui' }));
    expect(screen.getByRole('region', { name: 'janvier 2026' })).toBeInTheDocument();
  });

  it('shows the week and 3 days, opens an appointment and remembers the view', async () => {
    open('/appointments');
    await userEvent.click(await screen.findByRole('button', { name: 'Semaine' }));
    expect(screen.getByRole('region', { name: '12–18 janv. 2026' })).toBeInTheDocument();
    expect(await screen.findByText('Aucun événement sur ces jours.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Semaine suivante' }));
    const event = /^Dentiste · mardi 20 janvier 2026 · /;
    await userEvent.click(await screen.findByRole('button', { name: event }));
    expect(screen.getByRole('dialog', { name: 'Dentiste' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Fermer' }));

    await userEvent.click(screen.getByRole('button', { name: 'Aujourd’hui' }));
    await userEvent.click(screen.getByRole('button', { name: '3 jours' }));
    expect(screen.getByRole('region', { name: '15–17 janv. 2026' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '3 jours suivants' }));
    expect(await screen.findByRole('button', { name: event })).toBeInTheDocument();
    expect(localStorage.getItem('corpus.calendarView')).toBe('threeDays');
  });

  it('shows every event of the timeline, and filters them by type', async () => {
    serve([
      { ...symptom, name: 'Gêne', date_time: '2026-01-14T09:00:00Z' },
      at('a1', 'Dentiste', 0),
    ]);
    open('/appointments');
    const list = within(await screen.findByRole('region', { name: 'janvier 2026' }));
    expect(await list.findByRole('button', { name: 'Gêne' })).toBeInTheDocument();
    expect(list.getByRole('button', { name: 'Dentiste' })).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText('Type d’entrée'), 'symptom');
    await waitFor(() =>
      expect(mocked.searchEntries.mock.lastCall?.[0]).toMatchObject({ kind: 'symptom' }),
    );
    expect(screen.queryByLabelText('Afficher les rendez-vous masqués')).toBeNull();
  });
});

describe('timeline filters', () => {
  it('isolates the entries linked to a condition', async () => {
    const condition: Entry = {
      id: 'c1',
      created_at: null,
      updated_at: null,
      kind: 'condition',
      name: 'Tendinite',
      description: '',
      start_date: '2026-01-01',
      end_date: null,
    };
    const linked: Entry = { ...symptom, name: 'Gêne', condition_ids: ['c1'] };
    mocked.entries.mockImplementation((kind) => {
      const items = kind === 'condition' ? [condition] : [condition, linked];
      return Promise.resolve({ items, total: items.length });
    });
    mocked.searchEntries.mockResolvedValue({ items: [linked], total: 1 });
    open('/timeline');
    const filter = await screen.findByLabelText('Liées à une maladie');
    expect(await screen.findByRole('button', { name: 'Tendinite' })).toBeInTheDocument();
    await userEvent.selectOptions(filter, 'Tendinite');
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Tendinite' })).not.toBeInTheDocument(),
    );
    expect(screen.getByRole('button', { name: 'Gêne' })).toBeInTheDocument();
    expect(mocked.searchEntries.mock.lastCall?.[0]).toMatchObject({
      kind: null,
      condition_id: 'c1',
    });
    await userEvent.selectOptions(filter, 'Toutes les maladies');
    expect(await screen.findByRole('button', { name: 'Tendinite' })).toBeInTheDocument();
  });

  it('filters by name and by period, with the name out of the address', async () => {
    mocked.searchEntries.mockResolvedValue({ items: [], total: 0 });
    open('/timeline');
    await userEvent.type(await screen.findByLabelText('Rechercher par nom'), ' genou ');
    expect(
      await screen.findByText('Aucun événement ne correspond à ces filtres.'),
    ).toBeInTheDocument();
    // One request once the typing stops, not one per letter.
    expect(mocked.searchEntries.mock.calls).toEqual([
      [
        {
          kind: null,
          limit: 25,
          offset: 0,
          include_hidden: false,
          name: 'genou',
          start: null,
          end: null,
          condition_id: null,
        },
      ],
    ]);

    const period = screen.getByLabelText('Période');
    await userEvent.selectOptions(period, '7 derniers jours');
    await waitFor(() => expect(mocked.searchEntries).toHaveBeenCalledTimes(2));
    const { start, end } = mocked.searchEntries.mock.lastCall![0];
    const days = (Date.parse(end!) - Date.parse(start!)) / 86_400_000;
    expect(Math.round(days)).toBe(8); // today and the 7 days before
    expect(Date.parse(end!)).toBeGreaterThan(Date.now());

    // Choosing dates starts from the preset.
    await userEvent.selectOptions(period, 'Choisir les dates');
    expect(screen.getByLabelText('Du')).toHaveValue(start!.slice(0, 10));
    fireEvent.change(screen.getByLabelText('Du'), { target: { value: '2026-01-10' } });
    fireEvent.change(screen.getByLabelText('Au'), { target: { value: '2026-01-12' } });
    await waitFor(() => expect(mocked.searchEntries).toHaveBeenCalledTimes(3));
    const last = mocked.searchEntries.mock.lastCall![0];
    expect(last.start).toMatch(/^2026-01-10T00:00:00.000[+-]\d\d:\d\d$/);
    expect(last.end).toMatch(/^2026-01-12T23:59:59.999[+-]\d\d:\d\d$/);
  });
});

it('shows every condition of an entry, and one of them can be removed', async () => {
  const base = { created_at: null, updated_at: null, description: '' };
  const conditions: Entry[] = ['Tendinite', 'Arthrose'].map((name, index) => ({
    ...base,
    id: `c${index}`,
    kind: 'condition',
    name,
    start_date: '2026-01-01',
    end_date: null,
  }));
  const linked: Entry = { ...symptom, condition_ids: ['c0', 'c1'] };
  mocked.entries.mockImplementation((kind) => {
    const items = kind === 'condition' ? conditions : [linked];
    return Promise.resolve({ items, total: items.length });
  });
  mocked.updateEntry.mockResolvedValue(linked);
  open('/timeline');
  expect(await screen.findByText('Maladies : Tendinite et Arthrose')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /^Modifier :/ }));
  await userEvent.click(screen.getByText('Maladie · 2 sélection'));
  await userEvent.click(await screen.findByRole('checkbox', { name: /Tendinite/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
  expect(mocked.updateEntry.mock.lastCall?.[1]).toMatchObject({ condition_ids: ['c1'] });
});

it('opens the details of an entry, then those of the entries linked to it', async () => {
  const condition: Entry = {
    id: 'c1',
    created_at: null,
    updated_at: null,
    kind: 'condition',
    name: 'Tendinite',
    description: 'Suivie par le kiné',
    start_date: '2026-01-01',
    end_date: null,
  };
  const linked: Entry = { ...symptom, name: 'Gêne', condition_ids: ['c1'] };
  const other: Entry = { ...symptom, id: 's2', name: 'Migraine' };
  mocked.entries.mockResolvedValue({ items: [linked, other, condition], total: 3 });
  open('/timeline');
  await userEvent.click(await screen.findByRole('button', { name: 'Tendinite' }));
  const dialog = within(screen.getByRole('dialog', { name: 'Tendinite' }));
  expect(dialog.getByText('1 janvier 2026')).toBeInTheDocument();
  expect(dialog.getByText('En cours')).toBeInTheDocument();
  expect(dialog.getByText('Suivie par le kiné')).toBeInTheDocument();
  // The link is stored on the symptom, and shown from both sides.
  await userEvent.click(await dialog.findByRole('button', { name: /Gêne/ }));
  expect(dialog.queryByRole('button', { name: /Migraine/ })).toBeNull();
  expect(screen.getByRole('dialog', { name: 'Gêne' })).toBeInTheDocument();
  expect(dialog.getByText('4/10')).toBeInTheDocument();
  expect(dialog.getByRole('button', { name: /Tendinite/ })).toBeInTheDocument();
  await userEvent.click(dialog.getByRole('button', { name: 'Retour' }));
  expect(screen.getByRole('dialog', { name: 'Tendinite' })).toBeInTheDocument();
  await userEvent.click(dialog.getByRole('button', { name: 'Fermer' }));
  expect(screen.queryByRole('dialog')).toBeNull();
});

it('shows every known value of an imported day', async () => {
  mocked.entries.mockResolvedValue({ items: [garminDay], total: 1 });
  open('/timeline');
  await userEvent.click(await screen.findByRole('button', { name: /^Bilan quotidien/ }));
  const dialog = within(screen.getByRole('dialog'));
  expect(dialog.getByText('au repos 55 · min 50 · max 140 bpm')).toBeInTheDocument();
  expect(dialog.getByText('profond 90 · léger 270 · paradoxal 90 min')).toBeInTheDocument();
  expect(dialog.getByText('70,5 kg')).toBeInTheDocument();
  expect(dialog.queryByText('Stress')).toBeNull(); // not given by the watch
});

it('shows an imported activity by its sport and title, and only lets its texts change', async () => {
  const activity: Entry = {
    ...typedActivity,
    id: 'a1',
    created_at: null,
    updated_at: null,
    kind: 'activity',
    name: '',
    description: '',
    sport: 'running',
    start_time: '2026-01-11T09:00:00Z',
    end_time: '2026-01-11T10:00:00Z',
    distance_m: 10000,
    calories_kcal: 938,
    source: 'garmin',
    source_title: 'Deauville Jogging',
    source_url: 'https://connect.garmin.com/app/activity/555',
    average_heart_rate_bpm: 150,
    max_heart_rate_bpm: 172,
    average_speed_mps: 2.5,
    heart_rate_zones_s: [60, 0, 3000, 480, 0],
  };
  mocked.entries.mockResolvedValue({ items: [activity], total: 1 });
  mocked.updateEntry.mockResolvedValue(activity);
  open('/timeline');
  expect(await screen.findByText('60 min · 10 km · 150 bpm · 938 kcal')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Supprimer :/ })).toBeNull();

  const title = 'Course à pied - Deauville Jogging';
  expect(
    screen.getByRole('link', { name: `Ouvrir dans Garmin Connect : ${title}` }),
  ).toHaveAttribute('href', activity.source_url);

  await userEvent.click(screen.getByRole('button', { name: title }));
  const details = within(screen.getByRole('dialog'));
  expect(details.getByText('moyenne 150 · max 172 bpm')).toBeInTheDocument();
  expect(details.getByText('moyenne 9 km/h')).toBeInTheDocument();
  await userEvent.click(details.getByRole('button', { name: 'Fermer' }));

  // Saved as it is, the proposed title stays the one of Garmin. Changed, it is a name.
  for (const [typed, name] of [
    [title, ''],
    ['Footing', 'Footing'],
  ] as const) {
    await userEvent.click(screen.getByRole('button', { name: `Modifier : ${title}` }));
    const form = within(screen.getByRole('dialog'));
    expect(form.queryByLabelText('Sport')).toBeNull();
    const field = form.getByLabelText('Nom');
    expect(field).toHaveValue(title);
    await userEvent.clear(field);
    await userEvent.type(field, typed);
    await userEvent.click(form.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.updateEntry).toHaveBeenLastCalledWith(
      'a1',
      expect.objectContaining({ kind: 'activity', name }),
    );
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  }
});

it('links a symptom to an activity', async () => {
  const run: Entry = {
    ...typedActivity,
    id: 'a1',
    created_at: null,
    updated_at: null,
    kind: 'activity',
    name: 'Footing',
    description: '',
    sport: 'running',
    start_time: '2026-01-11T09:00:00Z',
    end_time: '2026-01-11T10:00:00Z',
    distance_m: null,
    calories_kcal: null,
  };
  const linked = { ...symptom, name: 'Genou', activity_ids: ['a0'] } as Entry;
  mocked.entries.mockImplementation((kind) => {
    const items = [linked, run].filter((entry) => !kind || entry.kind === kind);
    return Promise.resolve({ items, total: items.length });
  });
  mocked.updateEntry.mockResolvedValue(linked);
  open('/timeline');
  await userEvent.click(await screen.findByRole('button', { name: 'Modifier : Genou' }));
  const form = within(screen.getByRole('dialog'));
  await userEvent.click(form.getByText(/^Activité · 1/));
  await userEvent.click(await form.findByRole('checkbox', { name: /Footing/ }));
  await userEvent.click(form.getByRole('button', { name: 'Enregistrer' }));
  expect(mocked.updateEntry).toHaveBeenCalledWith(
    linked.id,
    expect.objectContaining({ kind: 'symptom', activity_ids: ['a0', 'a1'] }),
  );
});

it('links a medication to several conditions', async () => {
  const base = { created_at: null, updated_at: null, description: '' };
  const period = { start_date: '2026-01-01', end_date: null };
  const medication: Entry = {
    ...base,
    ...period,
    id: 'm1',
    kind: 'medication',
    name: 'Doliprane',
    medication_id: 'manual',
    source: 'manual',
    country: null,
    ingredients: [],
    posology: '',
    condition_ids: ['c0'],
  };
  const conditions: Entry[] = ['Tendinite', 'Arthrose'].map((name, index) => ({
    ...base,
    ...period,
    id: `c${index}`,
    kind: 'condition',
    name,
  }));
  mocked.entries.mockImplementation((kind) => {
    const items = kind === 'condition' ? conditions : [medication];
    return Promise.resolve({ items, total: items.length });
  });
  mocked.updateEntry.mockResolvedValue(medication);
  open('/timeline');
  await userEvent.click(await screen.findByRole('button', { name: 'Modifier : Doliprane' }));
  await userEvent.click(screen.getByText('Maladie · 1 sélection'));
  await userEvent.click(await screen.findByRole('checkbox', { name: /Arthrose/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
  expect(mocked.updateEntry.mock.lastCall).toMatchObject([
    'm1',
    { kind: 'medication', name: 'Doliprane', condition_ids: ['c0', 'c1'] },
  ]);
});

it('edits the type of a medical appointment', async () => {
  const test: Entry = {
    id: 't1',
    created_at: null,
    updated_at: null,
    kind: 'appointment',
    name: 'Bilan',
    description: '',
    date_time: '2026-01-15T12:00:00Z',
    condition_ids: [],
    category: 'blood_test',
    hidden: false,
    all_day: false,
    source: null,
    location: '',
    calendar_url: null,
  };
  mocked.entries.mockResolvedValue({ items: [test], total: 1 });
  mocked.updateEntry.mockResolvedValue(test);
  open('/timeline');
  expect(await screen.findByText('Prise de sang')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Modifier : Bilan' }));
  const category = screen.getByLabelText('Catégorie (facultatif)');
  expect(category).toHaveValue('blood_test');
  await userEvent.selectOptions(category, 'IRM');
  await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
  expect(mocked.updateEntry.mock.lastCall).toMatchObject([
    't1',
    { kind: 'appointment', name: 'Bilan', category: 'mri' },
  ]);
});

describe('menu and metric detail', () => {
  afterEach(() => localStorage.removeItem('corpus.sidebar'));

  it('collapses the menu with its button or Ctrl+B, and remembers it', async () => {
    open('/metrics');
    const button = await screen.findByRole('button', { name: 'Réduire le menu' });
    await userEvent.click(button);
    expect(button).toHaveAttribute('aria-expanded', 'false');
    expect(localStorage.getItem('corpus.sidebar')).toBe('collapsed');
    fireEvent.keyDown(document.body, { key: 'b', ctrlKey: true });
    expect(button).toHaveAttribute('aria-expanded', 'true');
  });

  it('expands a metric to show its chart in detail', async () => {
    const at = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString();
    mocked.metrics.mockResolvedValue([
      {
        metric: 'resting_heart_rate',
        points: [
          { occurred_at: at(3), value: 58, source: null },
          { occurred_at: at(1), value: 64, source: null },
        ],
        average: 61,
        change: 6,
      },
    ]);
    open('/metrics');
    await userEvent.click(
      await screen.findByRole('button', { name: 'Agrandir : Fréquence au repos' }),
    );
    const dialog = screen.getByRole('dialog', { name: 'Fréquence au repos' });
    expect(within(dialog).getByText('Minimum').nextSibling).toHaveTextContent('58');
    expect(within(dialog).getByText('Maximum').nextSibling).toHaveTextContent('64');
    await userEvent.selectOptions(within(dialog).getByLabelText('Période'), 'month');
    await waitFor(() => expect(mocked.metrics).toHaveBeenCalledWith(30));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Fermer' }));
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});
