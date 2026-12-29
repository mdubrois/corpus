import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import AccessReturnPage from '../settings/AccessReturnPage';

/** Where Google sends the browser back. The first import then starts by itself. */
export default function CalendarReturnPage() {
  const { t } = useTranslation();
  return (
    <AccessReturnPage
      title={t('calendar.title')}
      connecting={t('calendar.connecting')}
      back={t('calendar.backToSettings')}
      refused="calendar_access_refused"
      connect={api.connectCalendar}
    />
  );
}
