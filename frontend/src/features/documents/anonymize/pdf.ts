import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs';
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url';

import { writePdf, type PdfPage } from './pdfWriter';
import { drawingOn, fileError, toPicture, type Source } from './source';

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

const POINTS_PER_INCH = 72;
/** Enough to read small print, and to recognise it. */
const DOTS_PER_INCH = 200;
const MAX_SIDE = 4000;

export async function openPdf(file: Blob): Promise<Source> {
  const task = pdfjs.getDocument({
    data: await file.arrayBuffer(),
    // Served by this app (see vendorFiles in vite.config.ts), never by a CDN.
    cMapUrl: '/vendor/pdf/cmaps/',
    standardFontDataUrl: '/vendor/pdf/standard_fonts/',
    wasmUrl: '/vendor/pdf/wasm/',
    iccUrl: '/vendor/pdf/iccs/',
    disableFontFace: true, // draws the letters itself: no style to inject in the page
  });
  const document = await task.promise.catch(() => {
    void task.destroy();
    throw fileError('unreadable_file');
  });

  const draw = async (index: number) => {
    const page = await document.getPage(index + 1);
    const size = page.getViewport({ scale: 1 });
    const scale = Math.min(
      DOTS_PER_INCH / POINTS_PER_INCH,
      MAX_SIDE / Math.max(size.width, size.height),
    );
    const viewport = page.getViewport({ scale });
    const { canvas } = drawingOn(viewport.width, viewport.height);
    await page.render({ canvas, viewport }).promise.catch(() => {
      throw fileError('unreadable_file');
    });
    page.cleanup();
    return { canvas, size };
  };

  return {
    kind: 'pdf',
    mimeType: 'application/pdf',
    pageCount: document.numPages,
    page: async (index) => (await draw(index)).canvas,
    anonymize: async (boxesOf, onProgress) => {
      const pages: PdfPage[] = [];
      for (let index = 0; index < document.numPages; index++) {
        const { canvas, size } = await draw(index);
        const { width, height } = canvas;
        const jpeg = await toPicture(canvas, boxesOf(index), 'image/jpeg');
        pages.push({ jpeg, width, height, pageWidth: size.width, pageHeight: size.height });
        onProgress((index + 1) / document.numPages);
      }
      return [writePdf(pages)];
    },
    close: () => void task.destroy(),
  };
}
