import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';

import { makeSession } from '../../../tests/fixtures';
import { renderWithProviders } from '../../../tests/render';
import { AppRoutes } from '../../App';
import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type { SecurityEvent } from '../../shared/api/types';
import { saveFile } from '../../shared/saveFile';

vi.mock('../../shared/saveFile', () => ({ saveFile: vi.fn() }));
vi.mock('../../shared/api/endpoints', () => ({
  pictureUrl: '/picture',
  googleSignInUrl: (next: string) => `/google?next=${next}`,
  api: {
    authConfig: vi.fn(),
    session: vi.fn(),
    searchOwnEvents: vi.fn(),
    exportOwnEvents: vi.fn(),
    signOutEverywhere: vi.fn(),
  },
}));
const mocked = vi.mocked(api);

const event = (number: number, change: Partial<SecurityEvent> = {}): SecurityEvent => ({
  id: `00000000-0000-4000-8000-${String(number).padStart(12, '0')}`,
  kind: 'sign_in',
  at: '2026-01-15T12:00:00Z',
  ip: '203.0.113.7',
  device: 'Firefox, Windows',
  ...change,
});

const order = { sort: 'date', descending: true, kind_order: [] };

beforeEach(() => {
  vi.resetAllMocks();
  mocked.session.mockResolvedValue(
    makeSession({ consents: { health_storage: false, ai_analysis: false } }),
  );
  mocked.authConfig.mockResolvedValue({ google_enabled: true, dev_login_enabled: false });
});

it('shows what happened, from which device and address, a page at a time', async () => {
  mocked.searchOwnEvents.mockResolvedValueOnce({
    items: [event(1), event(2, { kind: 'export_downloaded', device: null })],
    total: 3,
  });
  // The second one again: another event came in between.
  mocked.searchOwnEvents.mockResolvedValueOnce({
    items: [event(2, { kind: 'export_downloaded', device: null }), event(3)],
    total: 4,
  });
  renderWithProviders(<AppRoutes />, { route: '/?settings=activity' });
  const list = await screen.findByRole('table', { name: 'Activité du compte' });
  const [header, first, second] = within(list).getAllByRole('row');
  expect(header).toHaveTextContent('ÉvénementMachineDate');
  expect(first).toHaveTextContent('Connexion');
  expect(first).toHaveTextContent('Firefox, Windows · 203.0.113.7');
  expect(second).toHaveTextContent('Export téléchargé');
  expect(second).toHaveTextContent('Appareil inconnu');
  await userEvent.click(screen.getByRole('button', { name: 'Voir plus' }));
  expect(mocked.searchOwnEvents).toHaveBeenLastCalledWith({ ...order, limit: 20, offset: 2 });
  await vi.waitFor(() => expect(within(list).getAllByRole('row')).toHaveLength(4));
});

it('exports everything, sorted as shown, without a column for the user', async () => {
  mocked.searchOwnEvents.mockResolvedValue({ items: [event(1)], total: 1 });
  mocked.exportOwnEvents.mockResolvedValue({ items: [event(1)], total: 1 });
  renderWithProviders(<AppRoutes />, { route: '/?settings=activity' });
  await userEvent.click(await screen.findByRole('button', { name: 'Date' }));
  await userEvent.click(screen.getByRole('button', { name: 'Exporter en CSV' }));
  expect(await screen.findByText('1 événement exporté.')).toBeInTheDocument();
  expect(mocked.exportOwnEvents).toHaveBeenLastCalledWith({ ...order, descending: false });
  const [file] = vi.mocked(saveFile).mock.lastCall ?? [];
  expect(await file?.text()).toContain('"Événement","Machine","Adresse IP","Date"');
});

it('signs out everywhere once confirmed, and says when it fails', async () => {
  mocked.searchOwnEvents.mockResolvedValue({ items: [event(1)], total: 1 });
  mocked.signOutEverywhere.mockRejectedValueOnce(new ApiError(0, 'network_error'));
  renderWithProviders(<AppRoutes />, { route: '/?settings=activity' });
  const name = 'Déconnecter tous les appareils';
  await userEvent.click(await screen.findByRole('button', { name }));
  expect(mocked.signOutEverywhere).not.toHaveBeenCalled();
  const dialog = within(screen.getByRole('dialog', { name: `${name} ?` }));
  await userEvent.click(dialog.getByRole('button', { name }));
  expect(await dialog.findByRole('alert')).toHaveTextContent('Connexion perdue');
  mocked.signOutEverywhere.mockResolvedValueOnce(undefined);
  mocked.session.mockRejectedValue(new ApiError(401, 'authentication_required'));
  await userEvent.click(dialog.getByRole('button', { name }));
  expect(await screen.findByRole('link', { name: /Google/ })).toBeInTheDocument();
});
