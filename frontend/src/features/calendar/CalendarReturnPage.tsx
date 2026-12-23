import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useSearchParams } from 'react-router';

import { api } from '../../shared/api/endpoints';
import { FormError, Loading } from '../../shared/ui/States';
import { panel, primary, sectionTitle } from '../../shared/ui/styles';

const SETTINGS = '/?settings=connectors';

/** Where Google sends the browser back. Gives the single-use code to the API, then opens
 * the settings, where the first import starts by itself. */
export default function CalendarReturnPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  // Kept from the first render: the address is cleaned right after.
  const [{ code, state }] = useState(() => ({
    code: params.get('code'),
    state: params.get('state'),
  }));
  const [error, setError] = useState<unknown>(code && state ? null : 'calendar_access_refused');
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // the code works once
    started.current = true;
    setParams({}, { replace: true }); // out of the address and the history
    if (!code || !state) return;
    api
      .connectCalendar(code, state)
      .then(() => navigate(SETTINGS, { replace: true }))
      .catch(setError);
  }, [code, state, setParams, navigate]);

  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <section className={`${panel} w-full max-w-md space-y-4 p-6`}>
        <h1 className={sectionTitle}>{t('calendar.title')}</h1>
        {error ? (
          <>
            <FormError error={error} />
            <Link to={SETTINGS} replace className={primary}>
              {t('calendar.backToSettings')}
            </Link>
          </>
        ) : (
          <>
            <p className="text-muted">{t('calendar.connecting')}</p>
            <Loading />
          </>
        )}
      </section>
    </main>
  );
}
