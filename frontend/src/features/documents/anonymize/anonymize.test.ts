import { describe, expect, it } from 'vitest';

import { inside, merge } from './boxes';
import { withoutMetadata } from './metadata';
import { writePdf } from './pdfWriter';

const bytes = async (blob: Blob) => new Uint8Array(await blob.arrayBuffer());
const ascii = (text: string) => [...text].map((char) => char.charCodeAt(0));

describe('boxes', () => {
  it('joins those on the same place and keeps the others', () => {
    const box = { x: 0.1, y: 0.1, width: 0.2, height: 0.1 };
    const merged = merge([box, { ...box, x: 0.12 }, { x: 0.7, y: 0.7, width: 0.1, height: 0.1 }]);
    expect(merged).toHaveLength(2);
    expect(merged[0]!.x).toBeCloseTo(0.1);
    expect(merged[0]!.width).toBeCloseTo(0.22);
  });

  it('never leave the page', () => {
    expect(inside({ x: 0.95, y: -1, width: 0.1, height: 2 })).toEqual({
      x: 0.9,
      y: 0,
      width: 0.1,
      height: 1,
    });
  });
});

describe('withoutMetadata', () => {
  it('removes Exif and comments from a JPEG, not its pixels', async () => {
    const segment = (marker: number, content: number[]) => [
      0xff,
      marker,
      0,
      content.length + 2,
      ...content,
    ];
    const jfif = segment(0xe0, ascii('JFIF\0'));
    const scan = [...segment(0xda, [1, 2]), 9, 9, 0xff, 0xd9];
    const picture = new Uint8Array([
      ...[0xff, 0xd8],
      ...jfif,
      ...segment(0xe1, ascii('Exif Marie')),
      ...segment(0xfe, ascii('Marie')),
      ...scan,
    ]);
    const clean = await withoutMetadata(new Blob([picture], { type: 'image/jpeg' }));
    expect([...(await bytes(clean))]).toEqual([0xff, 0xd8, ...jfif, ...scan]);
  });

  it('removes text from a PNG', async () => {
    const chunk = (name: string, content: number[]) => [
      ...[0, 0, 0, content.length],
      ...ascii(name),
      ...content,
      ...[0, 0, 0, 0],
    ];
    const start = [0x89, ...ascii('PNG\r\n\x1a\n')];
    const picture = [start, chunk('IHDR', [1]), chunk('tEXt', ascii('Marie')), chunk('IEND', [])];
    const clean = await withoutMetadata(
      new Blob([new Uint8Array(picture.flat())], { type: 'image/png' }),
    );
    expect([...(await bytes(clean))]).toEqual([picture[0], picture[1], picture[3]].flat());
  });
});

describe('writePdf', () => {
  it('writes a page per picture and a table that points at each object', async () => {
    const page = { width: 10, height: 20, pageWidth: 595, pageHeight: 842 };
    const jpeg = new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xd9])]);
    const pdf = await bytes(
      writePdf([
        { ...page, jpeg },
        { ...page, jpeg },
      ]),
    );
    const text = String.fromCharCode(...pdf);
    expect(text).toContain('/Count 2');
    const table = text.slice(text.indexOf('xref\n'));
    const offsets = [...table.matchAll(/(\d{10}) 00000 n/g)].map(([, offset]) => Number(offset));
    expect(offsets).toHaveLength(8);
    offsets.forEach((offset, index) =>
      expect(text.slice(offset)).toMatch(new RegExp(`^${index + 1} 0 obj`)),
    );
    expect(text).toContain(`startxref\n${text.indexOf('xref\n')}\n`);
  });
});
