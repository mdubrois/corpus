/** What the app uses of the decoders, which have no types of their own. */
interface WasmDecoder {
  getEncodedBuffer(size: number): Uint8Array;
  decode(): void;
  getDecodedBuffer(): Uint8Array;
  getInterleaveMode?(): number;
  delete(): void;
}
type WasmModule<Name extends string> = (options: {
  locateFile: () => string;
}) => Promise<Record<Name, new () => WasmDecoder>>;

declare module '@cornerstonejs/codec-openjpeg/decodewasmjs' {
  const load: WasmModule<'J2KDecoder'>;
  export default load;
}
declare module '@cornerstonejs/codec-charls/decodewasmjs' {
  const load: WasmModule<'JpegLSDecoder'>;
  export default load;
}
// Its package.json does not say where its types are.
declare module 'jpeg-lossless-decoder-js' {
  export class Decoder {
    decompress(buffer: ArrayBuffer, offset: number, length: number): ArrayBuffer;
  }
}
