import React from 'react';
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { StructuredCodeBody, parseStructuredCodeBody } from '../codeHelpers.jsx';

describe('StructuredCodeBody table rendering', () => {
  const sample = [
    '2. MINIMUM SETBACK REQUIREMENTS:',
    '',
    '| Lot Line or Land Boundary | Fences and Landscaping Barriers | Driveways & Walkways | All Other Structures |',
    '| --- | --- | --- | --- |',
    '| Municipal Street and County Road Front, Back, and Side Lot Line | 10 ft. | 0 | 30 ft. |',
    '| All Other Lot Lines | 0 ft. | 1 ft. | 10 ft. |',
  ].join('\n');

  it('parses markdown pipe tables into table blocks', () => {
    const blocks = parseStructuredCodeBody(sample);
    const tableBlock = blocks.find((b) => b.type === 'table');
    expect(tableBlock).toBeTruthy();
    expect(tableBlock.headers).toHaveLength(4);
    expect(tableBlock.rows).toHaveLength(2);
    expect(tableBlock.rows[0][3]).toBe('30 ft.');
  });

  it('renders an HTML table with headers and cells', () => {
    render(<StructuredCodeBody text={sample} sectionMap={new Map()} />);
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('Fences and Landscaping Barriers')).toBeInTheDocument();
    expect(screen.getByText('30 ft.')).toBeInTheDocument();
  });

  it('nests a./b. under 1./2. and (1)/(i) under (a)', () => {
    const oakridge = [
      '1. Limitation on number.',
      '',
      '2. Enforcement.',
      '',
      'a. Misdemeanor penalty.',
      '',
      'i. First offense.',
      '',
      '3. Exceptions.',
    ].join('\n');
    const blocks = parseStructuredCodeBody(oakridge).filter((b) => b.type === 'clause');
    expect(blocks.map((b) => [b.marker, b.level])).toEqual([
      ['1.', 0],
      ['2.', 0],
      ['a.', 1],
      ['i.', 2],
      ['3.', 0],
    ]);

    const paren = ['(a) General.', '', '(1) Sub-item.', '', '(i) Detail.', '', '(b) Next.'].join('\n');
    const pBlocks = parseStructuredCodeBody(paren).filter((b) => b.type === 'clause');
    expect(pBlocks.map((b) => [b.marker, b.level])).toEqual([
      ['(a)', 0],
      ['(1)', 1],
      ['(i)', 2],
      ['(b)', 0],
    ]);
  });

  it('parses and renders image figures with optional captions and blocks unsafe URLs', () => {
    const withImg = [
      '1. ZONING MAP:',
      '',
      '![R-1 Setback Diagram](/api/codification/images/5/abc123def456.png)',
      '*Figure 1: R-1 Setback Diagram*',
      '',
      '![Bad](javascript:alert(1))',
    ].join('\n');

    render(<StructuredCodeBody text={withImg} sectionMap={new Map()} />);
    const img = screen.getByRole('img', { name: 'R-1 Setback Diagram' });
    expect(img).toHaveAttribute('src', '/api/codification/images/5/abc123def456.png');
    expect(screen.getByText('Figure 1: R-1 Setback Diagram')).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: 'Bad' })).not.toBeInTheDocument();
  });

  it.each(['/api/backup/export', 'https://example.com/a.png'])('asks for nothing at %s, which is no picture of the city', (url) => {
    const map = '![Map](/api/codification/images/5/abc123def456.png)';
    const text = `![Alone](${url})\n\nA line with ![Inside](${url}) and ${map}`;
    render(<StructuredCodeBody text={text} sectionMap={new Map()} />);
    expect(screen.getAllByRole('img')).toHaveLength(1);
    expect(screen.getByRole('img', { name: 'Map' })).toHaveAttribute('src', '/api/codification/images/5/abc123def456.png');
  });

  it('shows a long line of unclosed pictures without freezing the page', () => {
    const started = performance.now();
    render(<StructuredCodeBody text={'!['.repeat(60_000)} sectionMap={new Map()} />);
    expect(performance.now() - started).toBeLessThan(2500);
  });
});

describe('clauses typed one to a line', () => {
  const parsed = (body) => parseStructuredCodeBody(body).map((b) => [b.type, b.marker || '', b.text]);

  it('are shown one to a line, with wrapped lines kept with their clause', () => {
    expect(parsed('The following apply:\r\n(a) Dogs are leashed\r\nat all times.\r\n  (b) Cats are not.\r\n(Ord. 12)')).toEqual([
      ['paragraph', '', 'The following apply:'],
      ['clause', '(a)', 'Dogs are leashed at all times.'],
      ['clause', '(b)', 'Cats are not.'],
      ['history', '', '(Ord. 12)'],
    ]);
  });

  it('leaves wrapped text and tables as they were', () => {
    expect(parsed('A sentence wrapped\nover two lines.')).toEqual([['paragraph', '', 'A sentence wrapped\nover two lines.']]);
    expect(parseStructuredCodeBody('| Zone | Use |\n|---|---|\n(a) | b')[0].type).toBe('table');
  });
});
