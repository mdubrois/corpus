import { around, inside, type Box } from './boxes';

export interface Word {
  text: string;
  box: Box;
}
export type Line = Word[];

/** What the account says about the user. It is compared here, in the browser. */
export interface Identity {
  name: string;
  email: string | null;
  /** ISO day. */
  birthDate: string | null;
}

type Range = [start: number, end: number];

/** Lower case without accents, with the same length: positions stay valid. */
const fold = (text: string) =>
  Array.from(text, (char) => {
    const plain = char.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
    return plain.length === char.length ? plain : char;
  }).join('');

const LETTERS = /[\p{L}]+/gu;

/** Whether two words differ by one letter at most: text recognition makes mistakes. */
function almostSame(a: string, b: string): boolean {
  if (a === b) return true;
  if (Math.min(a.length, b.length) < 5 || Math.abs(a.length - b.length) > 1) return false;
  let start = 0;
  while (start < a.length && a[start] === b[start]) start++;
  let end = 0;
  while (
    end < Math.min(a.length, b.length) - start &&
    a[a.length - 1 - end] === b[b.length - 1 - end]
  )
    end++;
  return Math.max(a.length, b.length) - start - end <= 1;
}

const months = Array.from({ length: 12 }, (_, month) =>
  ['fr', 'en'].flatMap((language) =>
    (['long', 'short'] as const).map((style) =>
      fold(
        new Intl.DateTimeFormat(language, { month: style, timeZone: 'UTC' }).format(
          new Date(Date.UTC(2000, month, 1)),
        ),
      ).replace('.', ''),
    ),
  ),
);

/** The ways to write a birth date, separators aside. */
function birthDatePatterns(birthDate: string): RegExp[] {
  const [year = '', month = '', day = ''] = birthDate.split('-');
  const number = (value: string) => `0?${Number(value)}`;
  const shortYear = `(?:${year}|${year.slice(2)})`;
  const separator = '[\\s./,\\-]{0,3}';
  const name = `(?:${[...new Set(months[Number(month) - 1] ?? [])].join('|')})`;
  const join = (...parts: string[]) => new RegExp(`(?<!\\d)${parts.join(separator)}(?!\\d)`, 'g');
  return [
    join(number(day), number(month), shortYear),
    join(number(month), number(day), shortYear),
    join(year, number(month), number(day)),
    join(`${number(day)}(?:er|st|nd|rd|th)?`, `${name}\\.?`, year),
    join(`${name}\\.?`, `${number(day)}(?:st|nd|rd|th)?`, year),
  ];
}

/** Things that identify someone whoever they are. */
const PATTERNS = [
  /\S+@\S+/g,
  // Phone numbers: French, then international.
  /(?<!\d)(?:\+33|0033|0)\s?[1-9](?:[\s.-]?\d{2}){4}(?!\d)/g,
  /\+\d(?:[\s.()-]?\d){7,13}/g,
  // French social security number.
  /(?<!\d)[1278]\s?\d{2}\s?\d{2}\s?\d[\dab]\s?\d{3}\s?\d{3}(?:\s?\d{2})?(?!\d)/g,
];

/** Labels whose value is hidden. Those in the second list are common words: they need a
 * colon after them. */
const LABELS = [
  /\b(?:nom de naissance|nom d.usage|nom de famille|nom du patient|date de naissance|ddn|dob|date of birth|birth ?date|patient.?s? ?(?:name|id)|nee?\(?e?\)? le|born on|numero de securite sociale|n. ?(?:de )?(?:secu\w*|ss|dossier|patient)|ipp|nir|mrn|accession (?:number|no))(?![\p{L}\d])\s*[:.#]*/gu,
  /\b(?:nom|prenoms?|nom et prenom|name|first name|last name|surname|patiente?|adresse|address|tel(?:ephone)?|mobile|phone|dossier|id|e-?mail|identifiant|domicile)\s*[:#]/gu,
];

/** A title and the names after it. Doctors keep theirs: they are not the patient. */
const TITLES =
  /\b(?:M\.|Mr\.?|Mme|Mlle|Mrs\.?|Ms\.?|Miss|Monsieur|Madame)((?:\s+\p{Lu}[\p{L}'’-]*)+)/gu;

const MAX_GAP = 4;

/** Where the value of a label ends: at the end of the line, or at a wide gap. */
function valueEnd(line: Line, starts: number[], from: number): number {
  let end = from;
  let previous: Word | undefined;
  for (const [index, word] of line.entries()) {
    const wordEnd = (starts[index] ?? 0) + word.text.length;
    if (wordEnd <= from) continue;
    if (previous) {
      const gap = word.box.x - (previous.box.x + previous.box.width);
      if (gap > MAX_GAP * averageLetter(previous)) break;
    }
    end = wordEnd;
    previous = word;
  }
  return end;
}

const averageLetter = (word: Word) => word.box.width / Math.max(word.text.length, 1);

function identityRanges(line: Line, starts: number[], identity: Identity): Range[] {
  const text = line.map((word) => word.text).join(' ');
  const folded = fold(text);
  const ranges: Range[] = [];
  const add = (pattern: RegExp, source = folded) => {
    for (const match of source.matchAll(pattern))
      ranges.push([match.index, match.index + match[0].length]);
  };

  const own = [identity.name, identity.email?.split('@')[0] ?? '']
    .flatMap((value) => fold(value).match(LETTERS) ?? [])
    .filter((part) => part.length > 1);
  for (const match of folded.matchAll(LETTERS)) {
    // "MARTINMarie": two words that recognition did not separate.
    const known = own.some(
      (part) => almostSame(match[0], part) || (part.length > 3 && match[0].includes(part)),
    );
    if (known) ranges.push([match.index, match.index + match[0].length]);
  }
  if (identity.birthDate) birthDatePatterns(identity.birthDate).forEach((date) => add(date));
  PATTERNS.forEach((pattern) => add(pattern));
  for (const label of LABELS.flatMap((pattern) => [...folded.matchAll(pattern)])) {
    const start = label.index + label[0].length;
    ranges.push([start, valueEnd(line, starts, start)]);
  }
  for (const match of text.matchAll(TITLES)) {
    const end = match.index + match[0].length;
    ranges.push([end - (match[1]?.length ?? 0), end]);
  }
  return ranges.filter(([start, end]) => folded.slice(start, end).trim());
}

/** A text without what seems to identify the user, for file names. Also only a help. */
export function withoutIdentity(text: string, identity: Identity): string {
  const name = text.normalize('NFC'); // macOS separates letters from their accents
  // Underscores stand for spaces: "7_mars_1985". Same length, so positions stay valid.
  const word = { text: name.replaceAll('_', ' '), box: { x: 0, y: 0, width: 1, height: 1 } };
  const hidden = identityRanges([word], [0], identity);
  if (!hidden.length) return name.trim();
  const isHidden = (index: number) => hidden.some(([from, to]) => from <= index && index < to);
  return name
    .split('')
    .map((char, index) => (isHidden(index) ? '\n' : char))
    .join('')
    .replace(/[\s_.,-]*\n[\s_.,-]*/g, ' ')
    .replace(/\(\s*\)|\[\s*\]/g, ' ')
    .replace(/ {2,}/g, ' ')
    .trim();
}

/** Areas of the text that seem to identify the user. A help, not a guarantee. */
export function findIdentity(lines: Line[], identity: Identity): Box[] {
  return lines.flatMap((line) => {
    let position = 0;
    const starts = line.map((word) => {
      const start = position;
      position += word.text.length + 1;
      return start;
    });
    const hidden = identityRanges(line, starts, identity);
    const boxes: Box[] = [];
    let last = -2;
    for (const [index, word] of line.entries()) {
      const start = starts[index] ?? 0;
      const end = start + word.text.length;
      if (!hidden.some(([from, to]) => from < end && to > start)) continue;
      // Neighbours share a box: the length of each name is hidden too.
      if (last === index - 1) boxes.push(around(boxes.pop()!, word.box));
      else boxes.push(word.box);
      last = index;
    }
    return boxes.map((box) => {
      const margin = box.height * 0.2;
      return inside({
        x: box.x - margin,
        y: box.y - margin,
        width: box.width + 2 * margin,
        height: box.height + 2 * margin,
      });
    });
  });
}
