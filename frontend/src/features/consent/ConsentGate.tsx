import { useTranslation } from 'react-i18next';

import { panel, sectionTitle } from '../../shared/ui/styles';
import ConsentCard from './ConsentCard';

/** Shown instead of health pages until the user agrees to have health data stored. */
export default function ConsentGate() {
  const { t } = useTranslation();
  return (
    <section className={`${panel} max-w-2xl space-y-4 p-5 sm:p-6`}>
      <h2 className={sectionTitle}>{t('consent.heading')}</h2>
      <p className="text-muted">{t('consent.intro')}</p>
      <ConsentCard purpose="health_storage" granted={false} />
    </section>
  );
}
