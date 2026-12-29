import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';

import { FormError, Loading } from '../../shared/ui/States';
import { panel, primary, sectionTitle } from '../../shared/ui/styles';

const SETTINGS = '/?settings=connectors';

/** Where a service sends the browser back once the user gave access, or refused. Gives the
 * single-use code to the API, then opens the settings. */
export default function AccessReturnPage({
  title,
  connecting,
  back,
  refused,
  connect,
}: {
  title: string;
  connecting: string;
  back: string;
  /** Code of the error when the user did not give access. */
  refused: string;
  connect: (code: string, state: string) => Promise<unknown>;
}) {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  // Kept from the first render: the address is cleaned right after.
  const [{ code, state }] = useState(() => ({
    code: params.get('code'),
    state: params.get('state'),
  }));
  const [error, setError] = useState<unknown>(code && state ? null : refused);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // the code works once
    started.current = true;
    setParams({}, { replace: true }); // out of the address and the history
    if (!code || !state) return;
    connect(code, state)
      .then(() => navigate(SETTINGS, { replace: true }))
      .catch(setError);
  }, [code, state, connect, setParams, navigate]);

  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <section className={`${panel} w-full max-w-md space-y-4 p-6`}>
        <h1 className={sectionTitle}>{title}</h1>
        {error ? (
          <>
            <FormError error={error} />
            <Link to={SETTINGS} replace className={primary}>
              {back}
            </Link>
          </>
        ) : (
          <>
            <p className="text-muted">{connecting}</p>
            <Loading />
          </>
        )}
      </section>
    </main>
  );
}
