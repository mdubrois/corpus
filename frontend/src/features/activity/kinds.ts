import { useTranslation } from 'react-i18next';

import type { EventKind } from '../../shared/api/types';

/** An object, so that the type check fails when a kind is missing. */
const all: Record<EventKind, true> = {
  sign_in: true,
  sign_out: true,
  sign_out_everywhere: true,
  consent_granted: true,
  consent_withdrawn: true,
  documents_opened: true,
  export_requested: true,
  export_downloaded: true,
  events_exported: true,
  tracker_connected: true,
  tracker_disconnected: true,
  tracker_data_deleted: true,
  calendar_connected: true,
  calendar_disconnected: true,
  ai_key_saved: true,
  ai_key_deleted: true,
  permission_denied: true,
  rate_limited: true,
  admin_users_listed: true,
  account_deleted_by_admin: true,
  account_deleted: true,
  admin_events_opened: true,
  admin_events_exported: true,
};

/** Every kind with its name, in the order of the names. */
export function useEventKinds(): { value: EventKind; text: string }[] {
  const { t, i18n } = useTranslation();
  return (Object.keys(all) as EventKind[])
    .map((value) => ({ value, text: t(`activity.kinds.${value}`) }))
    .sort((a, b) => a.text.localeCompare(b.text, i18n.language));
}
