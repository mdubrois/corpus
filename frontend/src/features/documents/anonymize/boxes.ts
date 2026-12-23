/** An area to hide. Fractions of the page, from 0 to 1, so that it fits any scale. */
export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

const clamp = (value: number, max: number) => Math.min(Math.max(value, 0), max);

/** The same box, kept inside the page. */
export function inside(box: Box): Box {
  const width = clamp(box.width, 1);
  const height = clamp(box.height, 1);
  return { x: clamp(box.x, 1 - width), y: clamp(box.y, 1 - height), width, height };
}

const right = (box: Box) => box.x + box.width;
const bottom = (box: Box) => box.y + box.height;

export function around(a: Box, b: Box): Box {
  const x = Math.min(a.x, b.x);
  const y = Math.min(a.y, b.y);
  return {
    x,
    y,
    width: Math.max(right(a), right(b)) - x,
    height: Math.max(bottom(a), bottom(b)) - y,
  };
}

const area = (box: Box) => box.width * box.height;

function overlap(a: Box, b: Box): number {
  const width = Math.min(right(a), right(b)) - Math.max(a.x, b.x);
  const height = Math.min(bottom(a), bottom(b)) - Math.max(a.y, b.y);
  return Math.max(width, 0) * Math.max(height, 0);
}

/** One box for those that cover mostly the same area, which many images give. Nothing
 * that was covered stops being so. */
export function merge(boxes: Box[]): Box[] {
  const merged: Box[] = [];
  for (const box of boxes) {
    const same = merged.findIndex(
      (other) => overlap(box, other) > 0.5 * Math.min(area(box), area(other)),
    );
    const other = merged[same];
    if (other) merged[same] = around(other, box);
    else merged.push(box);
  }
  return merged;
}

type Context = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

/** Paint the boxes over the picture: what was there is gone. */
export function paint(context: Context, boxes: Box[], width: number, height: number): void {
  context.fillStyle = '#000';
  for (const box of boxes) {
    const x = Math.floor(box.x * width);
    const y = Math.floor(box.y * height);
    context.fillRect(x, y, Math.ceil(right(box) * width) - x, Math.ceil(bottom(box) * height) - y);
  }
}
