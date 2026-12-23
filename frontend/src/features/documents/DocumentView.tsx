import { Download, ExternalLink } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { DocumentEntry } from '../../shared/api/types';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { subtle } from '../../shared/ui/styles';
import type { Source } from './anonymize/source';
import { documentType, extensions } from './documentType';
import PageCanvas from './PageCanvas';
import Pager from './Pager';
import TextLayer from './TextLayer';
import { useDocumentFiles } from './useDocuments';

function download(file: Blob, name: string) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(file);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}

/** The content of a document: its images or its pages. */
export default function DocumentView({ document }: { document: DocumentEntry }) {
  const { t } = useTranslation();
  const files = useDocumentFiles(document);
  const [index, setIndex] = useState(0);
  const file = files.data?.[index];
  const type = documentType(document);
  const count = document.sizes.length;
  const number = count > 1 ? `-${index + 1}` : '';

  if (files.isError) return <LoadError error={files.error} onRetry={() => void files.refetch()} />;
  if (!file) return <Loading />;
  return (
    <div className="mt-4 space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <Pager page={index} count={count} onChange={setIndex} />
        <button
          type="button"
          className={subtle}
          onClick={() =>
            download(file, `${document.name}${number}.${extensions[document.mime_type]}`)
          }
        >
          <Download size={16} aria-hidden="true" />
          {t('documents.download')}
        </button>
        {type === 'pdf' && <OpenPdf file={file} />}
      </div>
      {document.text_partial && <p className="text-sm text-muted">{t('documents.partial')}</p>}
      {type !== 'pdf' ? (
        <Picture file={file} title={document.name} />
      ) : hasPdfReader() ? (
        <BrowserPdf file={file} title={document.name} />
      ) : (
        <PdfView file={file} />
      )}
    </div>
  );
}

function Picture({ file, title }: { file: Blob; title: string }) {
  // The address only lives as long as the element that uses it.
  const show = useCallback(
    (element: HTMLImageElement | null) => {
      if (!element) return;
      const url = URL.createObjectURL(file);
      element.src = url;
      return () => URL.revokeObjectURL(url);
    },
    [file],
  );
  return (
    <img ref={show} alt={title} className="mx-auto block max-h-[75dvh] max-w-full rounded-lg" />
  );
}

/** The PDF on its own in a new tab, in the reader of the device, phones included. A
 * link, and not a script that opens a window, which browsers may block. */
function OpenPdf({ file }: { file: Blob }) {
  const { t } = useTranslation();
  const show = useCallback(
    (element: HTMLAnchorElement | null) => {
      if (!element) return;
      const url = URL.createObjectURL(file);
      element.href = url;
      return () => URL.revokeObjectURL(url);
    },
    [file],
  );
  return (
    <a ref={show} target="_blank" rel="noopener" className={subtle}>
      <ExternalLink size={16} aria-hidden="true" />
      {t('documents.openPdf')}
    </a>
  );
}

/** Whether the browser shows a whole PDF inside a page. Phones and tablets have no
 * reader for that, or one that stops at the first page. */
const hasPdfReader = () => navigator.pdfViewerEnabled && matchMedia('(pointer: fine)').matches;

/** The reader of the browser: it can select the text of pictures, if it knows how. */
function BrowserPdf({ file, title }: { file: Blob; title: string }) {
  const show = useCallback(
    (element: HTMLIFrameElement | null) => {
      if (!element) return;
      const url = URL.createObjectURL(file);
      element.src = url;
      return () => URL.revokeObjectURL(url);
    },
    [file],
  );
  return (
    <iframe ref={show} title={title} className="h-[75dvh] w-full rounded-lg border border-line" />
  );
}

/** Drawn here, where the browser has no reader for it. */
function PdfView({ file }: { file: Blob }) {
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [page, setPage] = useState(0);
  useEffect(() => {
    let opened: Source | undefined;
    let closed = false;
    import('./anonymize/pdf')
      .then(({ openPdf }) => openPdf(file))
      .then((pdf) => {
        opened = pdf;
        if (closed) pdf.close();
        else setSource(pdf);
      })
      .catch((failure: unknown) => closed || setError(failure));
    return () => {
      closed = true;
      opened?.close();
    };
  }, [file]);
  if (error) return <FormError error={error} />;
  if (!source) return <Loading />;
  return (
    <div className="space-y-3">
      <Pager page={page} count={source.pageCount} onChange={setPage} />
      <div className="mx-auto w-fit max-w-[min(100%,1000px)] overflow-hidden rounded-lg border border-line bg-white">
        <div className="relative">
          <PageCanvas source={source} page={page} />
          <TextLayer source={source} page={page} />
        </div>
      </div>
    </div>
  );
}
