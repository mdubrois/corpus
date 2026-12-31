import { parseDicom } from 'dicom-parser';
import { describe, expect, it } from 'vitest';

import { dicomFile, sequence, type Tags } from '../../../../tests/dicom';
import { findSeries } from './dicom';
import {
  canDecode,
  colorToRgba,
  contrastOf,
  decodeRle,
  greyToRgba,
  toSamples,
  type Layout,
} from './pixels';

const find = (...files: File[]) => findSeries(files, () => {}, new AbortController().signal);
const numbers = (frames: { file: File }[]) => frames.map(({ file }) => file.name);

describe('findSeries', () => {
  it('groups the images by series, in order, whatever the names of the files', async () => {
    const other = { '0020000e': 'series-2', '0008103e': 'T2' };
    const { series, unreadable } = await find(
      dicomFile('c', { '00200013': '10' }),
      dicomFile('a', { '00200013': '9' }),
      dicomFile('b', other),
      new File(['MZ not an image'], 'VIEWER.EXE'),
    );
    expect(unreadable).toBe(0);
    expect(series.map(({ frames }) => numbers(frames))).toEqual([['a', 'c'], ['b']]);
    expect(series[0]).toMatchObject({
      modality: 'MR',
      study: 'Genou',
      day: '2024-03-12',
      patient: { name: 'LEFÈVRE MARIE', birthDate: '1985-03-07' },
    });
  });

  it('ignores reports, and counts the images it cannot read', async () => {
    const mpeg = { '00020010': '1.2.840.10008.1.2.4.100' };
    const found = await find(dicomFile('sr', {}, null), dicomFile('video', mpeg));
    expect(found).toEqual({ series: [], unreadable: 1 });
  });

  it('reads the images that share a file, and cuts what is too long', async () => {
    const { series } = await find(dicomFile('all', { '00280008': '501' }));
    expect(series.map(({ part, parts, frames }) => [part, parts, frames.length])).toEqual([
      [1, 2, 500],
      [2, 2, 1],
    ]);
    expect(series[1]!.frames[0]!.index).toBe(500);
  });

  it('reads a file whose description is longer than its first bytes', async () => {
    const { series } = await find(dicomFile('long', { '00204000': 'x'.repeat(70_000) }));
    expect(series).toHaveLength(1);
  });

  it('stops when it is no longer wanted', async () => {
    const controller = new AbortController();
    controller.abort();
    await expect(findSeries([dicomFile('a')], () => {}, controller.signal)).rejects.toThrow();
  });
});

const layout: Layout = {
  compression: 'none',
  bigEndian: false,
  width: 2,
  height: 1,
  channels: 1,
  photometric: 'MONOCHROME2',
  planar: false,
  bitsAllocated: 16,
  bitsStored: 12,
  highBit: 11,
  signed: false,
};
const plain = { slope: 1, intercept: 0, window: null, inverted: false };
const shades = (rgba: Uint8ClampedArray) => [...rgba].filter((_, at) => at % 4 === 0);

describe('pixels', () => {
  it('drops the bits that are not part of the samples', () => {
    const bytes = new Uint8Array([0xff, 0xff, 0x01, 0xf0]);
    expect([...toSamples(bytes, layout)]).toEqual([4095, 1]);
    expect([...toSamples(bytes, { ...layout, signed: true })]).toEqual([-1, 1]);
    expect([...toSamples(new Uint8Array([0, 5]), { ...layout, bigEndian: true })]).toEqual([5]);
  });

  it('shows the values asked for, once scaled', () => {
    const window = { center: 0.5, width: 256 };
    const samples = Int32Array.of(-500, 0, 500);
    expect(shades(greyToRgba(samples, { ...plain, window }))).toEqual([0, 128, 255]);
    const low = greyToRgba(samples, { ...plain, window, inverted: true });
    expect(shades(low)).toEqual([255, 128, 0]);
    expect(shades(greyToRgba(samples, { ...plain, intercept: 7 }))).toEqual([0, 128, 255]);
    expect([...low].filter((_, at) => at % 4 === 3)).toEqual([255, 255, 255]);
  });

  it('is not lost on an image with a single value', () => {
    expect(shades(greyToRgba(Int32Array.of(3, 3), plain))).toEqual([0, 0]);
  });

  it('turns colours into those of a screen', () => {
    expect([...colorToRgba(new Uint8Array([1, 2, 3]), false)]).toEqual([1, 2, 3, 255]);
    expect([...colorToRgba(new Uint8Array([76, 85, 255]), true)]).toEqual([254, 0, 0, 255]);
  });

  it('expands run lengths, the highest byte first', () => {
    const header = new Uint8Array(64);
    new DataView(header.buffer).setUint32(0, 2, true);
    new DataView(header.buffer).setUint32(4, 64, true);
    new DataView(header.buffer).setUint32(8, 66, true);
    // 0x01 twice, then 0x02 and 0x03 as they are.
    const data = new Uint8Array([...header, 0xff, 1, 1, 2, 3]);
    expect([...decodeRle(data, layout)]).toEqual([2, 1, 3, 1]);
  });

  const parse = async (tags: Tags) =>
    parseDicom(new Uint8Array(await dicomFile('a', tags).arrayBuffer()));

  it('reads the contrast of each image, then the one they share', async () => {
    const window = (center: string) =>
      sequence({ '00289132': sequence({ '00281050': center, '00281051': '10' }) });
    const data = await parse({
      '00281053': '2',
      '52009229': window('40'),
      '52009230': new Uint8Array([...window('50'), ...sequence({ '00200013': '1' })]),
    });
    expect(contrastOf(data, 0)).toMatchObject({ slope: 2, window: { center: 50, width: 10 } });
    expect(contrastOf(data, 1).window).toEqual({ center: 40, width: 10 });
  });

  it('refuses what would be shown wrong', async () => {
    expect(canDecode(await parse({}))).toBe(true);
    expect(canDecode(await parse({ '00280004': 'PALETTE COLOR' }))).toBe(false);
    expect(canDecode(await parse({ '00020010': '1.2.840.10008.1.2.4.51' }))).toBe(false);
  });
});
