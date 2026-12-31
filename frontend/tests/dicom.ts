/** Made-up DICOM files. Nothing in them comes from a patient. */

export type Tags = Record<string, string | number | Uint8Array>;

const BASE: Tags = {
  '00020010': '1.2.840.10008.1.2.1',
  '00080005': 'ISO_IR 100',
  '00080020': '20240312',
  '00080060': 'MR',
  '00081030': 'Genou',
  '0008103e': 'T1',
  '00100010': 'LEFÈVRE^MARIE',
  '00100030': '19850307',
  '0020000e': 'series-1',
  '00200013': '1',
  '00280002': 1,
  '00280004': 'MONOCHROME2',
  '00280010': 1,
  '00280011': 2,
  '00280100': 16,
  '00280101': 12,
  '00280102': 11,
  '00280103': 0,
};

const latin = (text: string) => Uint8Array.from(text, (char) => char.charCodeAt(0));

/** Explicit VR, little endian: a number is US, bytes are SQ, or OW for the pixels. */
function element(tag: string, value: Tags[string]): number[] {
  const isBytes = value instanceof Uint8Array;
  const vr = typeof value === 'number' ? 'US' : !isBytes ? 'UT' : tag === '7fe00010' ? 'OW' : 'SQ';
  const text = typeof value === 'string' ? value.padEnd(value.length + (value.length % 2)) : '';
  const bytes =
    typeof value === 'number' ? [value & 255, value >> 8] : isBytes ? [...value] : [...latin(text)];
  const number = (size: number, amount: number) =>
    Array.from({ length: size }, (_, at) => (amount >>> (8 * at)) & 255);
  return [
    ...number(2, parseInt(tag.slice(0, 4), 16)),
    ...number(2, parseInt(tag.slice(4), 16)),
    ...latin(vr),
    ...(vr === 'US' ? number(2, bytes.length) : [0, 0, ...number(4, bytes.length)]),
    ...bytes,
  ];
}

const elements = (tags: Tags) =>
  Object.keys(tags)
    .sort()
    .flatMap((tag) => element(tag, tags[tag]!));

/** An item of a sequence. */
export function sequence(tags: Tags): Uint8Array {
  const content = elements(tags);
  const size = [0, 8, 16, 24].map((shift) => (content.length >>> shift) & 255);
  return new Uint8Array([0xfe, 0xff, 0x00, 0xe0, ...size, ...content]);
}

export function dicomFile(
  name: string,
  tags: Tags = {},
  pixels: Uint8Array | null = new Uint8Array(4),
): File {
  const all = { ...BASE, ...tags, ...(pixels && { '7fe00010': pixels }) };
  return new File([new Uint8Array(128), 'DICM', new Uint8Array(elements(all))], name);
}
