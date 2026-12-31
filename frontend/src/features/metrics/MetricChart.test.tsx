import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import MetricChart from './MetricChart';

afterEach(() => vi.restoreAllMocks());

function renderChart() {
  render(
    <MetricChart
      points={[
        { occurred_at: '2026-01-02T12:00:00Z', value: 51, source: null },
        { occurred_at: '2026-01-04T12:00:00Z', value: 62, source: 'withings' },
        { occurred_at: '2026-01-06T12:00:00Z', value: 58, source: 'garmin' },
      ]}
      from={new Date('2026-01-01T12:00:00Z')}
      to={new Date('2026-01-08T12:00:00Z')}
      color="red"
      label="Resting heart rate"
      formatValue={(value) => `${value} bpm`}
      sourceName={(source) => `from ${source}`}
    />,
  );
  const chart = screen.getByRole('slider', { name: 'Resting heart rate' });
  vi.spyOn(chart, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 120, 128));
  return chart;
}

it('shows the value closest to the mouse, and hides it when the mouse leaves', () => {
  const chart = renderChart();
  expect(screen.queryByText('62 bpm')).toBeNull();
  // MouseEvent: jsdom does not give a position to pointer events.
  fireEvent(chart, new MouseEvent('pointermove', { bubbles: true, clientX: 50 }));
  expect(screen.getByText('62 bpm')).toBeTruthy();
  fireEvent(chart, new MouseEvent('pointermove', { bubbles: true, clientX: 5 }));
  expect(screen.getByText('51 bpm')).toBeTruthy();
  fireEvent.pointerLeave(chart);
  expect(screen.queryByText('51 bpm')).toBeNull();
});

it('goes through the values with the keyboard', () => {
  const chart = renderChart();
  fireEvent.focus(chart);
  expect(screen.getByText('58 bpm')).toBeTruthy();
  fireEvent.keyDown(chart, { key: 'ArrowLeft' });
  expect(chart.getAttribute('aria-valuetext')).toContain('62 bpm');
  fireEvent.keyDown(chart, { key: 'Home' });
  expect(screen.getByText('51 bpm')).toBeTruthy();
});
