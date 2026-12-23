import { X } from 'lucide-react';
import { useEffect, useId, useRef, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { subtle } from './styles';

/** Modal dialog, centred; `wide` takes almost the whole window. The native element traps the focus and closes on Escape. */
export default function Dialog({
  title,
  onClose,
  wide = false,
  children,
}: {
  title: string;
  onClose: () => void;
  wide?: boolean;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        event.stopPropagation(); // a dialog opened from another one closes alone
        onClose();
      }}
      className={`${wide ? 'h-[92dvh] w-[min(96vw,1400px)] max-w-none' : 'w-[min(92vw,470px)]'} glass-surface glass-chrome glass-enter fixed inset-0 m-auto max-h-[92dvh] overflow-auto rounded-(--glass-radius) p-6 text-ink backdrop:bg-[#101c38]/55`}
    >
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 id={titleId} className="font-display text-xl font-extrabold">
          {title}
        </h2>
        <button
          type="button"
          onClick={onClose}
          className={`${subtle} size-11 shrink-0 px-0`}
          aria-label={t('common.close')}
        >
          <X size={18} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
