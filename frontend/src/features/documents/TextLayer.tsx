import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Line } from './anonymize/identity';
import type { Source } from './anonymize/source';

interface Found {
  page: number;
  /** Height of the page compared with its width. */
  ratio: number;
  /** None if it could not be read. */
  lines: Line[] | null;
}

type Reader = Awaited<ReturnType<typeof import('./anonymize/detect').openReader>>;

/** Invisible words laid over a page, so that they can be selected and copied. The page
 * is a picture: they are recognized here, on this device, and are not kept. */
export default function TextLayer({ source, page }: { source: Source; page: number }) {
  const { t } = useTranslation();
  const reader = useRef<Promise<Reader>>(null);
  const [found, setFound] = useState<Found | null>(null);
  // What was found on another page is not shown on this one.
  const shown = found?.page === page ? found : null;

  // One reader for all the pages, stopped with the view.
  useEffect(
    () => () => {
      reader.current?.then((opened) => opened.close()).catch(() => {});
      reader.current = null;
    },
    [],
  );

  useEffect(() => {
    let current = true;
    const recognize = async () => {
      reader.current ??= import('./anonymize/detect').then(({ openReader }) => openReader());
      const opened = await reader.current;
      const canvas = await source.page(page);
      const ratio = canvas.height / canvas.width;
      const lines = await opened.read(canvas);
      canvas.width = canvas.height = 0; // frees its memory at once
      if (current) setFound({ page, ratio, lines });
    };
    recognize().catch(() => current && setFound({ page, ratio: 1, lines: null }));
    return () => {
      current = false;
    };
  }, [source, page]);

  if (!shown?.lines)
    return (
      <p
        role="status"
        className="glass-surface absolute top-2 right-2 rounded-lg px-3 py-1 text-xs"
      >
        {t(shown ? 'documents.notSelectable' : 'documents.makingSelectable')}
      </p>
    );
  return (
    <div className="absolute inset-0 overflow-hidden [container-type:inline-size]">
      {shown.lines.map((words, line) => (
        <div key={`${page}-${line}`}>
          {words.map(({ text, box }, index) => (
            <span
              key={index}
              ref={(element) => fit(element, box.width)}
              className="absolute origin-left cursor-text leading-none whitespace-pre text-transparent selection:bg-violet/30 selection:text-transparent"
              style={{
                left: `${box.x * 100}%`,
                top: `${box.y * 100}%`,
                // The height of the word, as a share of the width of the page.
                fontSize: `${box.height * shown.ratio * 100}cqw`,
              }}
            >
              {`${text} `}
            </span>
          ))}
          <br />
        </div>
      ))}
    </div>
  );
}

/** Stretch a word to the width it has in the picture, so that the selection covers it. */
function fit(element: HTMLSpanElement | null, share: number) {
  const width = element?.parentElement?.parentElement?.clientWidth;
  if (element?.offsetWidth && width)
    element.style.transform = `scaleX(${(share * width) / element.offsetWidth})`;
}
