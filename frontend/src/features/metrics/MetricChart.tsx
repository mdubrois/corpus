import { useState, type KeyboardEvent, type PointerEvent } from 'react';

import { formatDate } from '../../shared/i18n/format';
import { CHART_HEIGHT, CHART_WIDTH, nearestPoint, placePoints, type Point } from './chartPoints';
import Sparkline from './Sparkline';

/** Large chart that shows the value under the mouse or finger. It is a slider for the
 * keyboard and screen readers: the arrow keys go from one measurement to the next. */
export default function MetricChart({
  points,
  from,
  to,
  color,
  label,
  formatValue,
  sourceName,
  height,
}: {
  points: Point[];
  from: Date;
  to: Date;
  color: string;
  label: string;
  formatValue: (value: number) => string;
  /** Name of the tracker a point comes from. Typed points have none. */
  sourceName?: (source: NonNullable<Point['source']>) => string;
  height?: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const coords = placePoints(points, from, to);
  const last = points.length - 1;
  const current = Math.min(active ?? last, last);
  const point = points[current];
  const coord = coords[current];
  if (!point || !coord) return null;

  const date = formatDate(point.occurred_at, { day: 'numeric', month: 'short' });
  const value = formatValue(point.value);
  const source = point.source && sourceName?.(point.source);
  const left = `${(coord.x / CHART_WIDTH) * 100}%`;
  const top = `${(coord.y / CHART_HEIGHT) * 100}%`;

  const follow = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    if (!box.width) return;
    setActive(nearestPoint(coords, ((event.clientX - box.left) / box.width) * CHART_WIDTH));
  };
  const move = (event: KeyboardEvent) => {
    const targets: Record<string, number> = {
      ArrowLeft: current - 1,
      ArrowDown: current - 1,
      ArrowRight: current + 1,
      ArrowUp: current + 1,
      Home: 0,
      End: last,
    };
    const target = targets[event.key];
    if (target === undefined) return;
    event.preventDefault();
    setActive(Math.min(last, Math.max(0, target)));
  };

  return (
    <div
      role="slider"
      tabIndex={0}
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={last}
      aria-valuenow={current}
      aria-valuetext={[date, value, source].filter(Boolean).join(' · ')}
      className="relative touch-pan-y rounded-md"
      onPointerDown={follow}
      onPointerMove={follow}
      // After a tap the value stays, until the focus goes elsewhere.
      onPointerLeave={(event) => event.pointerType !== 'touch' && setActive(null)}
      onPointerCancel={() => setActive(null)}
      onFocus={() => setActive((index) => index ?? last)}
      onBlur={() => setActive(null)}
      onKeyDown={move}
    >
      <Sparkline points={points} from={from} to={to} color={color} height={height} detailed />
      {active !== null && (
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          <span className="absolute inset-y-0 w-px bg-line" style={{ left }} />
          <span
            className="absolute size-3 -translate-1/2 rounded-full border-2 border-(--glass-solid)"
            style={{ left, top, backgroundColor: color }}
          />
          {/* Shifted by its own position, so that it never leaves the chart sideways. */}
          <span
            className="absolute z-10 rounded-md border border-line bg-(--glass-solid) px-2 py-1 text-sm whitespace-nowrap text-muted shadow-md"
            style={{ left, top, transform: `translate(-${left}, calc(-100% - 10px))` }}
          >
            {date}
            {' · '}
            <strong className="text-ink">{value}</strong>
            {source && ` · ${source}`}
          </span>
        </div>
      )}
    </div>
  );
}
