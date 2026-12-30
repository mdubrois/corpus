import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';

import { makeSession } from '../../../tests/fixtures';
import { renderWithProviders } from '../../../tests/render';
import { AppRoutes } from '../../App';
import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type { User } from '../../shared/api/types';

vi.mock('../../shared/api/endpoints', () => ({
  pictureUrl: '/picture',
  googleSignInUrl: (next: string) => `/google?next=${next}`,
  api: {
    authConfig: vi.fn(),
    session: vi.fn(),
    users: vi.fn(),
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
  expect(own.queryByRole('button')).toBeNull();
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

it('is hidden from the others', async () => {
  mocked.session.mockResolvedValue(makeSession({ is_admin: false }));
  open('/admin');
  expect(await screen.findByRole('heading', { name: 'Bonjour Marie' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Admin' })).toBeNull();
  expect(mocked.users).not.toHaveBeenCalled();
});
