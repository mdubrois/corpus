import type { DataSet } from 'dicom-parser';

import { fileError, pictures, type Source } from '../anonymize/source';
import { readDicom, type ImagingSeries } from './dicom';
import { drawFrame } from './pixels';

/** The images of a series, drawn from the disc as they are needed. They become PNG:
 * nothing that is written in the files is copied. */
export function openSeries({ frames }: ImagingSeries): Source {
  // Kept for the next image: a file can hold them all.
  let last: { file: File; data: Promise<DataSet> } | undefined;
  return pictures(frames.length, 'image/png', async (position) => {
    const { file, index } = frames[position]!;
    if (last?.file !== file) last = { file, data: readDicom(file) };
    try {
      return await drawFrame(await last.data, index);
    } catch {
      throw fileError('unreadable_file');
    }
  });
}
