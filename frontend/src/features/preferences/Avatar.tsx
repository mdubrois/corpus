import { useState } from 'react';

import { pictureUrl } from '../../shared/api/endpoints';
import type { Session } from '../../shared/api/types';

/** Google picture of the user, or their initial. Decorative: the name is next to it. */
export default function Avatar({ session, className }: { session: Session; className: string }) {
  const [failed, setFailed] = useState(false);
  const shape = `${className} shrink-0 rounded-full border border-line`;
  if (session.has_picture && !failed) {
    return (
      <img
        src={pictureUrl}
        alt=""
        className={`${shape} object-cover`}
        onError={() => setFailed(true)}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className={`${shape} grid place-items-center bg-lavender font-bold text-violet uppercase`}
    >
      {Array.from(session.name)[0]}
    </span>
  );
}
