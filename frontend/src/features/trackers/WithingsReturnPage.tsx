import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import AccessReturnPage from '../settings/AccessReturnPage';

/** Where Withings sends the browser back. The settings then ask whose data it is. */
export default function WithingsReturnPage() {
  const { t } = useTranslation();
  return (
    <AccessReturnPage
      title={t('withings.title')}
      connecting={t('withings.connecting')}
      back={t('withings.backToSettings')}
      refused="withings_access_refused"
      connect={api.connectWithings}
    />
  );
}
