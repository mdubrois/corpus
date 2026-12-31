import { useTranslation } from 'react-i18next';
import { useLocation } from 'react-router';

import { ApiError } from '../../shared/api/client';
import { googleSignInUrl } from '../../shared/api/endpoints';
import { FormError } from '../../shared/ui/States';
import { subtle } from '../../shared/ui/styles';
import { useAuthConfig, useSignOut } from './useSession';

/** Export and erasure need a recent sign-in: offer it when the API asks for it. */
export default function SensitiveError({ error }: { error: unknown }) {
  const { t } = useTranslation();
  const config = useAuthConfig();
  const signOut = useSignOut();
  const { pathname, search } = useLocation();
  const again = error instanceof ApiError && error.code === 'recent_sign_in_required';
  return (
    <FormError error={error}>
      {again &&
        (config.data?.google_enabled ? (
          <a className={subtle} href={googleSignInUrl(pathname + search)}>
            {t('settings.signInAgain')}
          </a>
        ) : (
          <button type="button" className={subtle} onClick={() => signOut.mutate()}>
            {t('settings.signInAgain')}
          </button>
        ))}
    </FormError>
  );
}
