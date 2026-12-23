import { describe, expect, it } from 'vitest';

import { defaultLanguage, pickLanguage, resources } from '.';

const sources = import.meta.glob<string>(['/src/**/*.{ts,tsx}', '!/src/**/*.test.{ts,tsx}'], {
  query: '?raw',
  import: 'default',
  eager: true,
});
const code = Object.values(sources).join('\n');

function flatten(tree: object, prefix = ''): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === 'string' ? [prefix + key] : flatten(value as object, `${prefix}${key}.`),
  );
}

// Missing keys already fail the type check: t() only accepts keys of the English file.
describe('translations', () => {
  const keys = flatten(resources.en.common);

  it('has no unused key', () => {
    const unused = keys.filter((key) => {
      const base = key.replace(/_(one|other)$/, '');
      const group = base.slice(0, base.lastIndexOf('.') + 1);
      return !code.includes(`'${base}'`) && !(group && code.includes('`' + group + '${'));
    });
    expect(unused).toEqual([]);
  });

  it('has the same keys in every language', () => {
    for (const { common } of Object.values(resources)) {
      expect(flatten(common).sort()).toEqual([...keys].sort());
    }
  });

  it('picks the saved language, else English', () => {
    expect(defaultLanguage).toBe('en');
    expect(pickLanguage('fr')).toBe('fr');
    expect(pickLanguage(null)).toBe('en');
    expect(pickLanguage('xx')).toBe('en');
    expect(pickLanguage('toString')).toBe('en');
  });
});
