import { useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import { useTranslation } from 'react-i18next';

import type { Investigation, Turn } from '../../shared/api/types';
import CopyButton from '../../shared/ui/CopyButton';
import { primary, subtle } from '../../shared/ui/styles';
import AnswerText from '../documents/AnswerText';
import { useAllEntries } from '../entries/useEntries';
import AskForm from './AskForm';
import { CreatedNote, SummarizeBranch, type NoteEntry } from './BranchNote';
import MergeBranch from './MergeBranch';
import OptionPicker from './OptionPicker';
import { branchOf, canMerge, childrenOf, countEnds, setAside, type LiveTurn } from './progress';
import Reasoning from './Reasoning';
import Urgent from './Urgent';
import { useAnswer } from './useInvestigations';
import { FORK_HEIGHT, LINE_X, useMergeLines } from './useMergeLines';
import { useTurnName } from './useTurnName';

/** Colours of the branches, in turn. All of them are readable on every theme. */
const colors = [
  'text-violet',
  'text-(--chart-steps)',
  'text-(--chart-heart)',
  'text-(--chart-sleep)',
];
const colorOf = (turn: Turn) => colors[(Number(turn.id.split('_')[1]) - 1) % colors.length]!;

/** Narrowest a branch can be and stay readable. */
const COLUMN_REM = 18;

/** One dot on the line of its branch, with what it stands for. */
function Dot({
  color,
  label,
  start = false,
  hollow = false,
  action,
  children,
}: {
  color: string;
  label: string;
  /** The very first one: no line comes to it. */
  start?: boolean;
  hollow?: boolean;
  /** At the right of the label. */
  action?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <li className="group relative ps-8 pb-6">
      <span aria-hidden="true" className={color}>
        <span
          className={`absolute ${start ? 'top-2' : 'top-0'} bottom-0 left-[7px] w-0.5 bg-current group-last:bottom-auto group-last:h-4`}
        />
        <span
          className={`absolute top-1 left-0 size-4 rounded-full border-[3px] border-current ${hollow ? 'bg-(--glass-solid)' : 'bg-current'}`}
        />
      </span>
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-bold">{label}</p>
        {action && <div className="-my-3">{action}</div>}
      </div>
      {children && <div className="mt-1.5 text-sm">{children}</div>}
    </li>
  );
}

/** Left edge of each column of a fork, measured so the branch curves can reach it. */
function useColumnOffsets(list: RefObject<HTMLUListElement | null>, count: number) {
  const [offsets, setOffsets] = useState<number[]>([]);
  useLayoutEffect(() => {
    const element = list.current;
    if (!element) return;
    // Not offsetLeft: it is rounded, which shifts the curve beside the line it joins.
    const measure = () => {
      const { left } = element.getBoundingClientRect();
      const columns = Array.from(element.children);
      setOffsets(columns.map((column) => column.getBoundingClientRect().left - left));
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(measure);
    Array.from(element.children).forEach((column) => observer.observe(column));
    return () => observer.disconnect();
  }, [list, count]);
  return offsets;
}

interface GraphProps {
  discussion: Investigation;
  /** Whether the agent is working on it. */
  running: boolean;
}

/** The discussion like a git graph: a dot per step, and a column per branch. */
export default function DiscussionGraph({ discussion, running }: GraphProps) {
  const { t } = useTranslation();
  const first = discussion.turns.find((turn) => turn.parent_id === null);
  const graph = useRef<HTMLDivElement>(null);
  const lines = useMergeLines(graph, discussion.turns);
  const entries = useAllEntries();
  const notes = (entries.data ?? []).filter(
    (entry): entry is NoteEntry =>
      entry.kind === 'note' && entry.investigation_ids.includes(discussion.id),
  );
  if (!first) return null;
  const colorAt = (id: string) => colorOf(discussion.turns.find((turn) => turn.id === id) ?? first);
  return (
    <div className="overflow-x-auto p-1">
      <div ref={graph} className="relative">
        {/* First, so that it stays behind the text of the columns it crosses. */}
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute top-0 left-0 size-full overflow-visible"
        >
          {lines.map(({ start, path }) => (
            <path
              key={path}
              data-merge-line={start}
              d={path}
              className={`fill-none stroke-2 stroke-current ${colorAt(start)}`}
            />
          ))}
        </svg>
        <ol aria-label={t('agent.graph')}>
          <Dot color={colorOf(first)} label={t(`kind.${discussion.about}`)} start>
            <p className="break-words">{discussion.name}</p>
          </Dot>
          <TurnDots
            turn={first}
            color={colorOf(first)}
            discussion={discussion}
            running={running}
            notes={notes}
          />
        </ol>
      </div>
    </div>
  );
}

/** A turn, then what follows it: in the same column, or in one column per branch. */
function TurnDots({
  turn,
  color,
  discussion,
  running,
  notes,
}: GraphProps & { turn: LiveTurn; color: string; notes: NoteEntry[] }) {
  const { t } = useTranslation();
  const [asking, setAsking] = useState(false);
  const { mutate: getAnswer } = useAnswer();
  const { turns } = discussion;
  const nameOf = useTurnName(turns);
  const aside = setAside(turns).has(turn.id);
  const children = childrenOf(turns, turn.id);
  const answered = turn.answer !== null;
  const text = turn.answer ?? turn.writing;
  const [next] = children;
  const note = notes.find(({ turn_id }) => turn_id === turn.id);
  const branch = branchOf(turns, turn.id);
  const branchNote = notes.find(({ turn_id }) => turn_id && branch.has(turn_id));
  const atEnd = answered && !next;
  const forkRef = useRef<HTMLUListElement>(null);
  const offsets = useColumnOffsets(forkRef, children.length);

  return (
    <>
      {turn.merged_id && (
        <li
          aria-hidden="true"
          data-merge-gap={turn.id}
          className={`relative ${color}`}
          style={{ minHeight: FORK_HEIGHT }}
        >
          <span className="absolute inset-y-0 left-[7px] w-0.5 bg-current" />
        </li>
      )}
      <Dot
        color={color}
        label={
          turn.merged_id
            ? t('agent.mergeDone')
            : turn.option
              ? t('agent.option')
              : t('agent.question')
        }
      >
        <p className="break-words whitespace-pre-line">{nameOf(turn)}</p>
        {turns.some((other) => other.merged_id === turn.id) && (
          <p className="mt-1 font-bold text-muted">{t('agent.aside')}</p>
        )}
        {canMerge(turns, turn) && (
          <MergeBranch id={discussion.id} turns={turns} start={turn} disabled={running} />
        )}
      </Dot>
      <Dot color={color} label={t('agent.reasoning')}>
        {(answered || running) && <Reasoning steps={turn.steps} live={!answered} />}
        {!answered && !running && (
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <p className="text-muted">{t('agent.waiting')}</p>
            <button type="button" className={subtle} onClick={() => getAnswer(discussion.id)}>
              {t('agent.resume')}
            </button>
          </div>
        )}
      </Dot>
      {text !== undefined && (
        <Dot
          color={color}
          label={t('agent.answer')}
          action={
            turn.answer !== null && (
              <CopyButton
                iconOnly
                label={t('agent.copyAnswer')}
                text={[
                  turn.urgent && `🚨 **${t('agent.urgent')}** ${turn.urgent_reason}`,
                  turn.answer.trim(),
                  t('agent.disclaimer'),
                ]
                  .filter(Boolean)
                  .join('\n\n')}
              />
            )
          }
        >
          <div className="glass-layer space-y-3 rounded-[20px] p-4" aria-busy={!answered}>
            {turn.urgent && <Urgent reason={turn.urgent_reason} />}
            <AnswerText text={text} />
            <p className="text-xs text-muted">{t('agent.disclaimer')}</p>
          </div>
          {answered && next && !aside && !asking && (
            <button
              type="button"
              className={`${subtle} mt-2`}
              disabled={running}
              onClick={() => setAsking(true)}
            >
              {t('agent.askHere')}
            </button>
          )}
          {answered && next && !aside && asking && (
            <div className="mt-2">
              <AskForm
                id={discussion.id}
                turnId={turn.id}
                disabled={running}
                onAsked={() => setAsking(false)}
              />
            </div>
          )}
        </Dot>
      )}
      {answered && turn.options.length > 0 && (
        <Dot color={color} label={t('agent.choose')}>
          <OptionPicker
            id={discussion.id}
            turn={turn}
            opened={children.flatMap((child) => child.option ?? [])}
            disabled={running || aside}
            buttonClass={next ? subtle : primary}
          />
        </Dot>
      )}
      {(note || atEnd) && (
        <Dot color={color} label={t('agent.note')} hollow={!note}>
          {note && <CreatedNote note={note} />}
          {atEnd && !note && (
            <SummarizeBranch id={discussion.id} turn={turn} note={branchNote} disabled={running} />
          )}
        </Dot>
      )}
      {answered && !next && !aside && (
        <Dot color={color} label={t('agent.followUp')} hollow>
          <AskForm id={discussion.id} turnId={turn.id} disabled={running} />
        </Dot>
      )}
      {/* The line goes on to where the branch is merged. */}
      {aside && !next && <li aria-hidden="true" data-branch-end={turn.id} />}
      {children.length === 1 && next && (
        <TurnDots
          turn={next}
          color={color}
          discussion={discussion}
          running={running}
          notes={notes}
        />
      )}
      {children.length > 1 && (
        <li className="relative">
          <svg
            aria-hidden="true"
            className="pointer-events-none absolute top-0 left-0 w-full overflow-visible"
            height={FORK_HEIGHT}
          >
            {children.map((child, number) => {
              const x = (offsets[number] ?? 0) + LINE_X;
              return (
                <path
                  key={child.id}
                  d={`M${LINE_X} 0 C${LINE_X} ${FORK_HEIGHT * 0.75} ${x} ${FORK_HEIGHT * 0.25} ${x} ${FORK_HEIGHT}`}
                  className={`fill-none stroke-2 stroke-current ${colorOf(child)}`}
                />
              );
            })}
          </svg>
          <ul
            ref={forkRef}
            className="flex gap-4"
            aria-label={t('agent.fork', { count: children.length })}
          >
            {children.map((child) => {
              const ends = countEnds(turns, child.id);
              return (
                <li
                  key={child.id}
                  className="relative"
                  style={{ flex: `${ends} 1 0`, minWidth: `${ends * COLUMN_REM + ends - 1}rem` }}
                >
                  <ol
                    style={{ paddingTop: FORK_HEIGHT }}
                    aria-label={t('agent.branch', { name: nameOf(child) })}
                  >
                    <TurnDots
                      turn={child}
                      color={colorOf(child)}
                      discussion={discussion}
                      running={running}
                      notes={notes}
                    />
                  </ol>
                </li>
              );
            })}
          </ul>
        </li>
      )}
    </>
  );
}
