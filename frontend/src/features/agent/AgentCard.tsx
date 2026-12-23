import { Sparkles } from 'lucide-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { eyebrow, panel, sectionTitle } from '../../shared/ui/styles';

/** Introduction of the agent, above the content of its page. */
export default function AgentCard({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <section className={`${panel} glass-chrome p-5 sm:p-6`}>
      <span className="glass-layer mb-3 grid size-10 place-items-center rounded-full text-violet">
        <Sparkles size={19} aria-hidden="true" />
      </span>
      <p className={eyebrow}>{t('agent.eyebrow')}</p>
      <h2 className={`mt-1 ${sectionTitle}`}>{t('nav.agent')}</h2>
      <p className="mt-2 text-sm text-muted">{t('agent.intro')}</p>
      {children}
    </section>
  );
}
