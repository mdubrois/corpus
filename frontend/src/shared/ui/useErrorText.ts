import { useTranslation } from 'react-i18next';

import { ApiError } from '../api/client';
import en from '../i18n/locales/en/common.json';

type ErrorCode = keyof typeof en.errors;

/** Translate an error code of the API. Unknown codes get a generic message. */
export function useErrorText(): (error: unknown) => string {
  const { t } = useTranslation();
  return (error) => {
    const code = error instanceof ApiError ? error.code : String(error);
    return t(`errors.${code in en.errors ? (code as ErrorCode) : 'unknown'}`);
  };
}
