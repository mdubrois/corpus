import { describe, expect, it } from 'vitest';

import { document } from '../../../tests/fixtures';
import { filterDocuments, type DocumentFilter } from './filter';

const none: DocumentFilter = {
  name: '',
  range: { from: '', to: '' },
  conditionId: null,
  appointmentId: null,
  mimeType: null,
};
const scan = { ...document, name: 'Échographie', condition_ids: ['knee'] };
const matches = (filter: Partial<DocumentFilter>) =>
  filterDocuments([scan], { ...none, ...filter }).length === 1;

describe('filterDocuments', () => {
  it.each<[string, Partial<DocumentFilter>, boolean]>([
    ['nothing', {}, true],
    ['name, whatever the case and accents', { name: ' echo ' }, true],
    ['another name', { name: 'radio' }, false],
    ['the day it was added', { range: { from: '2026-01-15', to: '2026-01-15' } }, true],
    ['later days', { range: { from: '2026-01-16', to: '' } }, false],
    ['earlier days', { range: { from: '', to: '2026-01-14' } }, false],
    ['condition', { conditionId: 'knee' }, true],
    ['another condition', { conditionId: 'back' }, false],
    ['appointment', { appointmentId: document.appointment_ids[0]! }, true],
    ['another appointment', { appointmentId: 'other' }, false],
    ['type', { mimeType: 'image/png' }, true],
    ['another type', { mimeType: 'application/pdf' }, false],
    ['one match out of two', { name: 'echo', mimeType: 'application/pdf' }, false],
  ])('filters on %s', (_, filter, expected) => {
    expect(matches(filter)).toBe(expected);
  });
});
