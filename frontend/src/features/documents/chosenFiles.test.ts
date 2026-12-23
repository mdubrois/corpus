import { describe, expect, it } from 'vitest';

import { suggestedName } from './chosenFiles';

const identity = { name: 'Marie Lefèvre', email: null, birthDate: null };
const suggest = (...names: string[]) =>
  suggestedName(
    names.map((name) => new File([], name)),
    identity,
  );

describe('suggestedName', () => {
  it('is the name of the file, without its extension nor the user', () => {
    expect(suggest('IRM genou v1.2.pdf')).toBe('IRM genou v1.2');
    expect(suggest('Marie_Lefevre-IRM.pdf')).toBe('IRM');
    expect(suggest('Marie.pdf')).toBe('');
  });

  it('sums up several files', () => {
    expect(suggest('face.png', 'profil.png')).toBe('face, profil');
    expect(suggest('IM1.png', 'IM2.png', 'IM3.png', 'IM10.png')).toBe('IM1 … IM10');
    expect(suggest('marie.png', 'IRM.png', 'IRM.jpg')).toBe('IRM');
  });

  it('fits in the field', () => {
    expect(suggest(`${'a'.repeat(250)}.png`)).toHaveLength(200);
  });
});
