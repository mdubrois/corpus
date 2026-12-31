import { useTranslation } from 'react-i18next';

/** `compact` keeps only the mark on wide screens, for the collapsed menu. */
export default function Logo({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation();
  return (
    <div className="flex items-center gap-2.5">
      <img src="/icons/corpus-icon-256x256.png" alt="" className="size-11 shrink-0" />
      <div className={compact ? 'md:sr-only' : undefined}>
        <div className="font-display text-[26px] leading-7 font-extrabold tracking-[-.065em]">
          {t('brand')}
          <span className="text-violet">.</span>
        </div>
        <div className="mt-1 text-xs font-bold tracking-[.12em] text-muted">{t('space')}</div>
      </div>
    </div>
  );
}
