import { useId } from 'react';

import { CHART_HEIGHT, CHART_WIDTH, placePoints, type Point } from './chartPoints';

/** Line over time. Points are placed by date, so gaps between measurements show. */
export default function Sparkline({
  points,
  from,
  to,
  color,
  detailed = false,
  height = 'h-32',
}: {
  points: Point[];
  from: Date;
  to: Date;
  color: string;
  detailed?: boolean;
  /** Height of the detailed chart. */
  height?: string;
}) {
  const id = useId();
  const coords = placePoints(points, from, to);
  const first = coords[0];
  const last = coords.at(-1);
  if (!first || !last) return null;
  const line = coords.map(({ x, y }) => `${x},${y}`).join(' L');
  return (
    <svg
      viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
      className={detailed ? `${height} w-full` : 'w-[85px] shrink-0 sm:w-[104px]'}
      aria-hidden="true"
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
          <stop stopColor={color} stopOpacity=".2" />
          <stop offset="1" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      {detailed && (
        <path
          d="M4 9H116M4 26H116M4 43H116"
          stroke="var(--line)"
          strokeWidth="1"
          vectorEffect="non-scaling-stroke"
        />
      )}
      <path d={`M${line} L${last.x},49 L${first.x},49 Z`} fill={`url(#${id})`} />
      <path
        d={`M${line}`}
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
      {/* Zero-length round-capped line: stays a circle when the chart is stretched. */}
      <path
        d={`M${last.x},${last.y}h.001`}
        stroke={color}
        strokeWidth="6"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
