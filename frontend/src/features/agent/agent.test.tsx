import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { calendarOff, garminOff, makeSession, symptom } from '../../../tests/fixtures';
import { renderWithProviders } from '../../../tests/render';
import { AppRoutes } from '../../App';
import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type { Entry, Investigation, ProgressLine, Turn } from '../../shared/api/types';
import {
  applyLine,
  branchOf,
  branchStart,
  canMerge,
  countEnds,
  openEnds,
  setAside,
} from './progress';

vi.mock('../../shared/api/endpoints', () => ({
  api: {
    session: vi.fn(),
    entries: vi.fn(),
    garmin: vi.fn(),
    calendar: vi.fn(),
    deleteEntry: vi.fn(),
    investigations: vi.fn(),
    investigation: vi.fn(),
    startInvestigation: vi.fn(),
    exploreOptions: vi.fn(),
    askQuestion: vi.fn(),
    mergeBranch: vi.fn(),
    answerInvestigation: vi.fn(),
    draftNote: vi.fn(),
    addEntry: vi.fn(),
    updateEntry: vi.fn(),
  },
}));
const mocked = vi.mocked(api);
const id = '00000000-0000-4000-8000-0000000000aa';

const makeTurn = (number: number, parent: number | null, more: Partial<Turn> = {}): Turn => ({
  id: `turn_${number}`,
  parent_id: parent === null ? null : `turn_${parent}`,
  question: `Question ${number}`,
  option: null,
  answer: `Réponse ${number}`,
  steps: [],
  options: [],
  urgent: false,
  urgent_reason: '',
  merged_id: null,
  ...more,
});
const option = (name: string): Turn['options'][number] => ({
  name,
  explanation: `${name} ?`,
  supporting: ['Après la marche'],
  against: [],
  uncertainty: 'peu de données',
  evidence: [symptom.id],
  questions: ['Faut-il un examen ?'],
});
const first = makeTurn(1, null, {
  options: [option('Tendinite'), option('Ménisque')],
  steps: [
    { kind: 'thought', text: 'Je regarde le genou', tool: '', sources: [] },
    {
      kind: 'read',
      text: '',
      tool: 'read_entry',
      sources: [{ name: 'Genou qui tire', id: symptom.id, url: null }],
    },
    {
      kind: 'search',
      text: '',
      tool: '',
      sources: [{ name: 'Le genou', id: null, url: 'https://example.org/genou' }],
    },
  ],
});
const make = (...turns: Turn[]): Investigation => ({
  id,
  name: 'Genou',
  about: 'symptom',
  date_time: '2026-01-15T12:00:00Z',
  updated_at: '2026-01-15T12:00:00Z',
  turns,
});
const open = (route: string) => renderWithProviders(<AppRoutes />, { route });
const agreed = {
  agent: 'claude' as const,
  consents: { health_storage: true, ai_analysis: true },
};

beforeEach(() => {
  vi.resetAllMocks();
  mocked.session.mockResolvedValue(makeSession(agreed));
  mocked.entries.mockImplementation((kind) =>
    Promise.resolve(
      kind === null || kind === 'symptom'
        ? { items: [symptom], total: 1 }
        : { items: [], total: 0 },
    ),
  );
  mocked.garmin.mockResolvedValue(garminOff);
  mocked.calendar.mockResolvedValue(calendarOff);
  mocked.investigations.mockResolvedValue([]);
  mocked.answerInvestigation.mockResolvedValue();
});

describe('list of discussions', () => {
  it('asks for the AI consent first', async () => {
    mocked.session.mockResolvedValue(makeSession());
    open('/agent');
    expect(await screen.findByText(/Un modèle Claude, via OpenRouter/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Nouvelle discussion' })).toBeNull();
  });

  it('says when the agent is not set up', async () => {
    mocked.session.mockResolvedValue(makeSession({ ...agreed, investigations_enabled: false }));
    open('/agent');
    expect(await screen.findByText(/n’est pas activé sur ce serveur/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Nouvelle discussion' })).toBeNull();
  });

  it('asks for an API key when there is none', async () => {
    mocked.session.mockResolvedValue(makeSession({ ...agreed, agent: 'disabled' }));
    open('/agent');
    const link = await screen.findByRole('link', { name: 'Ouvrir les paramètres de l’IA' });
    expect(link).toHaveAttribute('href', '/agent?settings=ai');
    expect(screen.queryByRole('button', { name: 'Nouvelle discussion' })).toBeNull();
  });

  it('opens a discussion', async () => {
    mocked.investigations.mockResolvedValue([
      { ...make(), question: 'Pourquoi ?', turn_count: 3, urgent: false },
    ]);
    open('/agent');
    const link = await screen.findByRole('link', { name: /Genou.*Pourquoi \?.*3 questions/ });
    expect(link).toHaveAttribute('href', `/agent/${id}`);
  });

  it('starts from a symptom with a question, then shows the reasoning as it comes', async () => {
    const asked = make(makeTurn(1, null, { answer: null }));
    mocked.startInvestigation.mockResolvedValue(asked);
    let tell: (line: ProgressLine) => void = () => {};
    let end = () => {};
    mocked.answerInvestigation.mockImplementation((_, onLine) => {
      tell = onLine;
      return new Promise((resolve) => (end = resolve));
    });
    open('/agent');
    await userEvent.click(await screen.findByRole('button', { name: 'Nouvelle discussion' }));
    await userEvent.selectOptions(await screen.findByLabelText('De quoi s’agit-il ?'), symptom.id);
    const question = screen.getByLabelText('Votre question');
    expect(question).toHaveValue('Qu’est-ce qui pourrait expliquer ce symptôme ?');
    await userEvent.clear(question);
    await userEvent.type(question, 'Pourquoi ?');
    await userEvent.click(screen.getByRole('button', { name: 'Commencer' }));
    expect(mocked.startInvestigation).toHaveBeenCalledWith(symptom.id, 'Pourquoi ?');

    expect(await screen.findByRole('list', { name: 'Discussion' })).toBeInTheDocument();
    tell({ type: 'thought', turn_id: 'turn_1', text: 'Je lis ' });
    tell({ type: 'thought', turn_id: 'turn_1', text: 'le journal' });
    expect(await screen.findByText('Je lis le journal')).toBeInTheDocument();
    expect(screen.queryByText('Réponse')).toBeNull();
    tell({ type: 'done', investigation: make(first) });
    end();
    expect(await screen.findByText('Réponse 1')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Approfondir/ })).toBeInTheDocument();
    expect(mocked.answerInvestigation).toHaveBeenCalledOnce();
  });
});

describe('new discussion', () => {
  const visit: Extract<Entry, { kind: 'appointment' }> = {
    id: 'a1',
    created_at: '2026-01-01T09:00:00Z',
    updated_at: '2026-01-01T09:00:00Z',
    kind: 'appointment',
    name: 'Dr Roux',
    date_time: '2020-01-10T09:00:00Z',
    description: '',
    condition_ids: ['c1'],
    hidden: false,
    all_day: false,
    category: 'doctor',
    source: null,
    location: '',
    calendar_url: null,
  };
  const condition: Entry = {
    id: 'c1',
    created_at: '2026-01-01T09:00:00Z',
    updated_at: '2026-01-01T09:00:00Z',
    kind: 'condition',
    name: 'Asthme',
    start_date: '2019-01-01',
    end_date: null,
    description: '',
    zone: null,
    pin: null,
  };

  it('starts from an appointment, with the condition it is linked to', async () => {
    const lists: Partial<Record<string, Entry[]>> = {
      condition: [condition],
      appointment: [
        visit,
        { ...visit, id: 'a2', name: 'IRM', date_time: '2999-01-10T09:00:00Z', condition_ids: [] },
        { ...visit, id: 'a3', name: 'Vol pour Rome', category: 'travel' },
      ],
    };
    mocked.entries.mockImplementation((kind) => {
      const items = lists[kind ?? ''] ?? [];
      return Promise.resolve({ items, total: items.length });
    });
    mocked.startInvestigation.mockResolvedValue({ ...make(first), about: 'appointment' });
    open('/agent');
    await userEvent.click(await screen.findByRole('button', { name: 'Nouvelle discussion' }));
    const subject = await screen.findByLabelText('De quoi s’agit-il ?');
    const past = within(subject).getByRole('group', { name: 'Rendez-vous passés' });
    expect(within(past).getByRole('option')).toHaveTextContent(/^Dr Roux \(.*\) · Asthme$/);
    expect(within(subject).queryByRole('option', { name: /Rome/ })).toBeNull();
    const question = screen.getByLabelText('Votre question');
    await userEvent.selectOptions(subject, 'a2');
    expect(question).toHaveValue('Comment préparer ce rendez-vous ?');
    await userEvent.selectOptions(subject, 'a1');
    expect(question).toHaveValue('Que faut-il suivre après ce rendez-vous ?');
    await userEvent.click(screen.getByRole('button', { name: 'Commencer' }));
    expect(mocked.startInvestigation).toHaveBeenCalledWith(
      'a1',
      'Que faut-il suivre après ce rendez-vous ?',
    );
  });
});

describe('discussion', () => {
  it('copies an answer or one option, with the disclaimer', async () => {
    mocked.investigation.mockResolvedValue(make(first));
    const user = userEvent.setup(); // with a clipboard
    open(`/agent/${id}`);
    await user.click(await screen.findByRole('button', { name: 'Copier la réponse' }));
    expect(await screen.findByRole('button', { name: 'Copié' })).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toMatch(/^Réponse 1\n\nInformation générée/);
    await user.click(screen.getByRole('button', { name: 'Copier l’option Tendinite' }));
    const text = await navigator.clipboard.readText();
    expect(text).toMatch(/^## Tendinite\n\nTendinite \?\n\n\*\*✅ .*\*\*\n- Après la marche/);
    expect(text).not.toContain('Ménisque');
    expect(text).toMatch(/ni un diagnostic ni un avis médical/);
    expect(text).not.toContain('❌'); // nothing against it
  });

  it('sets a branch aside and tells the others chosen', async () => {
    const [a, b, c] = ['Tendinite', 'Ménisque', 'Arthrose'].map((name, number) =>
      makeTurn(number + 2, 1, { option: name, question: '' }),
    ) as [Turn, Turn, Turn];
    const merged = makeTurn(5, 2, { question: '', merged_id: 'turn_3' });
    mocked.investigation.mockResolvedValue(make(first, a, b, c));
    mocked.mergeBranch.mockResolvedValue(make(first, a, b, c, merged));
    mocked.answerInvestigation.mockReturnValue(new Promise(() => {})); // at work
    open(`/agent/${id}`);
    const branch = (name: string) =>
      within(screen.getByRole('list', { name: `Branche : ${name}` }));
    await screen.findByRole('list', { name: '3 branches' });
    await userEvent.click(
      branch('Ménisque').getByRole('button', { name: 'Écarter cette branche' }),
    );
    const dialog = within(screen.getByRole('dialog'));
    expect(dialog.getAllByRole('checkbox')).toHaveLength(2);
    await userEvent.click(dialog.getByRole('checkbox', { name: 'Arthrose' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Écarter et prévenir' }));
    expect(mocked.mergeBranch).toHaveBeenCalledWith(id, 'turn_3', ['turn_2']);

    expect(await screen.findByText('N’est plus pertinent : Ménisque')).toBeInTheDocument();
    expect(mocked.answerInvestigation).toHaveBeenCalledOnce();
    expect(branch('Ménisque').getByText('Écartée')).toBeInTheDocument();
    expect(document.querySelectorAll('[data-merge-line="turn_3"]')).toHaveLength(1);
    expect(branch('Ménisque').getByText('Réponse 3')).toBeInTheDocument(); // still readable
    expect(branch('Ménisque').queryByLabelText('Votre question')).toBeNull();
    expect(branch('Arthrose').getByLabelText('Votre question')).toBeInTheDocument();
  });

  it('shows what was read, and the reasoning on request', async () => {
    mocked.investigation.mockResolvedValue(make(first));
    open(`/agent/${id}`);
    const page = await screen.findAllByRole('link', { name: 'Le genou' });
    expect(page[0]).toHaveAttribute('href', 'https://example.org/genou');
    expect(page[0]).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.getByText('Voir les 3 étapes')).toBeInTheDocument();
    expect(screen.getByText('Je regarde le genou')).toBeInTheDocument();
    expect(screen.getByText(/ni un diagnostic ni un avis médical/)).toBeInTheDocument();
    const [entry] = await screen.findAllByRole('button', { name: 'Genou qui tire' });
    await userEvent.click(entry!);
    expect(await screen.findByRole('dialog')).toHaveTextContent('Gêne après une marche');
  });

  it('opens a branch for each option chosen', async () => {
    mocked.investigation.mockResolvedValue(make(first));
    const branches = ['Tendinite', 'Ménisque'].map((name, number) =>
      makeTurn(number + 2, 1, { option: name, question: '' }),
    );
    mocked.exploreOptions.mockResolvedValue(make(first, ...branches));
    mocked.answerInvestigation.mockReturnValue(new Promise(() => {})); // at work
    open(`/agent/${id}`);
    await userEvent.click(await screen.findByRole('checkbox', { name: '1. Tendinite' }));
    await userEvent.click(screen.getByRole('checkbox', { name: '2. Ménisque' }));
    await userEvent.click(screen.getByRole('button', { name: 'Approfondir 2 options' }));
    expect(mocked.exploreOptions).toHaveBeenCalledWith(id, 'turn_1', [0, 1]);

    const fork = await screen.findByRole('list', { name: '2 branches' });
    const meniscus = within(fork).getByRole('list', { name: 'Branche : Ménisque' });
    expect(within(meniscus).getByText('Réponse 3')).toBeInTheDocument();
    expect(within(meniscus).queryByText('Réponse 2')).toBeNull();
    expect(screen.getByRole('checkbox', { name: /1. Tendinite/ })).toBeDisabled();
    expect(screen.queryByRole('button', { name: /Approfondir/ })).toBeNull();
  });

  it('asks in a branch, or from an earlier answer', async () => {
    mocked.investigation.mockResolvedValue(make(first, makeTurn(2, 1)));
    mocked.askQuestion.mockResolvedValue(make(first, makeTurn(2, 1)));
    open(`/agent/${id}`);
    await userEvent.type(await screen.findByLabelText('Votre question'), 'Et le sport ?');
    await userEvent.click(screen.getByRole('button', { name: 'Demander' }));
    expect(mocked.askQuestion).toHaveBeenLastCalledWith(id, 'turn_2', 'Et le sport ?');
    const from = await screen.findByRole('button', { name: 'Poser une question d’ici' });
    await waitFor(() => expect(from).toBeEnabled());
    await userEvent.click(from);
    await userEvent.type(screen.getAllByLabelText('Votre question')[0]!, 'Autre ?');
    await userEvent.click(screen.getAllByRole('button', { name: 'Demander' })[0]!);
    expect(mocked.askQuestion).toHaveBeenLastCalledWith(id, 'turn_1', 'Autre ?');
  });

  it('explains a failure and offers to try again', async () => {
    mocked.investigation.mockResolvedValue(make(makeTurn(1, null, { answer: null })));
    mocked.answerInvestigation.mockImplementation((_, onLine) => {
      onLine({ type: 'error', code: 'agent_busy' });
      return Promise.resolve();
    });
    open(`/agent/${id}`);
    await userEvent.click(await screen.findByRole('button', { name: 'Obtenir la réponse' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('très sollicité');
    expect(screen.getByRole('button', { name: 'Obtenir la réponse' })).toBeEnabled();
  });

  it('puts what is urgent first', async () => {
    const urgent = makeTurn(1, null, { urgent: true, urgent_reason: 'Douleur forte' });
    mocked.investigation.mockResolvedValue(make(urgent));
    open(`/agent/${id}`);
    expect(await screen.findByRole('alert')).toHaveTextContent(/Douleur forte.*15 ou le 112/);
  });

  it('is deleted after a confirmation', async () => {
    mocked.investigation.mockResolvedValue(make(first));
    mocked.deleteEntry.mockResolvedValue();
    open(`/agent/${id}`);
    await userEvent.click(await screen.findByRole('button', { name: 'Supprimer la discussion' }));
    expect(mocked.deleteEntry).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Supprimer' }));
    expect(mocked.deleteEntry).toHaveBeenCalledWith(id);
    expect(await screen.findByText('Aucune discussion pour le moment.')).toBeInTheDocument();
  });

  it('says when it does not exist', async () => {
    mocked.investigation.mockRejectedValue(new ApiError(404, 'not_found'));
    open(`/agent/${id}`);
    expect(await screen.findByText('Cette discussion n’existe plus.')).toBeInTheDocument();
  });
});

describe('progress', () => {
  it('keeps the branches apart, and an answer null until it is whole', () => {
    const start = make(makeTurn(1, null), makeTurn(2, 1, { answer: null }));
    const written = applyLine(start, { type: 'text', turn_id: 'turn_2', text: 'A' });
    expect(written.turns[0]).toBe(start.turns[0]);
    expect(written.turns[1]).toMatchObject({ answer: null, writing: 'A' });
  });

  it('knows which branches can be merged, and into which', () => {
    const turns = [
      makeTurn(1, null),
      makeTurn(2, 1),
      makeTurn(3, 1),
      makeTurn(4, 2),
      makeTurn(5, 1, { answer: null }),
    ];
    const ids = (found: Turn[]) => found.map((turn) => turn.id);
    expect(ids(turns.filter((turn) => canMerge(turns, turn)))).toEqual(['turn_2', 'turn_3']);
    expect(ids(openEnds(turns, 'turn_3'))).toEqual(['turn_4']);
    expect(branchStart(turns, turns[3]!).id).toBe('turn_2');
    const merged = [...turns, makeTurn(6, 3, { merged_id: 'turn_2' })];
    expect([...setAside(merged)]).toEqual(['turn_2', 'turn_4']);
    expect(merged.some((turn) => canMerge(merged, turn))).toBe(false);
  });

  it('counts the ends of the branches', () => {
    const turns = [
      makeTurn(1, null),
      makeTurn(2, 1),
      makeTurn(3, 1),
      makeTurn(4, 3),
      makeTurn(5, 3),
    ];
    expect(countEnds(turns, 'turn_1')).toBe(3);
  });
});

describe('note of a branch', () => {
  const draft = {
    name: 'Genou : résumé',
    description: 'Ce qui ressort.',
    date_time: '2026-01-15T12:00:00Z',
    condition_ids: [],
    symptom_ids: [symptom.id],
    appointment_ids: [],
    document_ids: [],
    activity_ids: [],
    medication_ids: [],
    food_supplement_ids: [],
    investigation_ids: [id],
    turn_id: 'turn_1',
    note_id: null,
  };
  const note: Extract<Entry, { kind: 'note' }> = {
    ...draft,
    id: 'n1',
    kind: 'note',
    created_at: '2026-01-15T12:00:00Z',
    updated_at: '2026-01-15T12:00:00Z',
    zone: null,
    pin: null,
    analysis_ids: [],
  };
  const withNote = () =>
    mocked.entries.mockImplementation((kind) => {
      const items: Entry[] = kind === null ? [symptom, note] : [];
      return Promise.resolve({ items, total: items.length });
    });

  it('is one per branch: the turns between two forks', () => {
    const turns = [makeTurn(1, null), makeTurn(2, 1), makeTurn(3, 1), makeTurn(4, 2)];
    expect([...branchOf(turns, 'turn_4')].sort()).toEqual(['turn_2', 'turn_4']);
    expect([...branchOf(turns, 'turn_1')]).toEqual(['turn_1']);
  });

  it('is corrected by the user before it is saved', async () => {
    mocked.investigation.mockResolvedValue(make(first));
    mocked.draftNote.mockResolvedValue(draft);
    open(`/agent/${id}`);
    await userEvent.click(
      await screen.findByRole('button', { name: 'Résumer cette branche en note' }),
    );
    expect(mocked.draftNote).toHaveBeenCalledWith(id, 'turn_1');
    const dialog = await screen.findByRole('dialog', { name: 'Vérifiez la note' });
    expect(mocked.addEntry).not.toHaveBeenCalled();
    const text = within(dialog).getByLabelText('Description (facultatif)');
    expect(text).toHaveValue('Ce qui ressort.');
    await userEvent.type(text, ' Relu.');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Enregistrer' }));
    await waitFor(() => expect(mocked.addEntry).toHaveBeenCalledOnce());
    expect(mocked.addEntry.mock.calls[0]![0]).toMatchObject({
      kind: 'note',
      name: 'Genou : résumé',
      description: 'Ce qui ressort. Relu.',
      symptom_ids: [symptom.id],
      investigation_ids: [id],
      turn_id: 'turn_1',
    });
  });

  it('shows in the discussion once created', async () => {
    mocked.investigation.mockResolvedValue(make(first));
    withNote();
    open(`/agent/${id}`);
    expect(await screen.findByRole('button', { name: 'Genou : résumé' })).toBeInTheDocument();
    expect(screen.getByText(/Note créée le/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Résumer cette branche/ })).toBeNull();
  });

  it('is updated when the branch goes on', async () => {
    mocked.investigation.mockResolvedValue(make(first, makeTurn(2, 1)));
    mocked.draftNote.mockResolvedValue({ ...draft, turn_id: 'turn_2', note_id: note.id });
    withNote();
    open(`/agent/${id}`);
    await screen.findByRole('button', { name: 'Genou : résumé' });
    await userEvent.click(
      screen.getByRole('button', { name: 'Mettre à jour la note avec la suite' }),
    );
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Enregistrer' }));
    await waitFor(() => expect(mocked.updateEntry).toHaveBeenCalledOnce());
    expect(mocked.updateEntry.mock.calls[0]).toMatchObject([note.id, { turn_id: 'turn_2' }]);
    expect(mocked.addEntry).not.toHaveBeenCalled();
  });
});
