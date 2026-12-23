import {
  ArrowRight,
  Crosshair,
  Hand,
  MapPin,
  Minus,
  PersonStanding,
  Plus,
  Radar,
  RotateCcw,
} from 'lucide-react';
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { BodyPin, PlacedEntry, Zone } from '../../shared/api/types';
import { eyebrow, panel, textAction } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import { placedKinds, usePlacedEntries } from '../entries/useEntries';
import { useShell } from '../layout/shellContext';
import type { CameraCommand, ScenePin, Selection } from './three/BodyScene';
import { kindColors, painColors } from './pinColors';
import { hasWebGL } from './three/webgl';
import ZoneOptions from './ZoneOptions';
import type { Figure, Side } from './zones';

/** three.js is only downloaded when the body is shown in 3D. */
const BodyScene = lazy(() => import('./three/BodyScene'));

const none: PlacedEntry[] = [];

export default function BodyPanel() {
  const { t } = useTranslation();
  const { openEntry } = useShell();
  const saved = usePlacedEntries().data ?? none;
  // The figure is the one chosen in the settings.
  const { data: session } = useSession();
  const figure: Figure = session?.body_model ?? 'female';
  const [side, setSide] = useState<Side>('front');
  // The camera is moved by commands, and the selection may be an exact spot on the surface.
  const [supported] = useState(hasWebGL);
  const [failed, setFailed] = useState(false);
  const showError = useCallback(() => setFailed(true), []);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [command, setCommand] = useState<CameraCommand | null>(null);
  const label = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);

  // Until the user picks something, show the latest entry.
  // A new pin, once saved, is that entry.
  const savedDraft =
    selection?.pin && !selection.entryId
      ? saved.find((s) => s.pin && samePin(s.pin, selection.pin))
      : undefined;
  const current: Selection = savedDraft
    ? toSelection(savedDraft)
    : (selection ?? (saved[0] ? toSelection(saved[0]) : { zone: 'left_knee' }));
  const zone = current.zone;
  const draft = !current.entryId && Boolean(current.pin);
  const entry = current.entryId
    ? saved.find((s) => s.id === current.entryId)
    : draft
      ? undefined
      : saved.find((s) => s.zone === zone);

  const move = useCallback(
    (type: 'zoomIn' | 'zoomOut' | 'reset' | 'focus') => setCommand({ type, at: Date.now() }),
    [],
  );
  const zoomButtons = [
    { icon: Plus, label: t('body.zoomIn'), run: () => move('zoomIn') },
    { icon: Minus, label: t('body.zoomOut'), run: () => move('zoomOut') },
    { icon: Crosshair, label: t('body.focus'), run: () => move('focus'), keys: 'f' },
    { icon: RotateCcw, label: t('body.resetZoom'), run: () => move('reset') },
  ];

  // F centres the camera on the selected pin, unless the user is typing.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== 'f' || event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest('input, textarea, select, dialog, [contenteditable]')) return;
      event.preventDefault();
      move('focus');
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [move]);

  const turn = (value: Side) => {
    setSide(value);
    setCommand({ type: 'turn', side: value, at: Date.now() });
  };
  const select = (value: Selection, focus = false) => {
    setSelection(value);
    if (focus) setCommand({ type: 'focus', at: Date.now() });
  };

  const pins = useMemo<ScenePin[]>(() => {
    // Every pinned entry; an entry without a pin stands on its zone, once per zone.
    const zonesShown = new Set<Zone>();
    return saved.flatMap((s) => {
      if (s.pin) return [{ id: s.id, zone: s.zone, look: s, pin: s.pin }];
      if (zonesShown.has(s.zone)) return [];
      zonesShown.add(s.zone);
      return [{ id: s.id, zone: s.zone, look: s }];
    });
  }, [saved]);
  const shownKinds = placedKinds.filter((kind) => pins.some((pin) => pin.look.kind === kind));

  return (
    <section className={panel} aria-labelledby="body-heading">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-5 sm:px-6">
        <div>
          <p className={`mb-1 ${eyebrow}`}>{t('body.eyebrow')}</p>
          <h2 id="body-heading" className="font-display text-[24px] font-extrabold tracking-tight">
            {t('nav.body')}
          </h2>
          <p className="mt-1 text-sm text-muted">{t('body.subtitle3d')}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Segmented
            label={t('body.side')}
            options={['front', 'back'] as const}
            value={side}
            onChange={turn}
          />
        </div>
      </div>
      <div className="body-stage relative isolate mx-4 mt-4 h-[460px] overflow-hidden rounded-[23px] border border-line sm:mx-5 sm:h-[580px]">
        {supported && !failed ? (
          <>
            <div role="img" aria-label={t('body.scene')} className="absolute inset-0">
              <Suspense fallback={<StageLoading />}>
                <BodyScene
                  figure={figure}
                  pins={pins}
                  selection={current}
                  command={command}
                  label={label}
                  onPick={(value) => select(value)}
                  onSideChange={setSide}
                  onReady={setReady}
                  onError={showError}
                />
              </Suspense>
              {!ready && (
                <div className="pointer-events-none absolute inset-0">
                  <StageLoading />
                </div>
              )}
            </div>
            <div
              ref={label}
              aria-hidden="true"
              className="pointer-events-none absolute top-0 left-0 opacity-0 transition-opacity duration-200"
            >
              <div className="glass-layer ml-4 -translate-y-1/2 rounded-full px-3 py-1 text-xs font-bold whitespace-nowrap text-ink shadow-md">
                {t(`zones.${zone}`)}
                {entry &&
                  ` · ${entry.kind === 'symptom' ? `${entry.severity}/10` : t(`kind.${entry.kind}`)}`}
              </div>
            </div>
            <ZoneList
              zone={zone}
              onSelect={(id) => {
                const last = saved.find((s) => s.zone === id);
                select(last ? toSelection(last) : { zone: id }, true);
              }}
            />
            <p className="glass-layer pointer-events-none absolute bottom-3 left-3 hidden items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-bold text-ink sm:flex">
              <Hand size={13} aria-hidden="true" />
              {t('body.hint')}
            </p>
          </>
        ) : (
          <p
            role="alert"
            className="grid size-full place-items-center px-6 text-center text-sm font-bold text-white/80"
          >
            {t('body.unsupported')}
          </p>
        )}
        <div className="glass-layer pointer-events-none absolute top-3 left-3 flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-xs font-bold tracking-wider text-ink uppercase">
          <Radar size={13} aria-hidden="true" />
          {t(`body.${figure}`)} · {t(`body.${side}`)}
          {' · 3D'}
        </div>
        <div className="glass-layer absolute right-3 bottom-3 flex flex-col rounded-full p-0.5 shadow-md">
          {zoomButtons.map(({ icon: Icon, label: name, run, keys }) => (
            <button
              key={name}
              type="button"
              aria-label={name}
              aria-keyshortcuts={keys}
              title={keys ? `${name} (${keys.toUpperCase()})` : name}
              onClick={run}
              className="glass-button grid size-11 place-items-center rounded-full text-ink hover:bg-lavender"
            >
              <Icon size={16} />
            </button>
          ))}
        </div>
      </div>
      {shownKinds.length > 0 && (
        <ul
          aria-label={t('body.legend')}
          className="flex flex-wrap gap-x-4 gap-y-1 px-5 pt-3 text-xs font-bold text-muted sm:px-6"
        >
          {shownKinds.map((kind) => (
            <li key={kind} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="size-2.5 rounded-full"
                style={{ background: legend[kind] }}
              />
              {t(`kind.${kind}`)}
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center justify-between gap-x-4 px-5 py-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-2.5" aria-live="polite">
          <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-lavender text-violet">
            {draft ? (
              <MapPin size={19} aria-hidden="true" />
            ) : (
              <PersonStanding size={19} aria-hidden="true" />
            )}
          </span>
          <div>
            <p className="text-sm font-bold">{t(`zones.${zone}`)}</p>
            <p className="text-sm break-words text-muted">
              {draft
                ? t('body.newPin')
                : entry
                  ? entry.kind === 'symptom'
                    ? t('body.pain', { value: entry.severity })
                    : `${t(`kind.${entry.kind}`)} · ${entry.name}`
                  : t('body.noEntry')}
            </p>
          </div>
        </div>
        <button
          type="button"
          className={textAction}
          onClick={() => openEntry({ zone, pin: draft ? (current.pin ?? undefined) : undefined })}
        >
          {t(draft ? 'body.addHere' : 'entry.add')}
          <ArrowRight size={16} aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}

/** Colours of the pins; a symptom goes from light to strong pain. */
const legend = {
  symptom: `linear-gradient(90deg, ${painColors.light}, ${painColors.strong})`,
  ...kindColors,
};

const toSelection = (s: PlacedEntry): Selection => ({ zone: s.zone, pin: s.pin, entryId: s.id });
const samePin = (a: BodyPin, b?: BodyPin | null) =>
  Boolean(b) && a.position.every((value, i) => Math.abs(value - (b?.position[i] ?? NaN)) < 1e-4);

function StageLoading() {
  const { t } = useTranslation();
  return (
    <p role="status" className="grid size-full place-items-center text-sm font-bold text-white/70">
      {t('body.loading')}
    </p>
  );
}

/** The zones as a list, for the keyboard and screen readers: shown when focused. */
function ZoneList({ zone, onSelect }: { zone: Zone; onSelect: (zone: Zone) => void }) {
  const { t } = useTranslation();
  return (
    <label className="glass-layer sr-only top-14 left-3 rounded-2xl p-2 text-xs font-bold text-ink focus-within:not-sr-only focus-within:absolute">
      {t('body.zones')}
      <select
        value={zone}
        onChange={(event) => onSelect(event.target.value as Zone)}
        className="ml-2 min-h-11 rounded-full bg-(--glass-solid) px-3 text-sm"
      >
        <ZoneOptions selected={zone} />
      </select>
    </label>
  );
}

function Segmented<T extends Figure | Side>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: readonly T[];
  value: T;
  onChange: (value: T) => void;
}) {
  const { t } = useTranslation();
  const name = (option: Figure | Side) => t(`body.${option}`);
  return (
    <div role="group" aria-label={label} className="glass-layer inline-flex rounded-full p-0.5">
      {options.map((option) => (
        <button
          key={option}
          type="button"
          onClick={() => onChange(option)}
          aria-pressed={value === option}
          className={`glass-button min-h-11 rounded-full px-4 text-sm font-bold ${value === option ? 'bg-(--glass-solid) text-violet shadow-[0_2px_7px_var(--glass-shadow)]' : 'text-muted hover:text-ink'}`}
        >
          {name(option)}
        </button>
      ))}
    </div>
  );
}
