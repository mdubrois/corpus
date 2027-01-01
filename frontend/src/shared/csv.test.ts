import { expect, it } from 'vitest';

import { toCsv } from './csv';

it('quotes every cell, and disarms formulas', () => {
  const rows = [
    ['Événement', 'a "b", c'],
    ['=HYPERLINK("x")', null],
    ['+1', '@x'],
  ];
  expect(toCsv(rows)).toBe(
    '\uFEFF"Événement","a ""b"", c"\r\n"\'=HYPERLINK(""x"")",""\r\n"\'+1","\'@x"\r\n',
  );
});
