import { createWorker, OEM, PSM, type Worker } from 'tesseract.js';

import type { Box } from './boxes';
import { findIdentity, type Identity, type Line } from './identity';
import { drawingOn, type Source } from './source';

const MAX_WORKERS = 4;
/** Small text, like that of a scanner, is recognised better once enlarged. */
const MIN_SIDE = 1600;

/** Everything is served by this app (see vendorFiles in vite.config.ts): the pictures
 * stay on the device, and no other site learns that they are read. */
const startWorker = () =>
  createWorker(['fra', 'eng'], OEM.LSTM_ONLY, {
    workerPath: '/vendor/ocr/worker.min.js',
    corePath: '/vendor/ocr/tesseract-core-simd-lstm.wasm.js',
    langPath: '/vendor/ocr',
    workerBlobURL: false,
    cacheMethod: 'none', // nothing in the storage of the browser
  });

async function read(worker: Worker, page: HTMLCanvasElement): Promise<Line[]> {
  const scale = Math.max(1, Math.min(4, MIN_SIDE / Math.max(page.width, page.height)));
  const { canvas, context } = drawingOn(page.width * scale, page.height * scale);
  context.drawImage(page, 0, 0, canvas.width, canvas.height);
  const { width, height } = canvas;
  const { data } = await worker.recognize(canvas, {}, { text: false, blocks: true });
  canvas.width = canvas.height = 0;
  return (data.blocks ?? [])
    .flatMap((block) => block.paragraphs)
    .flatMap((paragraph) => paragraph.lines)
    .map(({ words }) =>
      words.map(({ text, bbox }) => ({
        text,
        box: {
          x: bbox.x0 / width,
          y: bbox.y0 / height,
          width: (bbox.x1 - bbox.x0) / width,
          height: (bbox.y1 - bbox.y0) / height,
        },
      })),
    );
}

/** Reads the words of pages and where they are, to make them selectable. */
export async function openReader() {
  const worker = await startWorker();
  await worker.setParameters({ tessedit_pageseg_mode: PSM.AUTO });
  return {
    read: (page: HTMLCanvasElement) => read(worker, page),
    close: () => void worker.terminate(),
  };
}

/** Read every page, none is left out, and find what identifies the user on each. */
export async function detect(
  source: Source,
  identity: Identity,
  onProgress: (done: number) => void,
  signal: AbortSignal,
): Promise<Box[][]> {
  const cores = Math.ceil((navigator.hardwareConcurrency || 2) / 2);
  const count = Math.min(MAX_WORKERS, cores, source.pageCount);
  const found: Box[][] = [];
  let next = 0;
  let done = 0;
  const run = async () => {
    const worker = await startWorker();
    try {
      // Pages of a report have blocks of text; images have a few words here and there.
      const mode = source.kind === 'pdf' ? PSM.AUTO : PSM.SPARSE_TEXT;
      await worker.setParameters({ tessedit_pageseg_mode: mode });
      while (next < source.pageCount && !signal.aborted) {
        const index = next++;
        const page = await source.page(index);
        found[index] = findIdentity(await read(worker, page), identity);
        page.width = page.height = 0; // frees its memory at once
        onProgress(++done / source.pageCount);
      }
    } catch (error) {
      next = source.pageCount; // the others stop too
      throw error;
    } finally {
      await worker.terminate();
    }
  };
  await Promise.all(Array.from({ length: count }, run));
  return found;
}
