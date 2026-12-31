import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import AccessReturnPage from '../settings/AccessReturnPage';

/** Where Oura sends the browser back. The first sync then starts by itself. */
export default function OuraReturnPage() {
  const { t } = useTranslation();
  return (
    <AccessReturnPage
      title={t('oura.title')}
      connecting={t('oura.connecting')}
      back={t('oura.backToSettings')}
      refused="oura_access_refused"
      connect={api.connectOura}
    />
  );
}
