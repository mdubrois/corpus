import { Navigate, Outlet } from 'react-router';

import { useSession } from '../auth/useSession';

/** Hides the pages of the admin from others. The API refuses them anyway. */
export default function RequireAdmin() {
  const { data: session } = useSession();
  return session?.is_admin ? <Outlet /> : <Navigate to="/" replace />;
}
