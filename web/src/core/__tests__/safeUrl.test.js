import { describe, expect, it } from 'vitest';
import { isExternalHttpUrl, safeHttpUrl } from '../safeUrl.js';
import { buildPermitPaymentUrl } from '../../modules/permits/paymentUrl.js';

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
});
