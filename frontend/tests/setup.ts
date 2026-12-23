import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, beforeEach } from 'vitest';

import { setLanguage } from '../src/shared/i18n';

// jsdom implements neither modal dialogs nor media queries.
// jsdom draws nothing.
HTMLCanvasElement.prototype.getContext = () => null;
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
};
window.scrollTo = () => {};
window.matchMedia = (query) =>
  ({
    matches: false,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }) as unknown as MediaQueryList;

// Texts are checked in French unless a test picks another language.
beforeEach(async () => {
  await setLanguage('fr');
  localStorage.clear();
});

afterEach(() => {
  cleanup();
  localStorage.clear();
});
