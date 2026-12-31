import { useLayoutEffect, useState, type RefObject } from 'react';

import type { Turn } from '../../shared/api/types';
import { endsOf } from './progress';

/** Height of the curves where a branch leaves or joins another, in pixels: tall enough to
 * be smooth. */
export const FORK_HEIGHT = 112;
/** Centre of the 2px lines: the 7px left offset plus half their width. */
export const LINE_X = 8;

export interface MergeLine {
  /** First turn of the branch that is merged. */
  start: string;
  path: string;
}

/** The lines from the end of each branch set aside to the turns that it is merged into.
 *
 * The graph marks both places: ``data-branch-end`` and ``data-merge-gap``. The gap is
 * stretched until the merge is below the end of the branch, so that lines only go down. */
export function useMergeLines(graph: RefObject<HTMLElement | null>, turns: Turn[]): MergeLine[] {
  const [lines, setLines] = useState<MergeLine[]>([]);
  useLayoutEffect(() => {
    const element = graph.current;
    if (!element) return;
    const find = (name: string, id: string) =>
      element.querySelector<HTMLElement>(`[data-${name}="${id}"]`);
    const measure = () => {
      const origin = element.getBoundingClientRect();
      const found: MergeLine[] = [];
      // In the order of the turns: a gap only moves the branches that are merged later.
      for (const { id, merged_id: start } of turns) {
        const gap = start && find('merge-gap', id);
        if (!start || !gap) continue;
        const ends = endsOf(turns, start).flatMap((end) => {
          const rect = find('branch-end', end)?.getBoundingClientRect();
          return rect ? [{ x: rect.left - origin.left + LINE_X, y: rect.top - origin.top }] : [];
        });
        const { left, top } = gap.getBoundingClientRect();
        const lowest = Math.max(top - origin.top, ...ends.map(({ y }) => y));
        const y = lowest + FORK_HEIGHT;
        gap.style.setProperty('height', `${y - (top - origin.top)}px`);
        const x = left - origin.left + LINE_X;
        for (const end of ends)
          found.push({
            start,
            path: `M${end.x} ${end.y} V${lowest} C${end.x} ${lowest + FORK_HEIGHT * 0.75} ${x} ${lowest + FORK_HEIGHT * 0.25} ${x} ${y}`,
          });
      }
      setLines((known) => (JSON.stringify(known) === JSON.stringify(found) ? known : found));
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    // Any column can grow alone, when details are opened.
    const observer = new ResizeObserver(measure);
    [element, ...element.querySelectorAll('ol')].forEach((list) => observer.observe(list));
    return () => observer.disconnect();
  }, [graph, turns]);
  return lines;
}
