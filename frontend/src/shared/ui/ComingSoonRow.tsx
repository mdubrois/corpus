import type { LucideIcon } from 'lucide-react';

import { ComingSoon } from './States';

export default function ComingSoonRow({
  icon: Icon,
  title,
  detail,
}: {
  icon: LucideIcon;
  title: string;
  detail: string;
}) {
  return (
    <article className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line p-4">
      <div className="flex min-w-0 items-center gap-3">
        <Icon className="shrink-0 text-violet" size={21} aria-hidden="true" />
        <div>
          <h2 className="font-bold">{title}</h2>
          <p className="text-sm text-muted">{detail}</p>
        </div>
      </div>
      <ComingSoon />
    </article>
  );
}
