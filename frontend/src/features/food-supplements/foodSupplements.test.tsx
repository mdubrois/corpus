import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { makeSession, symptom } from '../../../tests/fixtures';
import { renderWithProviders } from '../../../tests/render';
import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type { Entry } from '../../shared/api/types';
import EntryDialog from '../entries/EntryDialog';
import { cleanPhoto } from './cleanPhoto';
import FoodSupplementsPage from './FoodSupplementsPage';

vi.mock('../../shared/api/endpoints', () => ({
  api: {
    session: vi.fn(),
    entries: vi.fn(),
    addEntry: vi.fn(),
    updateEntry: vi.fn(),
    foodSupplementSources: vi.fn(),
    searchFoodSupplements: vi.fn(),
    readSupplementLabel: vi.fn(),
  },
}));
// jsdom draws nothing.
vi.mock('./cleanPhoto', () => ({ cleanPhoto: vi.fn() }));

const mocked = vi.mocked(api);
const product = {
  id: 'fr-complalim:175300',
  name: 'Citrate de Magnésium',
  brand: 'Solgar',
  form: 'Comprimé',
  daily_dose: '2 comprimés',
  ingredients: ['Citrate de magnésium (400 mg)'],
  nutrients: ['Magnésium'],
  marketed: false,
  language: 'fr',
};
const taken: Entry = {
  id: 's1',
  created_at: null,
  updated_at: null,
  kind: 'food_supplement',
  name: 'Citrate de magnésium',
  description: '',
  supplement_id: product.id,
  source: 'fr-complalim',
  country: 'FR',
  brand: 'Solgar',
  ingredients: product.ingredients,
  nutrients: ['Magnésium (300 mg)'],
  posology: '1 par jour',
  start_date: '2026-01-01',
  end_date: null,
};
const withAi = () =>
  makeSession({ agent: 'claude', consents: { health_storage: true, ai_analysis: true } });

beforeEach(() => {
  vi.resetAllMocks();
  mocked.session.mockResolvedValue(makeSession());
  mocked.entries.mockResolvedValue({ items: [], total: 0 });
  mocked.foodSupplementSources.mockResolvedValue([]);
  mocked.addEntry.mockResolvedValue(symptom);
  mocked.updateEntry.mockResolvedValue(symptom);
});

async function search() {
  await userEvent.type(
    await screen.findByLabelText('Nom ou marque du complément'),
    'magnésium solgar',
  );
  await userEvent.click(screen.getByRole('button', { name: 'Rechercher' }));
}
const save = () =>
  userEvent.click(screen.getByRole('button', { name: 'Enregistrer ce complément' }));

describe('food supplements', () => {
  it('saves a product of the database, and says when it is already taken', async () => {
    mocked.entries.mockResolvedValue({ items: [taken], total: 1 });
    mocked.searchFoodSupplements.mockResolvedValue({ items: [product] });
    renderWithProviders(<FoodSupplementsPage />);
    await search();
    const choice = await screen.findByRole('radio', { name: /Citrate de Magnésium/ });
    expect(screen.getByText('Retiré du marché')).toBeInTheDocument();
    await userEvent.click(choice);
    const nutrients = screen.getByLabelText(/^Nutriments et quantité par jour/);
    expect(nutrients).toHaveValue('Magnésium');
    await userEvent.type(nutrients, ' (300 mg)');
    expect(screen.getByLabelText('Posologie (facultatif)')).toHaveValue('2 comprimés');
    expect(screen.getByText('Vous prenez déjà un complément qui porte ce nom.')).toBeVisible();
    await save();
    expect(mocked.addEntry).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: 'food_supplement',
        supplement_id: product.id,
        posology: '2 comprimés',
        nutrients: ['Magnésium (300 mg)'],
        end_date: null,
      }),
    );
  });

  it('can be typed when the database is down', async () => {
    mocked.searchFoodSupplements.mockRejectedValue(
      new ApiError(503, 'food_supplements_unavailable'),
    );
    renderWithProviders(<FoodSupplementsPage />);
    await search();
    expect(await screen.findByRole('alert')).toHaveTextContent('ne répond pas');
    await userEvent.click(screen.getByRole('button', { name: 'Saisir à la main' }));
    await userEvent.type(screen.getByLabelText('Nom'), 'Zinc');
    await userEvent.type(
      screen.getByLabelText('Ingrédients (facultatif, un par ligne)'),
      'Zinc (15 mg)\n\n Cuivre ',
    );
    await save();
    expect(mocked.addEntry).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Zinc', ingredients: ['Zinc (15 mg)', 'Cuivre'] }),
    );
  });

  it('fills the form with a photo, and saves only what was checked', async () => {
    const clean = new Blob(['clean']);
    mocked.session.mockResolvedValue(withAi());
    vi.mocked(cleanPhoto).mockResolvedValue(clean);
    mocked.readSupplementLabel.mockResolvedValue({
      name: 'Magnesum',
      brand: 'Marque',
      posology: '2 gélules',
      ingredients: ['Magnésium (300 mg)', 'Vitamine B6'],
      nutrients: ['Vitamine C (80 mg)'],
    });
    renderWithProviders(<FoodSupplementsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Lire une photo' }));
    const photo = new File(['original'], 'marie.jpg', { type: 'image/jpeg' });
    await userEvent.upload(await screen.findByLabelText('Photo des ingrédients'), photo);

    const name = await screen.findByLabelText('Nom');
    expect(mocked.readSupplementLabel).toHaveBeenCalledWith(clean);
    expect(name).toHaveValue('Magnesum');
    expect(screen.getByText(/l’IA peut se tromper/)).toBeVisible();
    expect(mocked.addEntry).not.toHaveBeenCalled();
    await userEvent.clear(name);
    await userEvent.type(name, 'Magnésium');
    await save();
    expect(mocked.addEntry).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'Magnésium',
        brand: 'Marque',
        ingredients: ['Magnésium (300 mg)', 'Vitamine B6'],
        nutrients: ['Vitamine C (80 mg)'],
      }),
    );
  });

  it('asks for a key, then for the consent, before any photo', async () => {
    const { unmount } = renderWithProviders(<FoodSupplementsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Lire une photo' }));
    await waitFor(() => expect(screen.getByRole('link')).toHaveAttribute('href', '/?settings=ai'));
    unmount();
    mocked.session.mockResolvedValue(makeSession({ agent: 'claude' }));
    renderWithProviders(<FoodSupplementsPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Lire une photo' }));
    expect(await screen.findByText('La photo d’un complément alimentaire')).toBeVisible();
    expect(screen.queryByLabelText('Photo des ingrédients')).not.toBeInTheDocument();
  });

  it('forgets what a product filled in when another way is chosen', async () => {
    mocked.searchFoodSupplements.mockResolvedValue({ items: [product] });
    renderWithProviders(<FoodSupplementsPage />);
    await search();
    await userEvent.click(await screen.findByRole('radio', { name: /Citrate de Magnésium/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Saisir à la main' }));
    expect(screen.getByLabelText(/^Nutriments et quantité par jour/)).toHaveValue('');
    expect(screen.getByLabelText('Posologie (facultatif)')).toHaveValue('');
  });

  it('only corrects the dosage, the nutrients and the dates of a product of the database', async () => {
    renderWithProviders(<EntryDialog entry={taken} onClose={vi.fn()} onSaved={vi.fn()} />);
    expect(screen.queryByLabelText('Nom')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Marque (facultatif)')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(mocked.updateEntry).toHaveBeenCalledWith(
      's1',
      expect.objectContaining({
        supplement_id: product.id,
        posology: '1 par jour',
        nutrients: ['Magnésium (300 mg)'],
      }),
    );
  });
});
