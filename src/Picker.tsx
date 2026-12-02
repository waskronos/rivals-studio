import React, { useEffect, useMemo, useRef, useState } from 'react';

// A small searchable dropdown. We use it instead of a native <select> because
// the native popup is drawn by the OS, not by the page, and in Electron it can
// fail to open when the page re-renders at the wrong moment. This one is plain
// HTML, so it always opens, and it can be filtered by typing.

export type PickerOption = { value: string; label: string; hint?: string };

type Props = {
  label: string; // used for screen readers
  value: string;
  options: PickerOption[];
  onChange: (value: string) => void;
  placeholder?: string;
  disabled?: boolean;
};

export default function Picker({ label, value, options, onChange, placeholder = 'Select', disabled = false }: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const box = useRef<HTMLDivElement>(null);

  // While the menu is open: close it on an outside click or on Escape.
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', away);
    document.addEventListener('keydown', esc);
    return () => {
      document.removeEventListener('mousedown', away);
      document.removeEventListener('keydown', esc);
    };
  }, [open]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? options.filter(o => o.label.toLowerCase().includes(q)) : options;
  }, [options, query]);

  const current = options.find(o => o.value === value);

  return (
    <div className="picker" ref={box}>
      <button
        type="button"
        className="picker-button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label}
        onClick={() => {
          setOpen(!open);
          setQuery('');
        }}
      >
        <span className={current ? '' : 'picker-placeholder'}>{current?.label || placeholder}</span>
        <i aria-hidden="true" />
      </button>
      {open && (
        <div className="picker-menu">
          <input
            autoFocus
            aria-label={'Filter ' + label}
            placeholder="Type to filter"
            value={query}
            onChange={e => setQuery(e.target.value)}
          />
          <ul role="listbox" aria-label={label}>
            {shown.map(o => (
              <li key={o.value}>
                <button
                  type="button"
                  role="option"
                  aria-selected={o.value === value}
                  className={o.value === value ? 'picked' : ''}
                  onClick={() => {
                    onChange(o.value);
                    setOpen(false);
                  }}
                >
                  <span>{o.label}</span>
                  {o.hint && <small>{o.hint}</small>}
                </button>
              </li>
            ))}
            {!shown.length && <li className="picker-empty">No matches</li>}
          </ul>
        </div>
      )}
    </div>
  );
}
