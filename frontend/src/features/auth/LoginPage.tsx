import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, useSearchParams } from 'react-router';

import { googleSignInUrl } from '../../shared/api/endpoints';
import { useTheme } from '../../shared/theme/useTheme';
import Logo from '../../shared/ui/Logo';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { control, panel, primary, subtle } from '../../shared/ui/styles';
import { useAuthConfig, useDevSignIn, useSession } from './useSession';

/** Only pages of this app: the same rule as the backend. */
function safeNext(next: string | null): string {
  return next && /^\/[a-z-]*(\?settings=[a-z]+)?$/.test(next) ? next : '/';
}

export default function LoginPage() {
  const { t } = useTranslation();
  useTheme();
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const session = useSession();
  const config = useAuthConfig();
  const dev = useDevSignIn();
  const [name, setName] = useState('');

  if (session.data) return <Navigate to={next} replace />;

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    dev.mutate(name);
  };

  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <section className={`${panel} glass-chrome glass-enter w-full max-w-md space-y-5 p-6 sm:p-8`}>
        <Logo />
        <h1 className="font-display text-[28px] leading-tight font-extrabold tracking-[-.045em]">
          {t('login.heading')}
        </h1>
        <p className="text-muted">{t('login.intro')}</p>
        <FormError error={dev.error ?? params.get('error')} />
        {config.isPending && <Loading />}
        {config.isError && <LoadError error={config.error} onRetry={() => void config.refetch()} />}
        {config.data?.google_enabled && (
          <a className={`${primary} w-full`} href={googleSignInUrl(next)}>
            {t('login.google')}
          </a>
        )}
        {config.data?.dev_login_enabled && (
          <form className="glass-layer space-y-3 rounded-[20px] p-4" onSubmit={onSubmit}>
            <h2 className="text-sm font-bold">{t('login.dev')}</h2>
            <label className="block text-sm font-bold">
              {t('login.devName')}
              <input
                className={`mt-1 ${control}`}
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={40}
                required
              />
            </label>
            <button className={`${subtle} w-full`} disabled={dev.isPending || !name.trim()}>
              {t('login.devSubmit')}
            </button>
          </form>
        )}
        <p className="text-xs text-muted">{t('login.disclaimer')}</p>
      </section>
    </main>
  );
}
