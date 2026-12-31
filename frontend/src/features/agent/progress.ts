import type { Investigation, ProgressLine, Step, Turn } from '../../shared/api/types';

/** A turn, with the part of its answer that is already written. ``answer`` stays null until
 * it is whole and saved. */
export type LiveTurn = Turn & { writing?: string };

/** The steps with one more. Pieces of a thought make one, and so do pages in a row. */
function withStep(steps: Step[], step: Step): Step[] {
  const last = steps.at(-1);
  if (last?.kind !== step.kind || step.kind === 'read') return [...steps, step];
  return [
    ...steps.slice(0, -1),
    { ...last, text: last.text + step.text, sources: [...last.sources, ...step.sources] },
  ];
}

/** The discussion, with what the agent has just done. */
export function applyLine(investigation: Investigation, line: ProgressLine): Investigation {
  if (line.type === 'done') return line.investigation;
  if (line.type === 'error') return investigation;
  const change = (turn: LiveTurn): LiveTurn => {
    switch (line.type) {
      case 'thought': {
        const thought: Step = { kind: 'thought', text: line.text, tool: '', sources: [] };
        return { ...turn, steps: withStep(turn.steps, thought) };
      }
      case 'step':
        return { ...turn, steps: withStep(turn.steps, line.step) };
      case 'text':
        return { ...turn, writing: (turn.writing ?? '') + line.text };
    }
  };
  return {
    ...investigation,
    turns: investigation.turns.map((turn) => (turn.id === line.turn_id ? change(turn) : turn)),
  };
}

export const childrenOf = (turns: Turn[], id: string): Turn[] =>
  turns.filter((turn) => turn.parent_id === id);

/** How many branches end below a turn: the width it needs, side by side. */
export function countEnds(turns: Turn[], id: string): number {
  const children = childrenOf(turns, id);
  return children.length
    ? children.reduce((total, child) => total + countEnds(turns, child.id), 0)
    : 1;
}

/** Ids of a turn and of all that follows it. */
function branchFrom(turns: Turn[], id: string): Set<string> {
  const found = new Set([id]);
  // A turn always comes after its parent.
  for (const turn of turns) if (turn.parent_id && found.has(turn.parent_id)) found.add(turn.id);
  return found;
}

/** Ids of the turns in branches merged into others: nothing can follow them any more. */
export const setAside = (turns: Turn[]): Set<string> =>
  new Set(turns.flatMap(({ merged_id: id }) => (id ? [...branchFrom(turns, id)] : [])));

/** Last turns of the other branches that are still open and answered. */
export function openEnds(turns: Turn[], start: string): Turn[] {
  const closed = new Set([...setAside(turns), ...branchFrom(turns, start)]);
  return turns.filter(
    ({ id, answer }) => answer !== null && !closed.has(id) && childrenOf(turns, id).length === 0,
  );
}

/** Ids of the last turns of a branch: several if it has branches itself. */
export const endsOf = (turns: Turn[], start: string): string[] =>
  [...branchFrom(turns, start)].filter((id) => childrenOf(turns, id).length === 0);

/** The turn where the branch of a turn leaves the others. */
export function branchStart(turns: Turn[], turn: Turn): Turn {
  const parent = turns.find(({ id }) => id === turn.parent_id);
  return parent && childrenOf(turns, parent.id).length === 1 ? branchStart(turns, parent) : turn;
}

/** Whether a branch starts at this turn and can be merged into another one. */
export const canMerge = (turns: Turn[], turn: Turn): boolean =>
  turn.parent_id !== null &&
  turn.merged_id === null &&
  childrenOf(turns, turn.parent_id).length > 1 &&
  !setAside(turns).has(turn.id) &&
  [...branchFrom(turns, turn.id)].every((id) =>
    turns.some((other) => other.id === id && other.answer !== null),
  ) &&
  openEnds(turns, turn.id).length > 0;

/** Ids of the turns of one branch: those around a turn, between two forks. A branch has
 * one note at most: same rule as `branch_of` in the backend. */
export function branchOf(turns: Turn[], id: string): Set<string> {
  const found = new Set([id]);
  let step = turns.find((turn) => turn.id === id);
  while (step?.parent_id && childrenOf(turns, step.parent_id).length === 1) {
    found.add(step.parent_id);
    const parent = step.parent_id;
    step = turns.find((turn) => turn.id === parent);
  }
  let following = childrenOf(turns, id);
  while (following.length === 1) {
    found.add(following[0]!.id);
    following = childrenOf(turns, following[0]!.id);
  }
  return found;
}
