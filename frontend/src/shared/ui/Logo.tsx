import { useTranslation } from 'react-i18next';

/** `compact` keeps only the mark on wide screens, for the collapsed menu. */
export default function Logo({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation();
  return (
    <div className="flex items-center gap-2.5">
      <div className="grid size-11 place-items-center rounded-[15px] border border-white/40 bg-linear-to-br from-(--action) to-(--action-end) text-on-action shadow-[inset_0_1px_0_rgb(255_255_255/.35),0_5px_14px_-4px_var(--glass-shadow)]">
        <svg width="26" height="26" viewBox="0 0 28 28" fill="none" aria-hidden="true">
          {[44, -44].map((angle) => (
            <ellipse
              key={angle}
              cx="14"
              cy="14"
              rx="5.1"
              ry="10.1"
              transform={`rotate(${angle} 14 14)`}
              stroke="currentColor"
              strokeWidth="1.35"
            />
          ))}
          <circle cx="14" cy="14" r="1.4" fill="currentColor" />
        </svg>
      </div>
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
