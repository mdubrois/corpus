import { withoutIdentity, type Identity } from './anonymize/identity';

export const isImage = (file: File) => file.type.startsWith('image/');

/** What each document is made of, in the order of the file names: image 2, image 10. */
export function toDocuments(files: File[], asSequence: boolean): File[][] {
  const order = new Intl.Collator(undefined, { numeric: true });
  const sorted = [...files].sort((a, b) => order.compare(a.name, b.name));
  if (!asSequence) return sorted.map((file) => [file]);
  const images = sorted.filter(isImage);
  const others = sorted.filter((file) => !isImage(file)).map((file) => [file]);
  return images.length ? [images, ...others] : others;
}

/** Same limit as the name of an entry in the backend. */
const MAX_NAME = 200;

/** A first name for a document, from its files, without what identifies the user:
 * "a, b, c", or "first … last" when there are more. */
export function suggestedName(files: File[], identity: Identity): string {
  const names = files
    .map((file) => withoutIdentity(file.name.replace(/\.[a-z0-9]{1,5}$/i, ''), identity))
    .filter(Boolean);
  const unique = [...new Set(names)];
  const shown = unique.length > 3 ? `${unique[0]} … ${unique.at(-1)}` : unique.join(', ');
  return shown.slice(0, MAX_NAME).trim();
}
