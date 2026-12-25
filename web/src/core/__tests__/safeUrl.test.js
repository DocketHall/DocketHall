import { describe, expect, it } from 'vitest';
import { isExternalHttpUrl, safeAppRedirectPath, safeHttpUrl, sameSiteImageSrc } from '../safeUrl.js';
import { buildPermitPaymentUrl } from '../paymentUrl.js';

describe('sameSiteImageSrc', () => {
  it.each([
    '/api/branding/logo?v=2', '/api/branding/hero', '/api/gallery/public/photos/42/image', '/api/blog/public/posts/7/image',
    '/api/blog/public/categories/7/image', '/api/codification/images/5/abc123def456.png',
  ])('allows the picture at %s', (src) => {
    expect(sameSiteImageSrc(src)).toBe(src);
    expect(sameSiteImageSrc(` ${window.location.origin}${src}`)).toBe(src);
  });

  it.each([
    '', null, '/', '/logo.png', '/api/me', '/api/auth/logout', '/app/../api/me', '/api/branding/logo/../../me', '/api/branding/logo/x',
    '/api/gallery/photos/42/image', '/x/api/branding/logo', '//example.com/api/branding/logo', 'https://example.com/api/branding/logo',
    '/api/branding/logo?x=%5c', 'javascript:alert(1)', 'data:image/png;base64,AAAA',
  ])('refuses %s', (src) => expect(sameSiteImageSrc(src)).toBeNull());
});

describe('safeHttpUrl', () => {
  it('allows http, https, and safe root-relative paths', () => {
    expect(safeHttpUrl('https://example.com/pay')).toBe('https://example.com/pay');
    expect(safeHttpUrl('http://localhost:8080/app')).toBe('http://localhost:8080/app');
    expect(safeHttpUrl('/directory')).toBe('/directory');
  });

  it('rejects javascript:, data:, vbscript:, control chars, and protocol-relative URLs', () => {
    expect(safeHttpUrl('javascript:alert(1)')).toBe('');
    expect(safeHttpUrl('  JaVaScRiPt:alert(1)')).toBe('');
    expect(safeHttpUrl('data:text/html,<script>alert(1)</script>')).toBe('');
    expect(safeHttpUrl('vbscript:msgbox(1)')).toBe('');
    expect(safeHttpUrl('//evil.example.com/phish')).toBe('');
    expect(safeHttpUrl('/\t/evil.example.com/phish')).toBe('');
    expect(safeHttpUrl('/\n/evil.example.com/phish')).toBe('');
    expect(safeHttpUrl('/\r/evil.example.com/phish')).toBe('');
    expect(safeHttpUrl('https://example.com/\x00foo')).toBe('');
    expect(isExternalHttpUrl('https://example.com/\nfoo')).toBe(false);
  });

  it('prevents buildPermitPaymentUrl from returning javascript: URLs', () => {
    expect(buildPermitPaymentUrl('javascript:alert(1)', { permit_number: 'P-1' })).toBe('');
  });

  it('allows returning to the email confirmation, and nothing else on the home page', () => {
    expect(safeAppRedirectPath('/?confirm_email=1')).toBe('/?confirm_email=1');
    expect(safeAppRedirectPath('/?confirm_email=1&next=//x')).toBe('/app');
    expect(safeAppRedirectPath('/?verify_email=abcdefghijklmnop')).toBe('/app');
    expect(safeAppRedirectPath('/?reset=abcdefghijklmnop')).toBe('/app');
  });

  it('validates /app redirect paths with path boundaries', () => {
    expect(safeAppRedirectPath('/app')).toBe('/app');
    expect(safeAppRedirectPath('/app/field-inspector?id=5#x')).toBe('/app/field-inspector?id=5#x');
    expect(safeAppRedirectPath('/app-other')).toBe('/app');
    expect(safeAppRedirectPath('/app\\evil')).toBe('/app');
    expect(safeAppRedirectPath('/app\n/evil')).toBe('/app');
    expect(safeAppRedirectPath('https://evil.example/app', '')).toBe('');
  });

  it.each([
    '/app/../api/me', '/app/./x', '/app/..', '/app/%2e%2e/api/me', '/app/.%2E/api/me', '/app/..%2fapi/me', '/app//example.org', '/code/../?reset=x',
  ])('does not return to %s', (path) => expect(safeAppRedirectPath(path)).toBe('/app'));

  it('leaves dots and slashes after the path alone', () => {
    expect(safeAppRedirectPath('/code?sec=12.04..1&from=https://a/../b')).toBe('/code?sec=12.04..1&from=https://a/../b');
    expect(safeAppRedirectPath('/app/help/v1.2')).toBe('/app/help/v1.2');
  });

  it('allows returning to the portal and code pages after sign-in', () => {
    expect(safeAppRedirectPath('/app/permits-apply?type=3&use=7')).toBe('/app/permits-apply?type=3&use=7');
    expect(safeAppRedirectPath('/permits')).toBe('/permits');
    expect(safeAppRedirectPath('//evil.example')).toBe('/app');
  });
});
