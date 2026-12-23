import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router';

import { LoadError, Loading } from '../../shared/ui/States';
import { useSession } from './useSession';

/** Send signed-out visitors to the login page and back afterwards. */
export default function RequireSession({ children }: { children: ReactNode }) {
  const session = useSession();
  const location = useLocation();
  if (session.isPending) return <Centered children={<Loading />} />;
  if (session.isError) {
    return (
      <Centered>
        <LoadError error={session.error} onRetry={() => void session.refetch()} />
      </Centered>
    );
  }
  if (!session.data) {
    return (
      <Navigate
        to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`}
        replace
      />
    );
  }
  return children;
}

function Centered({ children }: { children: ReactNode }) {
  return <main className="grid min-h-dvh place-items-center p-6">{children}</main>;
}
