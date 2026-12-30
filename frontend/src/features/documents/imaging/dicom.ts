import { parseDicom, type DataSet } from 'dicom-parser';

import { fileError, MAX_IMAGES } from '../anonymize/source';
import { canDecode, PIXELS } from './pixels';

/** Enough for what comes before the pixels of most images. A disc is slow to read. */
const HEADER_BYTES = 64 * 1024;

export interface Frame {
  file: File;
  /** Position in the file, which can hold several images. */
  index: number;
}

/** Images taken together. What is written here comes from the disc: it can identify the
 * patient, and stays on the device. */
export interface ImagingSeries {
  id: string;
  /** Code of the kind of test: MR, CT, US… */
  modality: string;
  study: string;
  description: string;
  /** ISO day of the test. */
  day: string | null;
  patient: { name: string; birthDate: string | null };
  /** In order, at most what a document can hold. */
  frames: Frame[];
  /** A longer series is cut into several. */
  part: number;
  parts: number;
}

/** A text of the file, in the characters it says it is written in. */
function text(data: DataSet, tag: string): string {
  const element = data.elements[tag];
  if (!element) return '';
  const isUtf8 = data.string('x00080005')?.includes('192');
  const bytes = data.byteArray.subarray(element.dataOffset, element.dataOffset + element.length);
  return new TextDecoder(isUtf8 ? 'utf-8' : 'windows-1252')
    .decode(bytes as Uint8Array)
    .replaceAll('\0', '')
    .trim();
}

function day(data: DataSet, tag: string): string | null {
  const [, ...parts] = /^(\d{4})\.?(\d{2})\.?(\d{2})$/.exec(text(data, tag)) ?? [];
  return parts.length ? parts.join('-') : null;
}

const readBytes = async (file: Blob) => new Uint8Array(await file.arrayBuffer());

/** The whole file. */
export async function readDicom(file: File): Promise<DataSet> {
  try {
    return parseDicom(await readBytes(file));
  } catch {
    throw fileError('unreadable_file');
  }
}

/** What comes before the pixels. Null if it is not a DICOM file. */
async function readHeader(file: File): Promise<DataSet | null> {
  const start = await readBytes(file.slice(0, HEADER_BYTES));
  if (String.fromCharCode(...start.subarray(128, 132)) !== 'DICM') return null;
  try {
    const header = parseDicom(start, { untilTag: PIXELS });
    if (header.elements[PIXELS] || file.size <= HEADER_BYTES) return header;
  } catch {
    // Cut in the middle of something: read it all.
  }
  return parseDicom(await readBytes(file), { untilTag: PIXELS });
}

interface Found extends Omit<ImagingSeries, 'frames' | 'part' | 'parts'> {
  images: { frame: Frame; number: number }[];
}

/** Find the series of images among the files of a disc, whatever their names. Reads one
 * file at a time: a disc is slower when it has to jump between them. */
export async function findSeries(
  files: File[],
  onProgress: (done: number) => void,
  signal: AbortSignal,
): Promise<{ series: ImagingSeries[]; unreadable: number }> {
  const found = new Map<string, Found>();
  let unreadable = 0;
  for (const [position, file] of files.entries()) {
    signal.throwIfAborted();
    onProgress(position / files.length);
    let header: DataSet | null;
    try {
      header = await readHeader(file);
    } catch {
      unreadable++;
      continue;
    }
    // Discs also have a viewer, an index, and reports without images.
    if (!header?.elements[PIXELS]) continue;
    if (!canDecode(header)) {
      unreadable++;
      continue;
    }
    const id = text(header, 'x0020000e') || file.webkitRelativePath || file.name;
    let series = found.get(id);
    if (!series) {
      series = {
        id,
        modality: text(header, 'x00080060'),
        study: text(header, 'x00081030'),
        description: text(header, 'x0008103e'),
        day: day(header, 'x00080020'),
        patient: {
          name: text(header, 'x00100010').replace(/[\^=]+/g, ' '),
          birthDate: day(header, 'x00100030'),
        },
        images: [],
      };
      found.set(id, series);
    }
    const number = header.intString('x00200013') ?? 0;
    const count = header.intString('x00280008') || 1;
    for (let index = 0; index < count; index++)
      series.images.push({ frame: { file, index }, number });
  }
  return { series: [...found.values()].flatMap(split), unreadable };
}

function split({ images, ...series }: Found): ImagingSeries[] {
  const order = new Intl.Collator(undefined, { numeric: true });
  const frames = images
    .sort(
      (a, b) =>
        a.number - b.number ||
        order.compare(a.frame.file.name, b.frame.file.name) ||
        a.frame.index - b.frame.index,
    )
    .map(({ frame }) => frame);
  const parts = Math.ceil(frames.length / MAX_IMAGES);
  return Array.from({ length: parts }, (_, part) => ({
    ...series,
    id: `${series.id}/${part}`,
    frames: frames.slice(part * MAX_IMAGES, (part + 1) * MAX_IMAGES),
    part: part + 1,
    parts,
  }));
}
