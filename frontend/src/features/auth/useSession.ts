import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { ApiError, setCsrfToken } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import { clearUserData, sessionKey } from '../../shared/api/queryClient';
import type {
  BodyModel,
  ConsentPurpose,
  Currency,
  Language,
  Session,
  UnitSystem,
} from '../../shared/api/types';
import { setLanguage } from '../../shared/i18n';
import { CONSENT_TEXT_VERSION } from '../consent/version';

async function fetchSession(): Promise<Session | null> {
  try {
    const session = await api.session();
    setCsrfToken(session.csrf_token);
    await setLanguage(session.language); // the account's choice wins over the browser's
    return session;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

/** Who is signed in. `data` is null when nobody is. */
export function useSession() {
  return useQuery({ queryKey: sessionKey, queryFn: fetchSession });
}

export function useAuthConfig() {
  return useQuery({ queryKey: ['auth-config'], queryFn: api.authConfig, staleTime: Infinity });
}

export function useDevSignIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.signInForDevelopment,
    onSuccess: () => client.invalidateQueries({ queryKey: sessionKey }),
  });
}

export function useSignOut() {
  const client = useQueryClient();
  return useMutation({ mutationFn: api.signOut, onSuccess: () => clearUserData(client) });
}

export function useDeleteAccount() {
  const client = useQueryClient();
  return useMutation({ mutationFn: api.deleteAccount, onSuccess: () => clearUserData(client) });
}

/** Save the language with the account, then switch the interface. */
export function useSaveLanguage() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (language: Language) => {
      // A session read before the change must not bring the old language back.
      await client.cancelQueries({ queryKey: sessionKey });
      await api.savePreferences({ language });
    },
    onSuccess: async (_, language) => {
      await setLanguage(language);
      client.setQueryData<Session | null>(sessionKey, (old) => old && { ...old, language });
    },
  });
}

/** Save the figure shown on the body map. */
export function useSaveBodyModel() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (bodyModel: BodyModel) => {
      await client.cancelQueries({ queryKey: sessionKey });
      await api.savePreferences({ body_model: bodyModel });
    },
    onSuccess: (_, bodyModel) => {
      client.setQueryData<Session | null>(
        sessionKey,
        (old) => old && { ...old, body_model: bodyModel },
      );
    },
  });
}

/** Save the units measurements are shown and typed in. */
export function useSaveUnitSystem() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (unitSystem: UnitSystem) => {
      await client.cancelQueries({ queryKey: sessionKey });
      await api.savePreferences({ unit_system: unitSystem });
    },
    onSuccess: (_, unitSystem) => {
      client.setQueryData<Session | null>(
        sessionKey,
        (old) => old && { ...old, unit_system: unitSystem },
      );
    },
  });
}

/** Save the currency prices are shown and typed in. */
export function useSaveCurrency() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (currency: Currency) => {
      await client.cancelQueries({ queryKey: sessionKey });
      await api.savePreferences({ currency });
    },
    onSuccess: (_, currency) => {
      client.setQueryData<Session | null>(sessionKey, (old) => old && { ...old, currency });
    },
  });
}

/** Save or, with null, erase the birth date. */
export function useSaveBirthDate() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (birthDate: string | null) => {
      await client.cancelQueries({ queryKey: sessionKey });
      await api.savePreferences({ birth_date: birthDate });
    },
    onSuccess: (_, birthDate) => {
      client.setQueryData<Session | null>(
        sessionKey,
        (old) => old && { ...old, birth_date: birthDate },
      );
    },
  });
}

export function useRecordConsent() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ purpose, granted }: { purpose: ConsentPurpose; granted: boolean }) =>
      api.recordConsent(purpose, granted, CONSENT_TEXT_VERSION),
    onSuccess: () => client.invalidateQueries({ queryKey: sessionKey }),
  });
}
