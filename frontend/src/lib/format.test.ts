import { describe, expect, it } from 'vitest';
import { formatDuration, formatRain, formatSnow, formatWind, parseCoordinates } from './format';

describe('threshold-aware weather formatting (OD-3)', () => {
  it('never rounds wind up into the next band', () => {
    expect(formatWind(54.96)).toBe('54.9 mph');
    expect(formatWind(34.99)).toBe('34.9 mph');
    expect(formatWind(35)).toBe('35.0 mph');
  });
  it('shows No-Travel open intervals', () => {
    expect(formatRain(1.0)).toBe('1.00 in/hr');
    expect(formatRain(1.004)).toBe('> 1.00 in/hr');
    expect(formatSnow(3.01)).toBe('> 3.0 in/hr');
    expect(formatRain(0.249)).toBe('0.24 in/hr');
  });
  it('shows missing values as a dash', () => {
    expect(formatWind(null)).toBe('—');
  });
});

describe('misc', () => {
  it('formats durations', () => {
    expect(formatDuration(53106)).toBe('14 h 45 min');
    expect(formatDuration(600)).toBe('10 min');
  });
  it('parses coordinates', () => {
    expect(parseCoordinates('41.8781, -87.6298')).toEqual({ lat: 41.8781, lon: -87.6298 });
    expect(parseCoordinates('91, 0')).toBeNull();
    expect(parseCoordinates('Chicago')).toBeNull();
  });
});
