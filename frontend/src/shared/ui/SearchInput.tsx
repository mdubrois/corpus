import { control } from './styles';

/** Field to search by words. Its text is not kept by the browser. */
export default function SearchInput({
  label,
  placeholder = label,
  value,
  onChange,
  className = 'min-w-52 flex-1 basis-52',
}: {
  label: string;
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  className?: string;
}) {
  return (
    <input
      type="search"
      enterKeyHint="search"
      aria-label={label}
      placeholder={placeholder}
      className={`${control} ${className}`}
      maxLength={200}
      autoComplete="off"
      value={value}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}
