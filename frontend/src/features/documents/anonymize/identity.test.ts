import { describe, expect, it } from 'vitest';

import { findIdentity, withoutIdentity, type Line } from './identity';

const identity = { name: 'Marie Lefèvre', email: 'm.lefevre@example.com', birthDate: '1985-03-07' };

/** Words side by side; `|` stands for a wide gap, like between two columns. */
function line(text: string): Line {
  let x = 0;
  return text.split(' ').flatMap((word) => {
    if (word === '|') {
      x += 0.2;
      return [];
    }
    const box = { x, y: 0.5, width: word.length * 0.01, height: 0.02 };
    x += box.width + 0.01;
    return [{ text: word, box }];
  });
}

/** The words that a box covers. */
function hidden(text: string): string {
  const words = line(text);
  const boxes = findIdentity([words], identity);
  return words
    .filter(({ box }) => {
      const middle = box.x + box.width / 2;
      return boxes.some((area) => area.x <= middle && middle <= area.x + area.width);
    })
    .map((word) => word.text)
    .join(' ');
}

describe('findIdentity', () => {
  it.each([
    ['Compte rendu de Marie LEFEVRE du genou', 'Marie LEFEVRE'],
    ['LEFEVREMARIE F 40', 'LEFEVREMARIE'],
    ['Résultats Lefevne', 'Lefevne'], // misread
    ['écrire à m.lefevre@example.com merci', 'm.lefevre@example.com'],
    ['examen 07/03/1985 normal', '07/03/1985'],
    ['examen 07.03.85 normal', '07.03.85'],
    ['le 7 mars 1985 à Lyon', '7 mars 1985'],
    ['on March 7, 1985 in Paris', 'March 7, 1985'],
    ['19850307 series 2', '19850307'],
    ['appelez le 06 12 34 56 78 demain', '06 12 34 56 78'],
    ['n 2 85 03 69 123 456 78 fin', '2 85 03 69 123 456 78'],
    ['Nom : DUPONT Jean | Service : Radiologie', 'DUPONT Jean'],
    ['Né(e) le 12/04/1990', '12/04/1990'],
    ['Patient ID: A-99812', 'A-99812'],
    ['Adresse: 12 rue des Lilas 69003 Lyon', '12 rue des Lilas 69003 Lyon'],
    ['Madame Dupont Anne présente une douleur', 'Dupont Anne'],
  ])('hides what identifies in "%s"', (text, expected) => {
    expect(hidden(text)).toBe(expected);
  });

  it.each([
    'Le patient présente une douleur du genou droit',
    'Dr Martin Bernard, radiologue',
    'Hémoglobine 13,5 g/dL (12,0 - 16,0)',
    'Date : 14/11/2025',
    'IRM T2 TR 4500 TE 102',
  ])('leaves "%s"', (text) => {
    expect(hidden(text)).toBe('');
  });

  it('keeps the boxes inside the page', () => {
    const word = { text: 'Marie', box: { x: 0, y: 0, width: 0.1, height: 0.05 } };
    expect(findIdentity([[word]], identity)[0]).toMatchObject({ x: 0, y: 0 });
  });
});

describe('withoutIdentity', () => {
  it.each([
    ['LEFEVRE_Marie_IRM_genou', 'IRM_genou'],
    ['IRM-genou-marie-lefèvre', 'IRM-genou'],
    ['IRM Lefe\u0300vre 2025', 'IRM 2025'], // as macOS writes accents
    ['scan_1985-03-07_dos', 'scan dos'],
    ['radio_7_mars_1985', 'radio'],
    ['IRM (Marie Lefèvre)', 'IRM'],
    ['m.lefevre@example.com', ''],
    ['IRM_genou_2025-11-14', 'IRM_genou_2025-11-14'],
  ])('turns "%s" into "%s"', (text, expected) => {
    expect(withoutIdentity(text, identity)).toBe(expected);
  });
});
