export interface PdfPage {
  jpeg: Blob;
  /** Pixels of the picture. */
  width: number;
  height: number;
  /** Size of the page, in points. */
  pageWidth: number;
  pageHeight: number;
}

/** A PDF whose pages are pictures: no text, font, form, link nor author can be left in
 * it, since none is ever written. */
export function writePdf(pages: PdfPage[]): Blob {
  const parts: BlobPart[] = [];
  const offsets: number[] = [];
  let length = 0;
  const write = (part: string | Blob) => {
    parts.push(part);
    length += typeof part === 'string' ? part.length : part.size; // ASCII only
  };
  const object = (number: number, ...content: (string | Blob)[]) => {
    offsets[number] = length;
    write(`${number} 0 obj\n`);
    content.forEach(write);
    write('\nendobj\n');
  };
  const first = (index: number) => 3 + index * 3;
  const points = (value: number) => value.toFixed(2);

  write('%PDF-1.7\n');
  object(1, '<< /Type /Catalog /Pages 2 0 R >>');
  const kids = pages.map((_, index) => `${first(index)} 0 R`).join(' ');
  object(2, `<< /Type /Pages /Count ${pages.length} /Kids [${kids}] >>`);
  pages.forEach(({ jpeg, width, height, pageWidth, pageHeight }, index) => {
    const number = first(index);
    const size = `${points(pageWidth)} ${points(pageHeight)}`;
    object(
      number,
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${size}] ` +
        `/Resources << /XObject << /P ${number + 2} 0 R >> >> /Contents ${number + 1} 0 R >>`,
    );
    const draw = `${points(pageWidth)} 0 0 ${points(pageHeight)} 0 0 cm /P Do`;
    object(number + 1, `<< /Length ${draw.length} >>\nstream\n${draw}\nendstream`);
    object(
      number + 2,
      `<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} ` +
        `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.size} >>\nstream\n`,
      jpeg,
      '\nendstream',
    );
  });

  const start = length;
  const rows = offsets.slice(1).map((offset) => `${String(offset).padStart(10, '0')} 00000 n \n`);
  write(`xref\n0 ${offsets.length}\n0000000000 65535 f \n${rows.join('')}`);
  write(`trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`);
  return new Blob(parts, { type: 'application/pdf' });
}
