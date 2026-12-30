import {
  createJPEGBasicOffsetTable,
  readEncapsulatedImageFrame,
  readEncapsulatedPixelDataFromFragments,
  type DataSet,
} from 'dicom-parser';

import { drawingOn, fileError } from '../anonymize/source';

export const PIXELS = 'x7fe00010';

type Compression = 'none' | 'rle' | 'jpeg' | 'jpeg-lossless' | 'jpeg-ls' | 'jpeg-2000';

/** The ways to write the pixels that the app reads, by transfer syntax. */
const COMPRESSIONS: Record<string, Compression> = {
  '1.2.840.10008.1.2': 'none',
  '1.2.840.10008.1.2.1': 'none',
  '1.2.840.10008.1.2.2': 'none', // big endian
  '1.2.840.10008.1.2.5': 'rle',
  '1.2.840.10008.1.2.4.50': 'jpeg',
  '1.2.840.10008.1.2.4.51': 'jpeg',
  '1.2.840.10008.1.2.4.57': 'jpeg-lossless',
  '1.2.840.10008.1.2.4.70': 'jpeg-lossless',
  '1.2.840.10008.1.2.4.80': 'jpeg-ls',
  '1.2.840.10008.1.2.4.81': 'jpeg-ls',
  '1.2.840.10008.1.2.4.90': 'jpeg-2000',
  '1.2.840.10008.1.2.4.91': 'jpeg-2000',
};
const BIG_ENDIAN = '1.2.840.10008.1.2.2';
const GREY = ['MONOCHROME1', 'MONOCHROME2'];
const COLOR = ['RGB', 'YBR_FULL', 'YBR_FULL_422', 'YBR_ICT', 'YBR_RCT'];

/** How the pixels of a file are written. */
function layoutOf(data: DataSet) {
  const syntax = data.string('x00020010') ?? '';
  const bitsAllocated = data.uint16('x00280100') ?? 0;
  const bitsStored = data.uint16('x00280101') || bitsAllocated;
  return {
    compression: COMPRESSIONS[syntax],
    bigEndian: syntax === BIG_ENDIAN,
    height: data.uint16('x00280010') ?? 0,
    width: data.uint16('x00280011') ?? 0,
    channels: data.uint16('x00280002') ?? 1,
    photometric: data.string('x00280004') ?? '',
    /** One colour after the other, instead of one pixel after the other. */
    planar: data.uint16('x00280006') === 1,
    bitsAllocated,
    bitsStored,
    highBit: data.uint16('x00280102') ?? bitsStored - 1,
    signed: data.uint16('x00280103') === 1,
  };
}
export type Layout = ReturnType<typeof layoutOf>;

/** Whether the app can show the images of a file. */
export function canDecode(data: DataSet): boolean {
  const { compression, photometric, channels, bitsAllocated, bitsStored, width, height } =
    layoutOf(data);
  if (!compression || !width || !height) return false;
  // Browsers only read JPEG with 8 bits.
  if (compression === 'jpeg' && bitsStored !== 8) return false;
  if (channels === 1) return GREY.includes(photometric) && [8, 16].includes(bitsAllocated);
  const isPacked = compression === 'none' && photometric === 'YBR_FULL_422';
  return channels === 3 && bitsAllocated === 8 && COLOR.includes(photometric) && !isPacked;
}

/** The bytes of one image, still compressed if they are in the file. */
function frameBytes(data: DataSet, layout: Layout, index: number): Uint8Array<ArrayBuffer> {
  const element = data.elements[PIXELS];
  if (!element) throw fileError('unreadable_file');
  // Copied: decoders want a buffer of their own, and two bytes to be aligned.
  if (layout.compression === 'none') {
    const { width, height, channels, bitsAllocated } = layout;
    const size = (width * height * channels * bitsAllocated) / 8;
    const start = element.dataOffset + index * size;
    if (index * size + size > element.length) throw fileError('unreadable_file');
    return new Uint8Array(data.byteArray.subarray(start, start + size));
  }
  const fragments = element.fragments?.length ?? 0;
  const frames = data.intString('x00280008') || 1;
  if (element.basicOffsetTable?.length)
    return new Uint8Array(readEncapsulatedImageFrame(data, element, index));
  if (frames === 1)
    return new Uint8Array(readEncapsulatedPixelDataFromFragments(data, element, 0, fragments));
  if (frames === fragments)
    return new Uint8Array(readEncapsulatedPixelDataFromFragments(data, element, index));
  const table = createJPEGBasicOffsetTable(data, element);
  return new Uint8Array(readEncapsulatedImageFrame(data, element, index, table));
}

/** One colour after the other, to one pixel after the other. */
function interleave(planes: Uint8Array, channels: number): Uint8Array<ArrayBuffer> {
  const size = planes.length / channels;
  const pixels = new Uint8Array(planes.length);
  for (let channel = 0; channel < channels; channel++)
    for (let at = 0; at < size; at++)
      pixels[at * channels + channel] = planes[channel * size + at]!;
  return pixels;
}

/** Run lengths: each byte of the samples has its own segment, the highest first. */
export function decodeRle(data: Uint8Array, layout: Layout): Uint8Array<ArrayBuffer> {
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const bytes = layout.bitsAllocated / 8;
  const step = bytes * layout.channels;
  const pixels = new Uint8Array(layout.width * layout.height * step);
  const segments = view.getUint32(0, true);
  if (segments !== step) throw fileError('unreadable_file');
  for (let segment = 0; segment < segments; segment++) {
    let from = view.getUint32(4 + segment * 4, true);
    const end = segment + 1 < segments ? view.getUint32(8 + segment * 4, true) : data.length;
    let to = Math.floor(segment / bytes) * bytes + (bytes - 1 - (segment % bytes));
    while (from < end && to < pixels.length) {
      const code = view.getInt8(from++);
      if (code === -128) continue;
      const isRun = code < 0;
      for (let left = isRun ? 1 - code : code + 1; left > 0 && to < pixels.length; left--) {
        pixels[to] = data[from]!;
        to += step;
        if (!isRun) from++;
      }
      if (isRun) from++;
    }
  }
  return pixels;
}

// Loaded when the first image that needs them is opened. Served by this app.
let jpeg2000: Promise<new () => WasmDecoder> | undefined;
let jpegLs: Promise<new () => WasmDecoder> | undefined;

const loadJpeg2000 = async () => {
  const [{ default: load }, { default: url }] = await Promise.all([
    import('@cornerstonejs/codec-openjpeg/decodewasmjs'),
    import('@cornerstonejs/codec-openjpeg/decodewasm?url'),
  ]);
  return (await load({ locateFile: () => url })).J2KDecoder;
};
const loadJpegLs = async () => {
  const [{ default: load }, { default: url }] = await Promise.all([
    import('@cornerstonejs/codec-charls/decodewasmjs'),
    import('@cornerstonejs/codec-charls/decodewasm?url'),
  ]);
  return (await load({ locateFile: () => url })).JpegLSDecoder;
};

function decodeWith(Decoder: new () => WasmDecoder, data: Uint8Array, channels: number) {
  const decoder = new Decoder();
  try {
    decoder.getEncodedBuffer(data.length).set(data);
    decoder.decode();
    const pixels = new Uint8Array(decoder.getDecodedBuffer()); // copied out of its memory
    const isPlanar = channels > 1 && decoder.getInterleaveMode?.() === 0;
    return isPlanar ? interleave(pixels, channels) : pixels;
  } finally {
    decoder.delete();
  }
}

async function decode(data: Uint8Array<ArrayBuffer>, layout: Layout) {
  switch (layout.compression) {
    case 'rle':
      return decodeRle(data, layout);
    case 'jpeg-lossless': {
      const { Decoder } = await import('jpeg-lossless-decoder-js');
      return new Uint8Array(new Decoder().decompress(data.buffer, 0, data.length));
    }
    case 'jpeg-2000':
      return decodeWith(await (jpeg2000 ??= loadJpeg2000()), data, layout.channels);
    case 'jpeg-ls':
      return decodeWith(await (jpegLs ??= loadJpegLs()), data, layout.channels);
    default:
      return layout.planar ? interleave(data, layout.channels) : data;
  }
}

/** The samples as numbers, without the bits that are not part of them. */
export function toSamples(bytes: Uint8Array, layout: Layout): Int32Array {
  const { bitsAllocated, bitsStored, highBit, signed, bigEndian } = layout;
  const width = bitsAllocated / 8;
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const below = Math.max(0, highBit + 1 - bitsStored);
  const unused = 32 - bitsStored;
  return Int32Array.from({ length: Math.floor(bytes.length / width) }, (_, at) => {
    const raw = width === 1 ? bytes[at]! : view.getUint16(at * 2, !bigEndian);
    const moved = (raw >> below) << unused;
    return signed ? moved >> unused : moved >>> unused;
  });
}

/** How to turn samples into shades of grey. */
export interface Contrast {
  slope: number;
  intercept: number;
  /** Middle and width of the values that are shown. Null: all of them. */
  window: { center: number; width: number } | null;
  inverted: boolean;
}

/** A number about an image. Files with several images have it in groups: those of the
 * image first, then those shared by all. */
function numberOf(data: DataSet, index: number, group: string, tag: string) {
  const own = data.elements.x52009230?.items?.[index]?.dataSet;
  const shared = data.elements.x52009229?.items?.[0]?.dataSet;
  const holders = [own, shared].map((set) => set?.elements[group]?.items?.[0]?.dataSet);
  for (const holder of [...holders, data]) {
    const value = holder?.floatString(tag);
    if (value !== undefined && Number.isFinite(value)) return value;
  }
}

export function contrastOf(data: DataSet, index: number): Contrast {
  const center = numberOf(data, index, 'x00289132', 'x00281050');
  const width = numberOf(data, index, 'x00289132', 'x00281051');
  return {
    slope: numberOf(data, index, 'x00289145', 'x00281053') ?? 1,
    intercept: numberOf(data, index, 'x00289145', 'x00281052') ?? 0,
    window: center !== undefined && width !== undefined && width >= 1 ? { center, width } : null,
    inverted: data.string('x00280004') === 'MONOCHROME1',
  };
}

/** Shades of grey, as the file asks to show them (DICOM PS3.3 C.11.2.1.2). */
export function greyToRgba(samples: Int32Array, contrast: Contrast) {
  const { slope, intercept, window, inverted } = contrast;
  let low = Infinity;
  let high = -Infinity;
  if (window) {
    low = window.center - 0.5 - (window.width - 1) / 2;
    high = low + window.width - 1;
  } else
    for (const sample of samples) {
      const value = sample * slope + intercept;
      if (value < low) low = value;
      if (value > high) high = value;
    }
  const range = Math.max(high - low, Number.EPSILON);
  const rgba = new Uint8ClampedArray(samples.length * 4);
  samples.forEach((sample, at) => {
    const shade = ((sample * slope + intercept - low) / range) * 255;
    // Clamped before it is inverted, and rounded by the array.
    rgba.fill(inverted ? 255 - Math.min(Math.max(shade, 0), 255) : shade, at * 4, at * 4 + 3);
    rgba[at * 4 + 3] = 255;
  });
  return rgba;
}

export function colorToRgba(pixels: Uint8Array, isYbr: boolean) {
  const count = Math.floor(pixels.length / 3);
  const rgba = new Uint8ClampedArray(count * 4);
  for (let at = 0; at < count; at++) {
    const [a, b, c] = [pixels[at * 3]!, pixels[at * 3 + 1]!, pixels[at * 3 + 2]!];
    const [blue, red] = [b - 128, c - 128];
    rgba.set(
      isYbr
        ? [a + 1.402 * red, a - 0.344136 * blue - 0.714136 * red, a + 1.772 * blue, 255]
        : [a, b, c, 255],
      at * 4,
    );
  }
  return rgba;
}

/** Draw one image of a file, with the contrast it asks for. */
export async function drawFrame(data: DataSet, index: number): Promise<ImageBitmap> {
  const layout = layoutOf(data);
  const { width, height, channels } = layout;
  const bytes = frameBytes(data, layout, index);
  let rgba: Uint8ClampedArray<ArrayBuffer>;
  if (layout.compression === 'jpeg') {
    const picture = await createImageBitmap(new Blob([bytes], { type: 'image/jpeg' }));
    if (channels > 1) return picture;
    const { canvas, context } = drawingOn(width, height);
    context.drawImage(picture, 0, 0);
    picture.close();
    const shown = context.getImageData(0, 0, width, height).data;
    canvas.width = canvas.height = 0; // frees its memory at once
    const grey = Uint8Array.from({ length: width * height }, (_, at) => shown[at * 4]!);
    rgba = greyToRgba(toSamples(grey, { ...layout, bitsAllocated: 8 }), contrastOf(data, index));
  } else {
    const pixels = await decode(bytes, layout);
    rgba =
      channels > 1
        ? colorToRgba(pixels, layout.photometric.startsWith('YBR_FULL'))
        : greyToRgba(toSamples(pixels, layout), contrastOf(data, index));
  }
  if (rgba.length !== width * height * 4) throw fileError('unreadable_file');
  return createImageBitmap(new ImageData(rgba, width, height));
}
