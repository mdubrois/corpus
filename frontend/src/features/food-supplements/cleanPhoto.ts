import { drawingOn, fileError, openSource, toPicture } from '../documents/anonymize/source';
import { PART_BYTES } from '../documents/upload';

/** Enough to read small print, and far below the size that the API takes. */
const MAX_SIDE = 2400;

/** A photo drawn again from its pixels, smaller: its hidden details are left behind. */
export async function cleanPhoto(file: File): Promise<Blob> {
  if (!file.type.startsWith('image/')) throw fileError('unsupported_file');
  const source = await openSource([file]);
  try {
    const page = await source.page(0);
    const scale = Math.min(1, MAX_SIDE / Math.max(page.width, page.height));
    const { canvas, context } = drawingOn(page.width * scale, page.height * scale);
    context.fillStyle = '#fff'; // JPEG has no transparency
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(page, 0, 0, canvas.width, canvas.height);
    page.width = page.height = 0; // frees its memory at once
    const photo = await toPicture(canvas, [], 'image/jpeg');
    if (photo.size > PART_BYTES) throw fileError('body_too_large');
    return photo;
  } finally {
    source.close();
  }
}
