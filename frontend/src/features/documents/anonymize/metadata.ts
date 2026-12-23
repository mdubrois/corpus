/** Some browsers add details to the pictures they write (Exif on Safari). They are taken
 * out here, and the backend refuses a picture that still has some. */

const PNG_KEPT = new Set(
  'IHDR PLTE IDAT IEND tRNS sRGB gAMA cHRM iCCP pHYs sBIT cICP bKGD'.split(' '),
);
/** JFIF, colour profile and Adobe colour transform. */
const JPEG_KEPT = new Set([0xe0, 0xe2, 0xee]);

function stripPng(data: Uint8Array<ArrayBuffer>): Blob {
  const view = new DataView(data.buffer);
  const kept = [data.subarray(0, 8)];
  for (let at = 8; at + 12 <= data.length;) {
    const end = at + 12 + view.getUint32(at);
    const name = String.fromCharCode(...data.subarray(at + 4, at + 8));
    if (PNG_KEPT.has(name)) kept.push(data.subarray(at, end));
    at = end;
  }
  return new Blob(kept, { type: 'image/png' });
}

function stripJpeg(data: Uint8Array<ArrayBuffer>): Blob {
  const view = new DataView(data.buffer);
  const kept = [data.subarray(0, 2)];
  let at = 2;
  while (at + 4 <= data.length && data[at] === 0xff && data[at + 1] !== 0xda) {
    const marker = view.getUint8(at + 1);
    const end = at + 2 + view.getUint16(at + 2);
    const details = (marker >= 0xe0 && marker <= 0xef && !JPEG_KEPT.has(marker)) || marker === 0xfe;
    if (!details) kept.push(data.subarray(at, end));
    at = end;
  }
  kept.push(data.subarray(at)); // the pixels
  return new Blob(kept, { type: 'image/jpeg' });
}

export async function withoutMetadata(image: Blob): Promise<Blob> {
  const data = new Uint8Array(await image.arrayBuffer());
  return image.type === 'image/png' ? stripPng(data) : stripJpeg(data);
}
