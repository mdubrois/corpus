import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { dicomFile } from '../../../tests/dicom';
import { document as scan, importedAppointment, makeSession } from '../../../tests/fixtures';
import { renderWithProviders } from '../../../tests/render';
import { ApiError } from '../../shared/api/client';
import type { AnswerLine } from '../../shared/api/types';
import { api } from '../../shared/api/endpoints';
import EntryRow from '../timeline/EntryRow';
import { detect, openReader } from './anonymize/detect';
import { openSource, type Source } from './anonymize/source';
import DocumentsPage from './DocumentsPage';
import { openSeries } from './imaging/source';
import TextLayer from './TextLayer';

vi.mock('../../shared/api/endpoints', () => ({
  api: {
    session: vi.fn(),
    entries: vi.fn(),
    startDocument: vi.fn(),
    putDocumentPart: vi.fn(),
    finishDocument: vi.fn(),
    deleteDocument: vi.fn(),
    updateDocument: vi.fn(),
    documentPart: vi.fn(),
    readDocument: vi.fn(),
    searchEntries: vi.fn(),
    searchDocuments: vi.fn(),
    answerFromDocuments: vi.fn(),
  },
}));
// jsdom draws nothing and has no WebAssembly text recognition.
vi.mock('./anonymize/detect', () => ({ detect: vi.fn(), openReader: vi.fn() }));
vi.mock('./anonymize/source', async (original) => ({
  ...(await original<typeof import('./anonymize/source')>()),
  openSource: vi.fn(),
}));

vi.mock('./imaging/source', () => ({ openSeries: vi.fn() }));

const mocked = vi.mocked(api);
const found = { x: 0.1, y: 0.1, width: 0.2, height: 0.05 };
const source = {
  kind: 'image',
  mimeType: 'image/png',
  pageCount: 1,
  page: vi.fn(),
  anonymize: vi.fn(),
  close: vi.fn(),
} satisfies Source;

beforeEach(() => {
  vi.resetAllMocks();
  mocked.session.mockResolvedValue(makeSession());
  mocked.entries.mockImplementation((kind) => {
    const items = kind === 'document' ? [scan] : [importedAppointment];
    return Promise.resolve({ items, total: 1 });
  });
  mocked.startDocument.mockResolvedValue(scan);
  mocked.finishDocument.mockResolvedValue(scan);
  mocked.deleteDocument.mockResolvedValue(undefined);
  mocked.readDocument.mockResolvedValue({ ...scan, text_read: true });
  mocked.searchEntries.mockResolvedValue({ items: [], total: 0 });
  mocked.searchDocuments.mockResolvedValue({ items: [] });
  source.page.mockImplementation(() => Promise.resolve(document.createElement('canvas')));
  source.anonymize.mockResolvedValue([new Blob(['clean'])]);
  vi.mocked(openSource).mockResolvedValue(source);
  vi.mocked(openSeries).mockReturnValue(source);
  vi.mocked(detect).mockResolvedValue([[found]]);
});

async function choose() {
  await userEvent.click(await screen.findByRole('button', { name: 'Ajouter des documents' }));
  const file = new File(['original'], 'marie-irm.png', { type: 'image/png' });
  await userEvent.upload(await screen.findByLabelText('Choisir des fichiers'), file);
  await userEvent.click(screen.getByRole('button', { name: 'Anonymiser' }));
}

describe('adding a document', () => {
  it('saves the checked and anonymised content, linked to the appointment', async () => {
    renderWithProviders(<EntryRow entry={importedAppointment} />);
    await userEvent.click(screen.getByRole('button', { name: 'RDV Martin' }));
    await choose();

    const name = await screen.findByLabelText('Nom');
    expect(name).toHaveValue('irm'); // "marie-irm.png", without the name of the patient
    expect(vi.mocked(detect).mock.calls[0]![1]).toMatchObject({ name: 'Marie' });
    expect(screen.getByRole('button', { name: /^Cadre 1/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter un cadre' }));
    await userEvent.clear(name);
    await userEvent.type(name, 'IRM');

    const save = screen.getByRole('button', { name: 'Enregistrer' });
    expect(save).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/J’ai vérifié chaque page/));
    await userEvent.click(save);

    await waitFor(() => expect(mocked.finishDocument).toHaveBeenCalled());
    const [boxesOf] = source.anonymize.mock.calls[0]! as Parameters<Source['anonymize']>;
    expect(boxesOf(0)).toHaveLength(2);
    expect(mocked.startDocument).toHaveBeenCalledWith({
      name: 'IRM',
      description: '',
      mime_type: 'image/png',
      sizes: [5],
      has_text: true,
      appointment_ids: [importedAppointment.id],
      condition_ids: [],
    });
    expect(await mocked.putDocumentPart.mock.calls[0]![2].text()).toBe('clean');
  });

  it('narrows the appointments to link by name, without sending the form', async () => {
    renderWithProviders(<DocumentsPage />);
    await choose();
    await userEvent.type(
      await screen.findByLabelText('Filtrer les rendez-vous par nom'),
      'dentiste{Enter}',
    );
    expect(await screen.findByText('Aucun résultat.')).toBeInTheDocument();
    expect(mocked.searchEntries).toHaveBeenCalledWith(
      expect.objectContaining({ kind: 'appointment', name: 'dentiste' }),
    );
    expect(mocked.startDocument).not.toHaveBeenCalled();
  });

  it('can still be done by hand when detection fails, box by box', async () => {
    vi.mocked(detect).mockRejectedValue(new Error('no worker'));
    renderWithProviders(<DocumentsPage />);
    await choose();
    expect(await screen.findByText(/détection automatique n’a pas fonctionné/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter un cadre' }));
    screen.getByRole('button', { name: /^Cadre 1/ }).focus();
    await userEvent.keyboard('{ArrowRight}');
    await userEvent.keyboard('{Delete}');
    expect(screen.queryByRole('button', { name: /^Cadre 1/ })).toBeNull();
  });

  it('explains a file that cannot be opened, and sends nothing', async () => {
    vi.mocked(openSource).mockRejectedValue(new ApiError(0, 'unreadable_file'));
    renderWithProviders(<DocumentsPage />);
    await choose();
    expect(await screen.findByRole('alert')).toHaveTextContent('ne peut pas être ouvert');
    await userEvent.click(screen.getByRole('button', { name: 'Passer ce fichier' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(mocked.startDocument).not.toHaveBeenCalled();
  });

  it('is not offered without a storage', async () => {
    mocked.session.mockResolvedValue(makeSession({ documents_enabled: false }));
    renderWithProviders(<DocumentsPage />);
    expect(await screen.findByText(/n’est pas configurée/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Ajouter des documents' })).toBeNull();
  });
});

describe('importing a disc', () => {
  const insert = async (...files: File[]) => {
    renderWithProviders(<DocumentsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Importer un CD d’imagerie' }));
    await userEvent.upload(await screen.findByLabelText('Choisir le disque'), files);
  };

  it('saves the series that are kept, without sending them to the AI', async () => {
    mocked.session.mockResolvedValue(
      makeSession({ agent: 'claude', consents: { health_storage: true, ai_analysis: true } }),
    );
    await insert(
      dicomFile('I1', { '0008103e': 'T1 LEFÈVRE' }),
      dicomFile('I2', { '0020000e': 'series-2', '0008103e': 'T2' }),
      new File(['viewer'], 'RUN.EXE'),
    );
    await userEvent.click(await screen.findByRole('checkbox', { name: /IRM · Genou · T2/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Anonymiser' }));

    // Named after the disc, without the name of the patient, which is searched for.
    expect(await screen.findByLabelText('Nom')).toHaveValue('IRM · Genou · T1');
    expect(vi.mocked(detect).mock.calls[0]![1]).toMatchObject({
      name: 'Marie LEFÈVRE MARIE',
      birthDate: '1985-03-07',
    });
    await userEvent.click(screen.getByLabelText(/J’ai vérifié chaque page/));
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(mocked.startDocument).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        name: 'IRM · Genou · T1',
        description: 'Examen du 12 mars 2024',
        has_text: false,
      }),
    );
    expect(mocked.readDocument).not.toHaveBeenCalled();
  });

  it('says when there is nothing to read on it', async () => {
    await insert(new File(['viewer'], 'RUN.EXE'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Aucune image médicale lisible');
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(screen.getByLabelText('Choisir le disque')).toBeInTheDocument();
  });
});

describe('a saved document', () => {
  it('is listed with its appointment', async () => {
    renderWithProviders(<EntryRow entry={importedAppointment} />);
    await userEvent.click(screen.getByRole('button', { name: 'RDV Martin' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(await dialog.findByRole('button', { name: /IRM du genou/ })).toBeInTheDocument();
  });

  it('can be found with the filters', async () => {
    const report = {
      ...scan,
      id: '00000000-0000-4000-8000-000000000005',
      name: 'Compte rendu',
      mime_type: 'application/pdf' as const,
      appointment_ids: [],
    };
    mocked.entries.mockImplementation((kind) => {
      const items =
        kind === 'document' ? [scan, report] : kind === 'appointment' ? [importedAppointment] : [];
      return Promise.resolve({ items, total: items.length });
    });
    renderWithProviders(<DocumentsPage />);
    const listed = () => screen.getAllByRole('listitem').map((item) => item.textContent);
    expect(await screen.findByText('Compte rendu')).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText('Type de fichier'), 'PDF');
    expect(listed()).toEqual([expect.stringContaining('Compte rendu')]);
    const appointment = await screen.findByLabelText('Lié à un rendez-vous');
    await userEvent.selectOptions(appointment, importedAppointment.id);
    expect(screen.getByText('Aucun document ne correspond à ces filtres.')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Type de fichier'), '');
    expect(listed()).toEqual([expect.stringContaining('IRM du genou')]);
    // No document is linked to a condition: there is nothing to choose.
    expect(screen.queryByLabelText('Liées à une maladie')).toBeNull();
  });

  it('can be renamed and deleted', async () => {
    mocked.updateDocument.mockResolvedValue(scan);
    renderWithProviders(<DocumentsPage />);
    expect(await screen.findByText('Séquence d’images · 2 images · 1,9 Mo')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /^Modifier/ }));
    const name = await screen.findByLabelText('Nom');
    await userEvent.clear(name);
    await userEvent.type(name, 'Genou droit');
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.updateDocument).toHaveBeenCalledWith(scan.id, {
      name: 'Genou droit',
      description: '',
      appointment_ids: scan.appointment_ids,
      condition_ids: [],
    });
    await userEvent.click(screen.getByRole('button', { name: /^Supprimer/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Supprimer' }));
    await waitFor(() => expect(mocked.deleteDocument).toHaveBeenCalledWith(scan.id));
  });
});

describe('the content of documents', () => {
  const agreed = makeSession({
    agent: 'claude',
    consents: { health_storage: true, ai_analysis: true },
  });

  it('is read once a document is saved', async () => {
    mocked.session.mockResolvedValue(agreed);
    renderWithProviders(<DocumentsPage />);
    await choose();
    await userEvent.click(await screen.findByLabelText(/J’ai vérifié chaque page/));
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    await waitFor(() => expect(mocked.readDocument).toHaveBeenCalledWith(scan.id));
  });

  it('can be read for the documents saved before', async () => {
    mocked.session.mockResolvedValue(agreed);
    renderWithProviders(<DocumentsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Lire leur texte avec l’IA' }));
    await waitFor(() => expect(mocked.readDocument).toHaveBeenCalledWith(scan.id));
  });

  it('is not sent to the AI without consent', async () => {
    renderWithProviders(<DocumentsPage />);
    await choose();
    await userEvent.click(await screen.findByLabelText(/J’ai vérifié chaque page/));
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    await waitFor(() => expect(mocked.finishDocument).toHaveBeenCalled());
    expect(mocked.readDocument).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: 'Lire leur texte avec l’IA' })).toBeNull();
  });

  it('cannot be searched until the AI is agreed to, and the page says so', async () => {
    mocked.session.mockResolvedValue(makeSession({ agent: 'claude' }));
    renderWithProviders(<DocumentsPage />);
    expect(await screen.findByText(/ne peut pas encore être recherché/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'J’accepte' })).toBeInTheDocument();
  });

  it('is searched by the server while typing, without the AI', async () => {
    mocked.searchDocuments.mockResolvedValue({
      items: [{ document_id: scan.id, passage: 'Fissure du ménisque interne', positions: [0] }],
    });
    renderWithProviders(<DocumentsPage />);
    const search = await screen.findByLabelText(/Rechercher par nom ou contenu/);
    await userEvent.type(search, 'ménisque');
    expect(await screen.findByText('Fissure du ménisque interne')).toBeInTheDocument();
    expect(mocked.searchDocuments).toHaveBeenCalledWith({
      query: 'ménisque',
      ai: false,
      document_ids: null,
    });
  });

  it('shows the documents, then the answer, when the AI button is on', async () => {
    mocked.session.mockResolvedValue(agreed);
    mocked.searchDocuments.mockResolvedValue({
      items: [{ document_id: scan.id, passage: null, positions: [0] }],
    });
    let send: (line: AnswerLine) => void = () => {};
    let end: () => void = () => {};
    mocked.answerFromDocuments.mockImplementation((_, onLine) => {
      send = (line) => act(() => onLine(line));
      return new Promise((resolve) => (end = resolve));
    });
    renderWithProviders(<DocumentsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'IA' }));
    await userEvent.type(screen.getByLabelText(/Rechercher par nom/), 'mon genou ?');
    expect(mocked.searchDocuments).not.toHaveBeenCalled(); // only on Enter
    await userEvent.keyboard('{Enter}');
    expect(await screen.findByText('Préparation de la réponse…')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'IRM du genou' })).toBeInTheDocument();
    expect(mocked.answerFromDocuments).toHaveBeenCalledWith(
      { query: 'mon genou ?', sources: [{ document_id: scan.id, positions: [0] }] },
      expect.any(Function),
      expect.any(AbortSignal),
    );
    send({ type: 'start', documents: 1 });
    expect(await screen.findByText('Lecture de 1 document…')).toBeInTheDocument();
    send({ type: 'text', text: '## Genou\n\n- Une **fiss' });
    expect(await screen.findByRole('heading', { name: 'Genou' })).toBeInTheDocument();
    expect(screen.getByText('Rédaction de la réponse…')).toBeInTheDocument();
    expect(screen.getByText(/ni un diagnostic/)).toBeInTheDocument();
    send({ type: 'text', text: 'ure** est décrite.' });
    send({ type: 'done', source_ids: [scan.id], urgent: false });
    end();
    const from = await screen.findByText(/D’après :/);
    const source = within(from).getByRole('link', { name: 'IRM du genou' });
    expect(source).toHaveAttribute('href', `/documents/${scan.id}`);
    const user = userEvent.setup(); // with a clipboard
    await user.click(screen.getByRole('button', { name: 'Copier' }));
    expect(await screen.findByRole('button', { name: 'Copié' })).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toMatch(
      /^## Genou\n\n- Une \*\*fissure\*\* est décrite\.\n\nRédigé par une IA/,
    );
    await userEvent.click(source);
    expect(await screen.findByRole('dialog', { name: scan.name })).toBeInTheDocument();
    expect(screen.getByText('fissure').tagName).toBe('STRONG');
    await waitFor(() => expect(screen.queryByText('Rédaction de la réponse…')).toBeNull());
  });

  it('lists only the documents the AI took its answer from', async () => {
    mocked.session.mockResolvedValue(agreed);
    const other = { ...scan, id: 'other', name: 'Facture' };
    mocked.entries.mockResolvedValue({ items: [scan, other], total: 2 });
    mocked.searchDocuments.mockResolvedValue({
      items: [scan, other].map(({ id }) => ({ document_id: id, passage: null, positions: [0] })),
    });
    mocked.answerFromDocuments.mockImplementation(async (_, onLine) => {
      onLine({ type: 'start', documents: 2 });
      onLine({ type: 'text', text: 'Une fissure.' });
      onLine({ type: 'done', source_ids: [scan.id], urgent: false });
    });
    renderWithProviders(<DocumentsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'IA' }));
    await userEvent.type(screen.getByLabelText(/Rechercher par nom/), 'genou{Enter}');
    expect(await screen.findByText('Une fissure.')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'IRM du genou' })).toHaveLength(2);
    expect(screen.queryByRole('link', { name: 'Facture' })).toBeNull();
  });

  it('drops an answer that could not be finished, but not its warning', async () => {
    mocked.session.mockResolvedValue(agreed);
    mocked.searchDocuments.mockResolvedValue({
      items: [{ document_id: scan.id, passage: null, positions: [0] }],
    });
    mocked.answerFromDocuments.mockImplementation(async (_, onLine) => {
      onLine({ type: 'start', documents: 1 });
      onLine({ type: 'urgent' });
      onLine({ type: 'text', text: 'Début coupé' });
      onLine({ type: 'error', code: 'agent_unavailable' });
    });
    renderWithProviders(<DocumentsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'IA' }));
    await userEvent.type(screen.getByLabelText(/Rechercher par nom/), 'genou{Enter}');
    expect(await screen.findByText(/n’a pas pu être rédigée/)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('avis médical rapide');
    expect(screen.queryByText('Début coupé')).toBeNull();
  });

  it('asks for the consent when the AI button is used without it', async () => {
    mocked.session.mockResolvedValue(makeSession({ agent: 'claude' }));
    mocked.entries.mockResolvedValue({ items: [{ ...scan, text_read: true }], total: 1 });
    renderWithProviders(<DocumentsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'IA' }));
    expect(screen.getByRole('button', { name: 'J’accepte' })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Rechercher par nom/), 'genou{Enter}');
    await waitFor(() => expect(mocked.searchDocuments).toHaveBeenCalled());
    expect(mocked.searchDocuments).not.toHaveBeenCalledWith(expect.objectContaining({ ai: true }));
  });
});

describe('the text of a PDF page', () => {
  it('is laid over its picture, word by word, and the reader is stopped', async () => {
    const box = { x: 0.1, y: 0.2, width: 0.3, height: 0.02 };
    const reader = {
      read: vi.fn().mockResolvedValue([[{ text: 'Ménisque', box }]]),
      close: vi.fn(),
    };
    vi.mocked(openReader).mockResolvedValue(reader);
    const { unmount } = renderWithProviders(<TextLayer source={source} page={0} />);
    const word = await screen.findByText('Ménisque');
    expect(word).toHaveStyle({ left: '10%', top: '20%' });
    unmount();
    await waitFor(() => expect(reader.close).toHaveBeenCalled());
  });

  it('says when it cannot be read', async () => {
    vi.mocked(openReader).mockRejectedValue(new Error('no WebAssembly'));
    renderWithProviders(<TextLayer source={source} page={0} />);
    expect(await screen.findByText(/ne peut pas être sélectionné/)).toBeInTheDocument();
  });
});

describe('opening a document', () => {
  it('previews on a click, and leaves Ctrl and Cmd to the browser', async () => {
    renderWithProviders(<EntryRow entry={scan} />);
    const link = screen.getByRole('link', { name: scan.name });
    expect(link).toHaveAttribute('href', `/documents/${scan.id}`);

    expect(fireEvent.click(link, { metaKey: true })).toBe(true); // not prevented
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await userEvent.click(link);
    expect(await screen.findByRole('dialog', { name: scan.name })).toBeInTheDocument();
  });

  it('opens a tab on the Ctrl+click of a Mac', () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null);
    renderWithProviders(<EntryRow entry={scan} />);
    fireEvent.contextMenu(screen.getByRole('link', { name: scan.name }), { ctrlKey: true });
    expect(open).toHaveBeenCalledWith(`/documents/${scan.id}`, '_blank', 'noopener');
    open.mockRestore();
  });
});
