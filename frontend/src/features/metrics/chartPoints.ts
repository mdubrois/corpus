import type { MetricSeries } from '../../shared/api/types';

export type Point = MetricSeries['points'][number];

/** Size of the drawing area, in SVG units. It is stretched to the size on screen. */
export const CHART_WIDTH = 120;
export const CHART_HEIGHT = 50;
const LEFT = 4;
const RIGHT = 116;

/** Position of each point in the drawing area: by date, then by value. */
export function placePoints(points: Point[], from: Date, to: Date) {
  const values = points.map((point) => point.value);
  const low = Math.min(...values);
  const spread = Math.max(...values) - low;
  return points.map((point) => {
    const elapsed = new Date(point.occurred_at).getTime() - from.getTime();
    const share = Math.min(1, Math.max(0, elapsed / (to.getTime() - from.getTime())));
    const x = LEFT + share * (RIGHT - LEFT);
    const y = spread ? 43 - ((point.value - low) * 34) / spread : 26;
    return { x, y };
  });
}

/** Index of the point closest to a horizontal position, or -1 without points. */
export function nearestPoint(coords: { x: number }[], x: number): number {
  let nearest = -1;
  let distance = Infinity;
  coords.forEach((coord, index) => {
    const gap = Math.abs(coord.x - x);
    if (gap < distance) {
      nearest = index;
      distance = gap;
    }
  });
  return nearest;
}
