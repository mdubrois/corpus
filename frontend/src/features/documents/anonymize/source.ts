import { ApiError } from '../../../shared/api/client';
import type { DocumentRequest } from '../../../shared/api/types';
import type { DocumentKind } from '../documentType';
import { paint, type Box } from './boxes';
import { withoutMetadata } from './metadata';

/** A chosen file, or image sequence, opened on this device. */
export interface Source {
  kind: DocumentKind;
  /** What it becomes once anonymised. */
  mimeType: DocumentRequest['mime_type'];
  /** Images, or pages of a PDF. */
  pageCount: number;
  page: (index: number) => Promise<HTMLCanvasElement>;
  /** Rewrite everything from its pixels, with the boxes painted on them. */
  anonymize: (
    boxesOf: (index: number) => Box[],
    onProgress: (done: number) => void,
  ) => Promise<Blob[]>;
  close: () => void;
}

export const MAX_IMAGES = 500;
/** What every browser can draw, phones included. */
const MAX_PIXELS = 16_000_000;

/** An error of a file, told like those of the API. */
export const fileError = (code: string) => new ApiError(0, code);

export function drawingOn(width: number, height: number) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(width));
  canvas.height = Math.max(1, Math.round(height));
  const context = canvas.getContext('2d');
  if (!context) throw fileError('unreadable_file');
  return { canvas, context };
}

export async function toPicture(
  canvas: HTMLCanvasElement,
  boxes: Box[],
  type: 'image/jpeg' | 'image/png',
): Promise<Blob> {
  paint(canvas.getContext('2d')!, boxes, canvas.width, canvas.height);
  const picture = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, type, 0.92));
  canvas.width = canvas.height = 0; // frees its memory at once
  if (picture?.type !== type) throw fileError('unreadable_file');
  return withoutMetadata(picture);
}

/** Images that become a document together, each opened when it is needed. */
export function pictures(
  count: number,
  type: 'image/jpeg' | 'image/png',
  open: (index: number) => Promise<ImageBitmap>,
): Source {
  const page = async (index: number) => {
    const image = await open(index);
    const scale = Math.min(1, Math.sqrt(MAX_PIXELS / (image.width * image.height)));
    const { canvas, context } = drawingOn(image.width * scale, image.height * scale);
    if (type === 'image/jpeg') {
      context.fillStyle = '#fff'; // JPEG has no transparency
      context.fillRect(0, 0, canvas.width, canvas.height);
    }
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    image.close();
    return canvas;
  };
  return {
    kind: count > 1 ? 'sequence' : 'image',
    mimeType: type,
    pageCount: count,
    page,
    anonymize: async (boxesOf, onProgress) => {
      const done: Blob[] = [];
      for (let index = 0; index < count; index++) {
        done.push(await toPicture(await page(index), boxesOf(index), type));
        onProgress((index + 1) / count);
      }
      return done;
    },
    close: () => {},
  };
}

function openImages(files: File[]): Source {
  const type = files.every((file) => file.type === 'image/png') ? 'image/png' : 'image/jpeg';
  // Turned as its Exif data says, which is lost afterwards.
  return pictures(files.length, type, (index) =>
    createImageBitmap(files[index]!).catch(() => {
      throw fileError('unreadable_file');
    }),
  );
}

/** Open one file, or the images of a sequence. The library for PDF is only
 * loaded when needed. */
export async function openSource(files: File[]): Promise<Source> {
  const [file] = files;
  if (files.length > MAX_IMAGES) throw fileError('document_too_large');
  if (files.every(({ type }) => type.startsWith('image/') && type !== 'image/svg+xml'))
    return openImages(files);
  if (files.length === 1 && file?.type === 'application/pdf')
    return (await import('./pdf')).openPdf(file);
  throw fileError('unsupported_file');
}
