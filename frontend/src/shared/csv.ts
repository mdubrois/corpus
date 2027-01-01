/** Text of a CSV file. What a spreadsheet would run as a formula is quoted, like in the
 * exports of the API: a name can be chosen to attack who opens the file. */
export function toCsv(rows: readonly (readonly (string | null | undefined)[])[]): string {
  const cell = (value: string | null | undefined) => {
    const text = value ?? '';
    const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
    return `"${safe.replaceAll('"', '""')}"`;
  };
  // The mark at the start tells spreadsheets that accents are in UTF-8.
  return `\uFEFF${rows.map((row) => row.map(cell).join(',')).join('\r\n')}\r\n`;
}
