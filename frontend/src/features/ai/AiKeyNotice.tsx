import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { textAction } from '../../shared/ui/styles';

/** Shown where the AI would be, until the user has saved a key. */
export default function AiKeyNotice() {
  const { t } = useTranslation();
  return (
    <div className="mt-4 flex flex-wrap items-center gap-x-4 text-sm">
      <p className="font-bold">{t('ai.missing')}</p>
      <Link to="?settings=ai" className={textAction}>
        {t('ai.open')}
      </Link>
    </div>
  );
}
