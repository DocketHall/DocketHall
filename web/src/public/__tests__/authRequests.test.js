import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { signInOrRegister } from '../authRequests.js';

const refuse = (detail, status, headers = {}) => new Response(JSON.stringify({ detail }), { status, headers });
const NEEDS_CODE = { 'X-TOTP-Required': 'true' };

describe('signing in', () => {
  let report;
  beforeEach(() => { report = { setNeedsCode: vi.fn(), setError: vi.fn(), setInfo: vi.fn() }; });
  afterEach(() => vi.unstubAllGlobals());

  const signIn = (answer, values = {}) => {
    vi.stubGlobal('fetch', vi.fn(async () => answer));
    return signInOrRegister({ registerMode: false, username: ' sam ', password: 'x', needsCode: false, totpCode: ' 123456 ', safeNext: '/', ...values }, report);
  };
  const sent = () => JSON.parse(fetch.mock.calls[0][1].body);

  it('asks for the code when the server wants one', async () => {
    await signIn(refuse('Code, please', 401, NEEDS_CODE));
    expect(sent()).toEqual({ username: 'sam', password: 'x' });
    expect(report.setNeedsCode).toHaveBeenCalledWith(true);
    expect(report.setError).toHaveBeenCalledWith('');
    expect(report.setInfo).toHaveBeenCalledWith(expect.stringContaining('6-digit code'));
  });

  it('says so when the code was left empty', async () => {
    await signIn(refuse('Code, please', 401, NEEDS_CODE), { needsCode: true });
    expect(sent().totp_code).toBe('123456');
    expect(report.setError).toHaveBeenCalledWith('Enter the code from your authenticator app.');
  });

  it('marks both fields when the name or the password is wrong', async () => {
    await signIn(refuse('Invalid username or password', 401));
    expect(report.setNeedsCode).not.toHaveBeenCalled();
    expect(report.setError).toHaveBeenCalledWith(expect.objectContaining({
      message: 'Invalid username or password', status: 401, detail: [{ loc: ['body', 'username'] }, { loc: ['body', 'password'] }],
    }));
  });

  it('says to wait after too many tries', async () => {
    await signIn(refuse('Slow down', 429));
    expect(report.setError).toHaveBeenCalledWith('Too many attempts. Please wait a minute.');
  });

  it('keeps the reason and the field of a refused registration', async () => {
    const detail = [{ loc: ['body', 'email'], msg: 'Taken' }];
    await signIn(refuse(detail, 401), { registerMode: true, firstName: 'Sam', lastName: 'Roe', email: 's@example.com' });
    expect(report.setError).toHaveBeenCalledWith(expect.objectContaining({ status: 401, detail }));
  });
});
