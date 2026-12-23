# Documents

Images, image sequences and PDF, linked to appointments and conditions. DICOM is not supported.

A medical test is not an entry of its own: it is an [appointment](database.md#appointment) whose category is `mri`, `ct_scan`, `blood_test`…, and its results are documents linked to it.

## Anonymised before it is sent

The original never leaves the device. Everything below happens in the browser (`frontend/src/features/documents/anonymize`):

1. **Read.** Every image and every page is read by text recognition (Tesseract, French and English). 
2. **Propose.** Black boxes cover the name and email of the account, the birth date from the settings, phone and social security numbers, and what follows labels such as "Patient" or "Né(e) le". The names of doctors stay.
3. **Review.** The user looks at each page, draws, moves or removes boxes, and confirms. Detection helps but can miss things, handwriting above all: this step is what counts.
4. **Rewrite.** A new file is made from the pixels, with the boxes painted on them. Nothing else is copied: no Exif, no text layer, no author, no place, no sound.

| Chosen | Stored |
| --- | --- |
| PNG images | PNG |
| Other images | JPEG |
| PDF | PDF whose pages are JPEG pictures, at 200 dpi. Its text can no longer be selected |

The recognition engine, its language files and the PDF reader are served by the app itself, under `/vendor/`. No other site is called. They need WebAssembly, which is why the Content-Security-Policy has `wasm-unsafe-eval` (it does not allow `eval`).

!!! warning "What anonymising does not do"
    A face, a tattoo, or the shape of a body on a scan can still identify someone. The name of the document is prefilled from the names of its files, without the details listed above when they are recognized. The user can change it before saving, and nothing is sent until then. The name and the description are then stored as they are in the form.

## What the backend checks

It cannot see what is written in a picture. It refuses any content that shows the steps above were skipped (`domain/file_check.py`): wrong type, Exif or comments in an image, text, fonts, forms or scripts in a PDF.

## Storage

- The content is cut into parts of 4 MB, because Vercel refuses larger requests. Each one is encrypted with the key of the twin before it is stored, so the storage only sees ciphertext.
- Where: a private Vercel Blob store if `BLOB_READ_WRITE_TOKEN` is set. Otherwise the local folder `backend/.documents`, or memory when there is no database. On Vercel without a token, documents are off and the app says so.
- The parts have a random name, unrelated to the user. It is only in the encrypted record.
- Limits: 500 images per sequence, 200 MB per document, 1 GB per user.
- An upload that was never finished is not listed, and is deleted at the first upload made more than a day later.

## Selecting text in a PDF

The pages of a stored PDF are pictures.

- **Computers:** the PDF is shown by the browser's own reader, in a frame on a `blob:` address (`frame-src blob:` in the Content-Security-Policy). Selecting text then depends on the browser: Chrome recognizes the text of pictures itself.
- **Phones, tablets and browsers without a reader:** the app draws the pages, recognizes their words with the same engine as above and lays them, invisible, over the picture. This takes a few seconds per page.

On every device, **Open PDF** shows the file on its own in a new tab, in the reader of the device.

All of this stays on the device and needs no consent. Recognition can make mistakes, so check what you copy.

## Reading the text

So that documents can be searched by their content, Claude Sonnet (`ANTHROPIC_DOCUMENT_MODEL`) transcribes them. This needs `ANTHROPIC_API_KEY` and the user's AI consent.

- **When.** The page asks for it (`POST /documents/{id}/text`) once a document is saved, and does not wait. If that fails, or for documents saved earlier, the Documents page offers a button.
- **What is sent.** The anonymised content only: no name, description, link or identifier. A PDF is cut into requests of 5 pages, images are sent 5 at a time.
- **Limits.** The first 100 pages or images. An image over 7 MB is left out. The document then says that the search does not cover all of it. A document is read once.
- **What is kept.** The text, in the encrypted record of the document (`text`): there is no readable column, so the database cannot search it. Email addresses, the words of the user's name and their birth date are removed first. The text is in the export, and is deleted with the document. It is never returned by the API.

## Finding a document

The Documents page filters on the name, the date added, a linked condition, a linked appointment and the file type in the browser. To search the content, the words are also sent to `POST /entries/search`, in the body: the server decrypts the records, compares in memory and keeps nothing. All the words must be in the name or the text; case and accents do not count.

## Use of the data

- **Export:** the files are in the archive, next to the records.
- **Deletion:** of a document, or of the account, deletes its files first.
- **AI:** documents are sent to Claude to read their text (above). Neither they nor their text are sent to the health agent.
