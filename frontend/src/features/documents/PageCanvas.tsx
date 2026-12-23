import { useEffect, useRef, useState } from 'react';

import { FormError } from '../../shared/ui/States';
import type { Source } from './anonymize/source';

/** One page of an opened file, drawn at its full size and shown within the width. */
export default function PageCanvas({ source, page }: { source: Source; page: number }) {
  const holder = useRef<HTMLDivElement>(null);
  const [failure, setFailure] = useState<{ page: number; error: unknown } | null>(null);

  useEffect(() => {
    let current = true;
    source.page(page).then(
      (canvas) => {
        if (!current) return;
        canvas.className = 'block h-auto max-w-full';
        holder.current?.replaceChildren(canvas);
      },
      (error: unknown) => current && setFailure({ page, error }),
    );
    return () => {
      current = false;
    };
  }, [source, page]);

  return (
    <>
      <div ref={holder} className="min-h-24 min-w-24" />
      {failure?.page === page && <FormError error={failure.error} />}
    </>
  );
}
