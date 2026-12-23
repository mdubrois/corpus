import { X } from 'lucide-react';
import { useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { inside, type Box } from './anonymize/boxes';
import type { Source } from './anonymize/source';
import PageCanvas from './PageCanvas';

const STEP = 0.01;
/** Smaller than this, it was a click. */
const MIN_SIZE = 0.004;

interface Drag {
  /** The box being moved or resized; none while a new one is drawn. */
  index: number | null;
  resize: boolean;
  from: { x: number; y: number };
  box: Box;
}

/** A page with the boxes that hide parts of it. They can be drawn, moved, resized and
 * removed with a mouse, a finger or the keyboard. */
export default function BoxEditor({
  source,
  page,
  boxes,
  onChange,
}: {
  source: Source;
  page: number;
  boxes: Box[];
  onChange: (boxes: Box[]) => void;
}) {
  const { t } = useTranslation();
  const area = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);

  const position = (event: PointerEvent) => {
    const { left, top, width, height } = area.current!.getBoundingClientRect();
    return { x: (event.clientX - left) / width, y: (event.clientY - top) / height };
  };
  const replace = (index: number, box: Box) =>
    onChange(boxes.map((other, at) => (at === index ? inside(box) : other)));

  const start = (event: PointerEvent, index: number | null, resize = false) => {
    if (event.button !== 0) return;
    // A finger on the page scrolls it. It has the button that adds a box.
    if (index === null && event.pointerType === 'touch') return;
    event.stopPropagation();
    area.current!.setPointerCapture(event.pointerId);
    const from = position(event);
    const box = (index !== null && boxes[index]) || { ...from, width: 0, height: 0 };
    setDrag({ index, resize, from, box });
  };

  const move = (event: PointerEvent) => {
    if (!drag) return;
    const to = position(event);
    const [dx, dy] = [to.x - drag.from.x, to.y - drag.from.y];
    const { box, index, resize, from } = drag;
    if (index === null) {
      const x = Math.max(Math.min(from.x, to.x), 0);
      const y = Math.max(Math.min(from.y, to.y), 0);
      const width = Math.min(Math.max(from.x, to.x), 1) - x;
      const height = Math.min(Math.max(from.y, to.y), 1) - y;
      setDrag({ ...drag, box: { x, y, width, height } });
    } else if (resize) {
      replace(index, {
        ...box,
        width: Math.min(Math.max(box.width + dx, STEP), 1 - box.x),
        height: Math.min(Math.max(box.height + dy, STEP), 1 - box.y),
      });
    } else replace(index, { ...box, x: box.x + dx, y: box.y + dy });
  };

  const end = () => {
    if (drag?.index === null && drag.box.width > MIN_SIZE && drag.box.height > MIN_SIZE)
      onChange([...boxes, drag.box]);
    setDrag(null);
  };

  const onKeyDown = (event: KeyboardEvent, index: number, box: Box) => {
    if (event.key === 'Delete' || event.key === 'Backspace') {
      event.preventDefault();
      onChange(boxes.filter((_, at) => at !== index));
      return;
    }
    const dx = { ArrowLeft: -STEP, ArrowRight: STEP }[event.key] ?? 0;
    const dy = { ArrowUp: -STEP, ArrowDown: STEP }[event.key] ?? 0;
    if (!dx && !dy) return;
    event.preventDefault();
    if (event.shiftKey)
      replace(index, {
        ...box,
        width: Math.min(Math.max(box.width + dx, STEP), 1 - box.x),
        height: Math.min(Math.max(box.height + dy, STEP), 1 - box.y),
      });
    else replace(index, { ...box, x: box.x + dx, y: box.y + dy });
  };

  const place = (box: Box) => ({
    left: `${box.x * 100}%`,
    top: `${box.y * 100}%`,
    width: `${box.width * 100}%`,
    height: `${box.height * 100}%`,
  });

  return (
    <div
      ref={area}
      role="group"
      aria-label={t('documents.canvas')}
      className="relative mx-auto w-fit max-w-[min(100%,1000px)] cursor-crosshair overflow-hidden rounded-lg border border-line bg-white select-none"
      onPointerDown={(event) => start(event, null)}
      onPointerMove={move}
      onPointerUp={end}
      onPointerCancel={() => setDrag(null)}
    >
      <PageCanvas source={source} page={page} />
      {boxes.map((box, index) => (
        <div key={index} className="absolute" style={place(box)}>
          <button
            type="button"
            className="absolute inset-0 cursor-move touch-none bg-black/80 outline-2 outline-offset-1 outline-violet hover:bg-black/60 focus-visible:outline-4"
            aria-label={t('documents.box', { number: index + 1 })}
            onPointerDown={(event) => start(event, index)}
            onKeyDown={(event) => onKeyDown(event, index, box)}
          />
          <span
            aria-hidden="true"
            className="absolute -right-2 -bottom-2 size-5 cursor-nwse-resize touch-none rounded-full border-2 border-white bg-violet"
            onPointerDown={(event) => start(event, index, true)}
          />
          <button
            type="button"
            className="absolute -top-3 -right-3 grid size-6 place-items-center rounded-full border-2 border-white bg-black text-white"
            aria-label={t('documents.removeBox', { number: index + 1 })}
            onPointerDown={(event) => event.stopPropagation()}
            onClick={() => onChange(boxes.filter((_, at) => at !== index))}
          >
            <X size={12} aria-hidden="true" />
          </button>
        </div>
      ))}
      {drag?.index === null && (
        <div className="pointer-events-none absolute bg-black/60" style={place(drag.box)} />
      )}
    </div>
  );
}
