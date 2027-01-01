import { useId, type KeyboardEvent, type ReactNode } from 'react';

/** Tabs above the panel of the selected one. The arrows, Home and End move between them. */
export default function Tabs<Name extends string>({
  label,
  tabs,
  selected,
  onSelect,
  children,
}: {
  label: string;
  tabs: Record<Name, string>;
  selected: Name;
  onSelect: (name: Name) => void;
  children: ReactNode;
}) {
  const id = useId();
  const names = Object.keys(tabs) as Name[];
  const move = (event: KeyboardEvent) => {
    const index = names.indexOf(selected);
    const target = {
      ArrowRight: (index + 1) % names.length,
      ArrowLeft: (index - 1 + names.length) % names.length,
      Home: 0,
      End: names.length - 1,
    }[event.key];
    const name = target === undefined ? undefined : names[target];
    if (!name) return;
    event.preventDefault();
    onSelect(name);
    document.getElementById(`${id}-${name}`)?.focus();
  };
  return (
    <div className="space-y-4">
      <div role="tablist" aria-label={label} className="flex flex-wrap gap-2" onKeyDown={move}>
        {names.map((name) => (
          <button
            key={name}
            id={`${id}-${name}`}
            type="button"
            role="tab"
            aria-selected={name === selected}
            aria-controls={`${id}-panel`}
            tabIndex={name === selected ? 0 : -1}
            onClick={() => onSelect(name)}
            className={`glass-button min-h-11 rounded-full px-4 text-sm ${name === selected ? 'glass-layer font-bold text-violet' : 'border border-transparent font-semibold text-muted hover:text-ink'}`}
          >
            {tabs[name]}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-${selected}`}>
        {children}
      </div>
    </div>
  );
}
