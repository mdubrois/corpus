import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { request, setCsrfToken, setSignedOutHandler } from './client';

const fetchMock = vi.fn();
const reply = (status: number, body: unknown) =>
  fetchMock.mockResolvedValue(new Response(JSON.stringify(body), { status }));

describe('request', () => {
  beforeEach(() => vi.stubGlobal('fetch', fetchMock));
  afterEach(() => {
    vi.unstubAllGlobals();
    setCsrfToken('');
  });

  it('sends the CSRF token on changes only, and stores nothing', async () => {
    setCsrfToken('secret');
    reply(200, {});
    await request('GET', '/session');
    expect(fetchMock.mock.lastCall?.[1].headers).not.toHaveProperty('X-CSRF-Token');
    reply(200, {});
    await request('POST', '/entries', { kind: 'note' });
    expect(fetchMock.mock.lastCall?.[1].headers['X-CSRF-Token']).toBe('secret');
    expect(localStorage).toHaveLength(0);
  });

  it('reports the code of the API and the end of the session', async () => {
    const signedOut = vi.fn();
    setSignedOutHandler(signedOut);
    reply(401, { error: { code: 'authentication_required' } });
    await expect(request('GET', '/entries')).rejects.toMatchObject({
      status: 401,
      code: 'authentication_required',
    });
    expect(signedOut).toHaveBeenCalledOnce();
  });

  it('reports a network failure', async () => {
    fetchMock.mockRejectedValue(new TypeError('offline'));
    await expect(request('GET', '/entries')).rejects.toMatchObject({ code: 'network_error' });
  });
});
