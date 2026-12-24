import type { ErrorResponse } from './types';

const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? '';

/** Carries the stable error code of the API. Translate it with useErrorText. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string) {
    super(code);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

// The session itself is an HttpOnly cookie that scripts cannot read. Only the CSRF token
// is here, in memory: nothing is written to browser storage.
let csrfToken = '';
export function setCsrfToken(token: string): void {
  csrfToken = token;
}

let onSignedOut: () => void = () => {};
/** Called when the API says the session is over. */
export function setSignedOutHandler(handler: () => void): void {
  onSignedOut = handler;
}

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE';

async function send(
  method: Method,
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method !== 'GET') headers['X-CSRF-Token'] = csrfToken;
  const binary = body instanceof Blob;
  if (body !== undefined)
    headers['Content-Type'] = binary ? 'application/octet-stream' : 'application/json';

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      body: binary || body === undefined ? body : JSON.stringify(body),
      signal,
    });
  } catch {
    throw new ApiError(0, 'network_error');
  }
  if (response.ok) return response;
  const payload: unknown = await response.json().catch(() => null);
  const code = (payload as ErrorResponse | null)?.error?.code ?? 'unknown';
  if (response.status === 401) onSignedOut();
  throw new ApiError(response.status, code);
}

/** `body` is sent as JSON, or as it is if it is a Blob. */
export async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const response = await send(method, path, body);
  if (response.status === 204) return undefined as T;
  return (await response.json().catch(() => null)) as T;
}

/** For an answer sent as it is written, one JSON value per line. */
export async function requestLines<T>(
  method: Method,
  path: string,
  body: unknown,
  onLine: (line: T) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await send(method, path, body, signal);
  const reader = response.body?.pipeThrough(new TextDecoderStream()).getReader();
  if (!reader) throw new ApiError(0, 'network_error');
  let pending = '';
  for (;;) {
    const { done, value } = await reader.read().catch(() => {
      throw new ApiError(0, 'network_error');
    });
    if (done) return;
    const lines = (pending + value).split('\n');
    pending = lines.pop() ?? ''; // not whole yet
    for (const line of lines) onLine(JSON.parse(line) as T);
  }
}

/** For content that is not JSON. */
export async function requestBlob(path: string): Promise<Blob> {
  const response = await send('GET', path);
  return response.blob().catch(() => {
    throw new ApiError(0, 'network_error');
  });
}
