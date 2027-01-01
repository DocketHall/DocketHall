import { afterEach, describe, expect, it, vi } from 'vitest';
import { NOTHING_TYPED, register, signIn } from '../authRequests.js';

const refuse = (detail, status, headers = {}) => new Response(JSON.stringify({ detail }), { status, headers });
const NEEDS_CODE = { 'X-TOTP-Required': 'true' };
const typed = { ...NOTHING_TYPED, username: ' sam ', password: 'x', totp_code: ' 123456 ' };

describe('signing in', () => {
  afterEach(() => vi.unstubAllGlobals());

  const answering = (answer) => vi.stubGlobal('fetch', vi.fn(async () => answer));
  const sent = () => JSON.parse(fetch.mock.calls[0][1].body);

  it('asks for the code when the server wants one', async () => {
    answering(refuse('Code, please', 401, NEEDS_CODE));
    expect(await signIn(typed, false)).toBe(false);
    expect(sent()).toEqual({ username: 'sam', password: 'x' });
  });

  it('says so when the code was left empty', async () => {
    answering(refuse('Code, please', 401, NEEDS_CODE));
    await expect(signIn(typed, true)).rejects.toThrow('Enter the code from your authenticator app.');
    expect(sent().totp_code).toBe('123456');
  });

  it('marks both fields when the name or the password is wrong', async () => {
    answering(refuse('Invalid username or password', 401));
    await expect(signIn(typed, false)).rejects.toMatchObject({
      message: 'Invalid username or password', status: 401, detail: [{ loc: ['body', 'username'] }, { loc: ['body', 'password'] }],
    });
  });

  it('says to wait after too many tries', async () => {
    answering(refuse('Slow down', 429));
    await expect(signIn(typed, false)).rejects.toThrow('Too many attempts. Please wait a minute.');
    answering(refuse('Slow down', 429));
    await expect(register(typed)).rejects.toThrow('Too many attempts. Please wait a minute.');
  });

  it('keeps the reason and the field of a refused registration', async () => {
    const detail = [{ loc: ['body', 'email'], msg: 'Taken' }];
    answering(refuse(detail, 401));
    await expect(register({ ...typed, first_name: 'Sam', last_name: 'Roe', email: 's@example.com' })).rejects.toMatchObject({ status: 401, detail });
  });
});
