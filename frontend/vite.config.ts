import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { createReadStream, readdirSync, readFileSync } from 'node:fs';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

/** Folder under /vendor, folder in node_modules, and the files taken from it. */
const vendored: [to: string, from: string, files: RegExp][] = [
  ['pdf/cmaps', 'pdfjs-dist/cmaps', /\.bcmap$/],
  ['pdf/standard_fonts', 'pdfjs-dist/standard_fonts', /\.(pfb|ttf)$/],
  ['pdf/wasm', 'pdfjs-dist/wasm', /\.(wasm|js)$/],
  ['pdf/iccs', 'pdfjs-dist/iccs', /\.icc$/],
  ['ocr', 'tesseract.js/dist', /^worker\.min\.js$/],
  ['ocr', 'tesseract.js-core', /^tesseract-core-simd-lstm\.wasm\.js$/],
  ['ocr', '@tesseract.js-data/fra/4.0.0_best_int', /\.gz$/],
  ['ocr', '@tesseract.js-data/eng/4.0.0_best_int', /\.gz$/],
];

/** Serves the files that the PDF reader and the text recognition load by name. By
 * default they come from a CDN, which the Content-Security-Policy forbids. */
function vendorFiles(): Plugin {
  const files = new Map<string, URL>(
    vendored.flatMap(([to, from, wanted]) => {
      const folder = new URL(`./node_modules/${from}/`, import.meta.url);
      return readdirSync(folder)
        .filter((name) => wanted.test(name))
        .map((name) => [`vendor/${to}/${name}`, new URL(name, folder)] as const);
    }),
  );
  return {
    name: 'vendor-files',
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const file = files.get((request.url ?? '').slice(1).split('?')[0]);
        if (!file) return next();
        if (file.pathname.endsWith('.js')) response.setHeader('Content-Type', 'text/javascript');
        if (file.pathname.endsWith('.wasm')) response.setHeader('Content-Type', 'application/wasm');
        createReadStream(file).pipe(response);
      });
    },
    generateBundle() {
      for (const [fileName, file] of files)
        this.emitFile({ type: 'asset', fileName, source: readFileSync(file) });
    },
  };
}

// In development, /api is proxied to the FastAPI server so the browser sees one origin,
// exactly like production on Vercel.
export default defineConfig({
  plugins: [react(), tailwindcss(), vendorFiles()],
  // Nothing inlined: the Content-Security-Policy allows files from this origin only.
  build: { sourcemap: false, assetsInlineLimit: 0 },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: process.env.VITE_DEV_API_PROXY ?? 'http://127.0.0.1:8000' },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./tests/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}', 'tests/**/*.test.{ts,tsx}'],
    css: false,
  },
});
