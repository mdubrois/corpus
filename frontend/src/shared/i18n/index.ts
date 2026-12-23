import i18next from 'i18next';
import { initReactI18next } from 'react-i18next';

import en from './locales/en/common.json';
import fr from './locales/fr/common.json';

const LANGUAGE_KEY = 'corpus.language';

/** To add a language: add its JSON file, register it here and in the backend `Language`. */
export const resources = { en: { common: en }, fr: { common: fr } } as const;
export type Language = keyof typeof resources;
export const defaultLanguage: Language = 'en';

/** Each language in its own words, so that anyone can find theirs. */
export const languageNames: Record<Language, string> = { en: 'English', fr: 'Français' };

declare module 'i18next' {
  interface CustomTypeOptions {
    defaultNS: 'common';
    resources: { common: typeof en };
  }
}

/** Saved choice, else English. The browser language is deliberately not used. */
export function pickLanguage(saved: string | null): Language {
  return saved && Object.hasOwn(resources, saved) ? (saved as Language) : defaultLanguage;
}

function describePage(): void {
  document.documentElement.lang = i18next.language;
  document.title = i18next.t('pageTitle');
}

/** Switch the interface. Kept in the browser too, for the pages shown before sign-in. */
export async function setLanguage(language: Language): Promise<void> {
  localStorage.setItem(LANGUAGE_KEY, language);
  if (i18next.language !== language) await i18next.changeLanguage(language);
  describePage();
}

void i18next.use(initReactI18next).init({
  resources,
  lng: pickLanguage(localStorage.getItem(LANGUAGE_KEY)),
  fallbackLng: defaultLanguage,
  defaultNS: 'common',
  interpolation: { escapeValue: false }, // React escapes
  saveMissing: import.meta.env.DEV,
  missingKeyHandler: (_languages, _namespace, key) => console.warn(`Missing translation: ${key}`),
});
describePage();

export default i18next;
