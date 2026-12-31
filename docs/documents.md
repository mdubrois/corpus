# Documents

Images, image sequences and PDF, linked to appointments and conditions. The DICOM images of a [disc](#importing-an-imaging-cd) are converted to PNG in the browser; DICOM files themselves are never sent nor stored.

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
| Images of a disc (DICOM) | PNG, one sequence per series |
| Other images | JPEG |
| PDF | PDF whose pages are JPEG pictures, at 200 dpi. Its text can no longer be selected |

The recognition engine, its language files and the PDF reader are served by the app itself, under `/vendor/`. No other site is called. They need WebAssembly, which is why the Content-Security-Policy has `wasm-unsafe-eval` (it does not allow `eval`).

!!! warning "What anonymising does not do"
    A face, a tattoo, or the shape of a body on a scan can still identify someone. The name of the document is prefilled from the names of its files, without the details listed above when they are recognized. The user can change it before saving, and nothing is sent until then. The name and the description are then stored as they are in the form.

## Importing an imaging CD

**Import an imaging CD** reads the disc of an MRI, a CT scan, an X-ray or an ultrasound, with nothing to install. The code is in `frontend/src/features/documents/imaging`.

1. **Choose.** The user picks the drive, or a folder with a copy of it (`webkitdirectory`). A page can only read what is picked, and cannot find a disc by itself.
2. **Find.** DICOM files are recognised by their content, not their name, and grouped by series. The viewer and the index of the disc are ignored. Only the start of each file is read.
3. **Keep.** The user unticks the series that are not needed. A series of more than 500 images becomes several documents.
4. **Convert.** Each image is drawn with the contrast that the file asks for, then goes through the steps above. The name and birth date on the disc, which can differ from the account, are also searched for in the pictures. Nothing else is taken from the file but the kind of test, the names of the study and series, and the date, which prefill the form.

These documents are announced with `has_text: false`: their images are **not sent to the AI** to read their text, so they are found by their name only. The health agent can still [look at them](investigations.md#looking-at-images) during a discussion.

| Read | Not read: counted and told to the user |
| --- | --- |
| Uncompressed, RLE, JPEG 8 bits, JPEG lossless, JPEG-LS, JPEG 2000 | JPEG 12 bits, JPEG XL, HTJ2K, MPEG videos, deflated files |
| 8 or 16 bits in shades of grey, 8 bits in colour (RGB, YBR) | Colour palettes, 1 or 32 bits |

The decoders are WebAssembly or JavaScript served by the app. PNG has 8 bits and a fixed contrast: enough to look at the images, not for a radiologist to read them again. The user is told to keep the disc. Discs that are encrypted, or whose files lack the DICOM header, cannot be read.

## What the backend checks

It cannot see what is written in a picture. It refuses any content that shows the steps above were skipped (`domain/file_check.py`): wrong type, Exif or comments in an image, text, fonts, forms, scripts, compressed objects or encryption in a PDF, even if their names are escaped or cut between two parts.

## Storage

- The content is cut into parts of 4 MB, because Vercel refuses larger requests. Each one is encrypted with the key of the twin before it is stored, so the storage only sees ciphertext.
- Where: a private Vercel Blob store if `BLOB_READ_WRITE_TOKEN` is set. Otherwise the local folder `backend/.documents`, or memory when there is no database. On Vercel without a token, documents are off and the app says so.
- The parts have a random name, unrelated to the user. It is only in the encrypted record.
- Limits: 500 images per sequence, 200 MB per document, 1 GB per user.
- **Settings > Storage** shows the space used (`GET /storage`): the documents against their limit, counted from the sizes in their records, and what the database holds for the user (records and connections, search index, conversations of the investigations). The database only adds up the lengths of encrypted values: nothing more is stored to know this.
- An upload that was never finished is not listed, and is deleted at the first upload made more than a day later.

## Selecting text in a PDF

The pages of a stored PDF are pictures.

- **Computers:** the PDF is shown by the browser's own reader, in a frame on a `blob:` address (`frame-src blob:` in the Content-Security-Policy). Selecting text then depends on the browser: Chrome recognizes the text of pictures itself.
- **Phones, tablets and browsers without a reader:** the app draws the pages, recognizes their words with the same engine as above and lays them, invisible, over the picture. This takes a few seconds per page.

On every device, **Open PDF** shows the file on its own in a new tab, in the reader of the device.

All of this stays on the device and needs no consent. Recognition can make mistakes, so check what you copy.

## Reading the text

So that documents can be searched by their content, Claude Sonnet (`AI_DOCUMENT_MODEL`), called through [OpenRouter](health-agent.md#openrouter), transcribes them. This needs the user's [API key](health-agent.md#the-key-of-each-user) and AI consent.

- **Not for discs.** The images of an [imaging CD](#importing-an-imaging-cd) are not sent for this.
- **When.** The page asks for it (`POST /documents/{id}/text`) once a document is saved, and does not wait. If that fails, or for documents saved earlier, the Documents page offers a button.
- **What is sent.** The anonymised content only: no name, description, link or identifier. A PDF is cut into requests of 5 pages, images are sent 5 at a time.
- **Limits.** The first 100 pages or images. An image over 7 MB is left out. The document then says that the search does not cover all of it. A document is read once.
- **What is kept.** The text, in the encrypted record of the document (`text`): there is no readable column, so the database cannot search it. Email addresses, the words of the user's name and their birth date are removed first. The text is in the export, and is deleted with the document. It is never returned by the API.

## Finding a document

The Documents page has a search bar with an **AI ✨** button, and below it the filters: date added, linked condition, linked appointment and file type. The filters also narrow what is searched. The search is sent to `POST /documents/search`, in the body. The documents found are always listed, with the passage that was found.

**Without the AI button**, a simple search: the documents with all the words in their name or their text (case and accents do not count). Nothing is sent to an AI. It runs while typing.

**With the AI button**, which needs the AI consent, a RAG that starts on Enter. The list holds, best first:

1. the documents with all the words;
2. those with a **related word**, such as "chiens" for "animal". Claude Haiku (`AI_SEARCH_MODEL`) lists the words in French and English; the server looks for them, whole or plural, in the text;
3. up to 10 documents whose text is **about the same thing**.

The list is shown first. The page then sends what was found to `POST /documents/answer`, and Claude Haiku (`AI_ANSWER_MODEL`) writes an answer in the user's language from the first 6 of them. The answer is streamed, so that the user sees it being written: the response is one JSON object per line (`start` with the number of documents read, `urgent`, `text`, `done` with the sources, or `error`). The page shows each step (searching, reading, writing). The answer is structured to be scanned: a direct reply, short headings, bullets and bold, rendered by the page (nothing is read as HTML). One that cannot be finished is removed; an urgent warning already given stays. For each, it gets the chunk that was found with the **2 chunks before and after** it. It gets no date nor identifier; the user's name, email and birth date are removed. The answer names its sources and is shown with a medical disclaimer. Once it is written, the list is narrowed to these sources: the documents the AI did not rely on are no longer listed. It is not kept. If it cannot be written, the documents stay listed. 60 searches and 60 answers per hour.

### Indexing

Once a document is read, its text is cut into chunks of 1200 characters that overlap by 200. `EMBEDDING_MODEL` (`mongodb/voyage-4-lite`, by Voyage AI, without zero data retention) turns each one into a vector. Documents read before this existed are offered by the same button as unread ones; their text is not read again.

### Storage of the vectors

`health.document_chunks` holds one row per chunk: a random id, the twin, the document, and a blob encrypted with the twin's data key. The blob has the positions of the chunk in the text and its vector. There is **no copy of the text**, and the vector is never stored in clear: much of a text can be recovered from its embedding.

The database therefore cannot compare vectors (no `pgvector`). The server decrypts the chunks of the user, compares them in memory and keeps nothing. Chunks are deleted with their document and with the account. They are not in the export: they are computed from the text, which is.

### Relevance

A chunk is kept if its cosine similarity with the query is at least 0.30, and within 0.05 of the best one (`domain/search.py`). These values were measured on a few synthetic texts with `voyage-4-lite`; measure again when the model changes. Vague or colloquial words can miss: "mal de dos" does not reach a report about "discopathie L5-S1".

Embeddings alone miss a single related word in a long text, hence the related words.

If the related words or the vector of the search cannot be had, the other is still used.

## Use of the data

- **Export:** the files are in the archive, next to the records.
- **Deletion:** of a document, or of the account, deletes its files first.
- **AI:** documents are sent to Claude to read their text, their text to Voyage AI, which may keep it, to embed it, and searches with the AI button, with excerpts of the documents found, to Claude and Voyage AI (above), without the user's name or email. During an [investigation](investigations.md), the health agent reads the text of the documents and looks at the images that it finds useful, through OpenRouter, with a model that has no provider with zero retention.
