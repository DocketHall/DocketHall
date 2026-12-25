import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../test/fetch.js';
import PointPicker from '../PointPicker.jsx';
import { latToWorldY, lonToWorldX, worldXToLon, worldYToLat } from '../mapTiles.js';

const AREA = /^Map\. Press to choose/;
const point = { lat: 45, lon: -93 };
afterEach(() => vi.unstubAllGlobals());

describe('choosing a place on a map', () => {
  it('turns map positions back into the same place', () => {
    expect(worldXToLon(lonToWorldX(-93, 15), 15)).toBeCloseTo(-93, 6);
    expect(worldYToLat(latToWorldY(45, 15), 15)).toBeCloseTo(45, 6);
  });

  it('chooses where it is pressed, and moves with the arrow keys', () => {
    const onPick = vi.fn();
    render(<PointPicker point={point} onPick={onPick} />);
    const area = screen.getByRole('button', { name: AREA });
    area.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 100 });
    fireEvent.click(area, { clientX: 150, clientY: 25, detail: 1 });
    expect(onPick.mock.lastCall[0].lon).toBeGreaterThan(-93);
    expect(onPick.mock.lastCall[0].lat).toBeGreaterThan(45);
    fireEvent.keyDown(area, { key: 'ArrowLeft' });
    expect(onPick.mock.lastCall[0].lon).toBeLessThan(-93);
    fireEvent.click(area, { detail: 0 });
    expect(onPick.mock.lastCall[0].lon).toBeCloseTo(-93, 6);
  });

  it('opens on the city when nothing is chosen yet', async () => {
    const calls = serveFetch({
      'GET /api/branding': () => reply({ city_title: 'Fairview' }),
      'GET https://nominatim.openstreetmap.org/search?format=json&limit=1&q=Fairview': () => reply([{ lat: '45', lon: '-93' }]),
    });
    render(<PointPicker point={null} onPick={vi.fn()} />);
    expect(await screen.findByRole('button', { name: AREA })).toBeInTheDocument();
    expect(calls).toHaveLength(2);
  });

  it('says so when the city cannot be found', async () => {
    serveFetch({ 'GET /api/branding': () => reply({ city_title: '' }) });
    render(<PointPicker point={null} onPick={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('The map cannot be shown'));
  });
});
