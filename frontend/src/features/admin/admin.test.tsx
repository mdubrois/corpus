import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { makeSession } from '../../../tests/fixtures';
import { renderWithProviders } from '../../../tests/render';
import { AppRoutes } from '../../App';
import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type { User } from '../../shared/api/types';
import { saveFile } from '../../shared/saveFile';

vi.mock('../../shared/saveFile', () => ({ saveFile: vi.fn() }));
vi.mock('../../shared/api/endpoints', () => ({
  pictureUrl: '/picture',
  googleSignInUrl: (next: string) => `/google?next=${next}`,
  api: {
    authConfig: vi.fn(),
    session: vi.fn(),
    users: vi.fn(),
    searchUserEvents: vi.fn(),
    exportUserEvents: vi.fn(),
    deleteUser: vi.fn(),
    metrics: vi.fn(),
    garmin: vi.fn(),
    oura: vi.fn(),
    withings: vi.fn(),
    calendar: vi.fn(),
  },
}));
const mocked = vi.mocked(api);
const open = (route: string) => renderWithProviders(<AppRoutes />, { route });

const marie: User = {
  id: '00000000-0000-4000-8000-000000000001',
  name: 'Marie',
  email: 'marie@example.com',
  is_admin: true,
  is_self: true,
  created_at: '2026-01-15T12:00:00Z',
  last_sign_in_at: '2026-02-01T12:00:00Z',
  document_count: 0,
  documents: 0,
  storage: 2048,
};
const paul: User = {
  ...marie,
  id: '00000000-0000-4000-8000-000000000002',
  name: 'Paul',
  email: 'paul@example.com',
  is_admin: false,
  is_self: false,
  last_sign_in_at: null,
  document_count: 3,
  documents: 5 * 1024 ** 2,
  storage: 6 * 1024 ** 2,
};

beforeEach(() => {
  vi.resetAllMocks();
  // An admin needs no consent of their own to manage the site.
  mocked.session.mockResolvedValue(
    makeSession({ is_admin: true, consents: { health_storage: false, ai_analysis: false } }),
  );
  mocked.authConfig.mockResolvedValue({ google_enabled: true, dev_login_enabled: false });
  mocked.users.mockResolvedValue({ items: [marie, paul], total: 2 });
  mocked.metrics.mockResolvedValue([]);
});

it.each([
  ['/admin', 'Utilisateurs'],
  ['/admin?tab=users', 'Utilisateurs'],
  ['/admin?tab=security-events', 'Événements de sécurité'],
  ['/admin?tab=other', 'Utilisateurs'],
])('opens the tab of %s', async (address, name) => {
  mocked.searchUserEvents.mockResolvedValue({ items: [], total: 0 });
  open(address);
  expect(await screen.findByRole('tab', { name, selected: true })).toBeInTheDocument();
});

it('shows each account with its totals and dates', async () => {
  open('/admin');
  expect(await screen.findByRole('heading', { level: 1, name: 'Admin' })).toBeInTheDocument();
  const row = within(await screen.findByRole('row', { name: /Paul/ }));
  expect(row.getByText('paul@example.com')).toBeInTheDocument();
  expect(row.getByText(/^6\sMo$/)).toBeInTheDocument();
  expect(row.getByText(/5\sMo/).closest('td')).toHaveTextContent(/^3 \(5\sMo\)$/);
  expect(row.getByText(/15 janv\. 2026/)).toBeInTheDocument();
  expect(row.getByText('Inconnue')).toBeInTheDocument();
  expect(screen.getByText('2 comptes')).toBeInTheDocument();
  const own = within(screen.getByRole('row', { name: /Marie/ }));
  expect(own.getByText('Vous')).toBeInTheDocument();
  expect(own.queryByRole('button', { name: /Supprimer/ })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Ajouter une entrée' })).toBeNull();
});

it('deletes an account only once confirmed', async () => {
  mocked.deleteUser.mockResolvedValue(undefined);
  open('/admin');
  const button = { name: 'Supprimer le compte de Paul' };
  await userEvent.click(await screen.findByRole('button', button));
  await userEvent.click(screen.getByRole('button', { name: 'Annuler' }));
  expect(mocked.deleteUser).not.toHaveBeenCalled();

  await userEvent.click(screen.getByRole('button', button));
  const dialog = within(screen.getByRole('dialog', { name: 'Supprimer le compte de Paul ?' }));
  expect(dialog.getByText('paul@example.com')).toBeInTheDocument();
  mocked.users.mockResolvedValue({ items: [marie], total: 1 });
  await userEvent.click(dialog.getByRole('button', { name: 'Supprimer définitivement' }));
  expect(mocked.deleteUser.mock.calls[0]?.[0]).toBe(paul.id);
  expect(await screen.findByText('Le compte de Paul a été supprimé.')).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByText('paul@example.com')).toBeNull());
  expect(screen.queryByRole('dialog')).toBeNull();
});

it('offers to sign in again when the sign-in is too old', async () => {
  mocked.deleteUser.mockRejectedValue(new ApiError(403, 'recent_sign_in_required'));
  open('/admin');
  await userEvent.click(await screen.findByRole('button', { name: /compte de Paul/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Supprimer définitivement' }));
  const link = await screen.findByRole('link', { name: 'Se reconnecter' });
  expect(link).toHaveAttribute('href', '/google?next=/admin');
});

it('loads the next page on demand', async () => {
  mocked.users
    .mockResolvedValueOnce({ items: [marie], total: 2 })
    .mockResolvedValueOnce({ items: [paul], total: 2 });
  open('/admin');
  await userEvent.click(await screen.findByRole('button', { name: 'Afficher plus' }));
  expect(await screen.findByText('paul@example.com')).toBeInTheDocument();
  expect(mocked.users.mock.calls).toEqual([
    [20, 0],
    [20, 1],
  ]);
  expect(screen.queryByRole('button', { name: 'Afficher plus' })).toBeNull();
});

describe('events', () => {
  const event = {
    id: '00000000-0000-4000-8000-000000000009',
    kind: 'sign_in' as const,
    at: '2026-01-15T12:00:00Z',
    ip: '203.0.113.7',
    device: 'Firefox, Windows',
    user: { id: paul.id, name: paul.name, email: paul.email },
  };
  const gone = {
    ...event,
    id: '00000000-0000-4000-8000-000000000010',
    kind: 'account_deleted' as const,
    ip: null,
    device: null,
    user: null,
  };
  const filter = { name: '', kind: null, start: null, end: null };
  const order = { sort: 'date', descending: true, kind_order: [] };
  const everything = { ...filter, ...order, limit: 20, offset: 0 };
  const list = () => screen.findByRole('table', { name: 'Événements des comptes' });
  const search = () => screen.getByRole('searchbox', { name: 'Rechercher par nom ou e-mail' });
  beforeEach(() => {
    mocked.searchUserEvents.mockResolvedValue({ items: [event, gone], total: 2 });
  });

  it('have a tab, opened by its address or the keyboard', async () => {
    open('/admin?tab=security-events');
    const table = within(await list());
    expect(table.getAllByRole('columnheader').map((cell) => cell.textContent)).toEqual([
      'Événement',
      'Utilisateur',
      'Machine',
      'Date',
    ]);
    const [, first, second] = table.getAllByRole('row');
    expect(first).toHaveTextContent('paul@example.com');
    expect(first).toHaveTextContent('Firefox, Windows · 203.0.113.7');
    // A deletion has no device: not "unknown", there is none on purpose.
    expect(second).toHaveTextContent('Compte supprimé');
    expect(second).not.toHaveTextContent('Appareil inconnu');
    expect(mocked.users).not.toHaveBeenCalled();

    screen.getByRole('tab', { name: 'Événements de sécurité', selected: true }).focus();
    await userEvent.keyboard('{ArrowLeft}');
    expect(screen.getByRole('tab', { name: 'Utilisateurs', selected: true })).toHaveFocus();
    expect(await screen.findByText('2 comptes')).toBeInTheDocument();
  });

  it('are filtered by user, event and date', async () => {
    open('/admin?tab=security-events');
    await list();
    expect(mocked.searchUserEvents).toHaveBeenLastCalledWith(everything);
    await userEvent.type(search(), 'paul');
    await userEvent.selectOptions(screen.getByLabelText('Événement'), 'Connexion');
    await userEvent.selectOptions(screen.getByLabelText('Période'), 'Choisir les dates');
    mocked.searchUserEvents.mockResolvedValue({ items: [], total: 0 });
    fireEvent.change(screen.getByLabelText('Du'), { target: { value: '2026-01-15' } });
    expect(
      await screen.findByText('Aucun événement ne correspond à ces filtres.'),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(mocked.searchUserEvents).toHaveBeenLastCalledWith({
        ...everything,
        name: 'paul',
        kind: 'sign_in',
        start: expect.stringMatching(/^2026-01-15T00:00:00/) as string,
      }),
    );
  });

  it('of one user open from the list of accounts', async () => {
    open('/admin');
    await userEvent.click(await screen.findByRole('button', { name: 'Activité de Paul' }));
    await list();
    expect(search()).toHaveValue('paul@example.com');
    expect(mocked.searchUserEvents).toHaveBeenLastCalledWith({
      ...everything,
      name: 'paul@example.com',
    });
  });

  it('are sorted by column, in both directions', async () => {
    open('/admin?tab=security-events');
    const table = within(await list());
    const header = (name: string) => table.getByRole('columnheader', { name });
    expect(header('Date')).toHaveAttribute('aria-sort', 'descending');
    await userEvent.click(table.getByRole('button', { name: 'Utilisateur' }));
    expect(header('Utilisateur')).toHaveAttribute('aria-sort', 'ascending');
    expect(header('Date')).not.toHaveAttribute('aria-sort');
    const byUser = { ...everything, sort: 'user' };
    expect(mocked.searchUserEvents).toHaveBeenLastCalledWith({ ...byUser, descending: false });
    await userEvent.click(table.getByRole('button', { name: 'Utilisateur' }));
    expect(mocked.searchUserEvents).toHaveBeenLastCalledWith({ ...byUser, descending: true });

    // By name as shown, not by code.
    await userEvent.click(table.getByRole('button', { name: 'Événement' }));
    const sent = mocked.searchUserEvents.mock.lastCall?.[0].kind_order ?? [];
    expect(sent.indexOf('permission_denied')).toBeLessThan(sent.indexOf('sign_in'));
    expect(sent.indexOf('sign_in')).toBeLessThan(sent.indexOf('sign_out'));
  });

  it('are exported as filtered and sorted', async () => {
    const saved = vi.mocked(saveFile);
    mocked.exportUserEvents.mockRejectedValueOnce(new ApiError(403, 'recent_sign_in_required'));
    open('/admin?tab=security-events');
    await list();
    await userEvent.selectOptions(screen.getByLabelText('Événement'), 'Connexion');
    const button = screen.getByRole('button', { name: 'Exporter en CSV' });
    await userEvent.click(button);
    expect(await screen.findByRole('link', { name: 'Se reconnecter' })).toHaveAttribute(
      'href',
      '/google?next=/admin?tab=security-events',
    );
    expect(saved).not.toHaveBeenCalled();

    const trap = { ...event, user: { ...event.user, name: '=1+1' } };
    mocked.exportUserEvents.mockResolvedValueOnce({ items: [trap, gone], total: 3 });
    await userEvent.click(button);
    expect(await screen.findByText(/Seulement 2 événements exportés sur 3/)).toBeInTheDocument();
    expect(mocked.exportUserEvents).toHaveBeenLastCalledWith({
      ...filter,
      ...order,
      kind: 'sign_in',
    });
    const [file, name] = saved.mock.lastCall ?? [];
    expect(name).toMatch(/^corpus-activite-\d{4}-\d\d-\d\d\.csv$/);
    expect((await file?.text())?.replace('\uFEFF', '').trim().split('\r\n')).toEqual([
      '"Événement","Utilisateur","E-mail","Machine","Adresse IP","Date"',
      `"Connexion","'=1+1","paul@example.com","Firefox, Windows","203.0.113.7","2026-01-15T12:00:00Z"`,
      '"Compte supprimé","Compte supprimé","","","","2026-01-15T12:00:00Z"',
    ]);
  });

  it('come back after a sign-in', async () => {
    mocked.session.mockRejectedValue(new ApiError(401, 'authentication_required'));
    open('/admin?tab=security-events');
    const link = await screen.findByRole('link', { name: /Google/ });
    expect(link).toHaveAttribute('href', '/google?next=/admin?tab=security-events');
  });
});

it('is hidden from the others', async () => {
  mocked.session.mockResolvedValue(makeSession({ is_admin: false }));
  open('/admin');
  expect(await screen.findByRole('heading', { name: 'Bonjour Marie' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Admin' })).toBeNull();
  expect(mocked.users).not.toHaveBeenCalled();
});
