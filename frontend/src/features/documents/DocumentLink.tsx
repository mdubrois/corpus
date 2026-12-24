import { useState, type MouseEvent } from 'react';
import { Link } from 'react-router';

import type { DocumentEntry } from '../../shared/api/types';
import EntryDetails from '../timeline/EntryDetails';

/** The name of a document, as a link to it. A click previews it, so that what is on the
 * page stays; with Ctrl, Cmd or Shift, the browser follows the link itself. */
export default function DocumentLink({ document }: { document: DocumentEntry }) {
  const [previewed, setPreviewed] = useState(false);
  const preview = (event: MouseEvent) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    setPreviewed(true);
  };
  return (
    <>
      <Link
        to={`/documents/${document.id}`}
        aria-haspopup="dialog"
        className="font-bold underline underline-offset-2"
        onClick={preview}
      >
        {document.name}
      </Link>
      {previewed && <EntryDetails entry={document} onClose={() => setPreviewed(false)} />}
    </>
  );
}
