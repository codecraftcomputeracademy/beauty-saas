import { useId, useLayoutEffect, useRef, useState } from "react";

type AssignmentDropdownProps = {
  label: string;
  placeholder: string;
  empty: string;
  unavailable: string;
  options: { id: string; name: string }[];
  value: string[];
  onChange: (ids: string[]) => void;
  disabled: boolean;
  compact?: boolean;
};

export default function AssignmentDropdown({
  label, placeholder, empty, unavailable, options, value, onChange, disabled, compact,
}: AssignmentDropdownProps) {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const missing = value.filter(id => !options.some(option => option.id === id));
  const choices = [...options, ...missing.map(id => ({ id, name: unavailable }))];
  const summary = choices.filter(option => value.includes(option.id)).map(option => option.name).join(", ") ||
    (options.length ? placeholder : empty);

  // The native popover escapes the scrolling booking dialog. Keep it beside its trigger.
  useLayoutEffect(() => {
    const button = trigger.current;
    const panel = menu.current;
    if (!open || !button || !panel) return;
    const position = () => {
      const rect = button.getBoundingClientRect();
      if (rect.bottom < 0 || rect.top > window.innerHeight) {
        panel.hidePopover();
        return;
      }
      const width = Math.min(Math.max(208, rect.width), window.innerWidth - 16);
      const below = window.innerHeight - rect.bottom;
      const above = below < 240 && rect.top > below;
      Object.assign(panel.style, {
        width: `${width}px`,
        left: `${Math.max(8, Math.min(rect.left, window.innerWidth - width - 8))}px`,
        top: above ? "auto" : `${rect.bottom + 4}px`,
        bottom: above ? `${window.innerHeight - rect.top + 4}px` : "auto",
        maxHeight: `${Math.min(236, (above ? rect.top : below) - 12)}px`,
      });
    };
    position();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    return () => {
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", position, true);
    };
  }, [open, summary]);

  return (
    <div
      className={compact ? "w-40 max-w-full" : "mt-1 w-full"}
      onBlur={event => {
        if (open && event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) {
          menu.current?.hidePopover();
        }
      }}
    >
      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-label={label}
        aria-expanded={open}
        aria-describedby={`${id}-selection`}
        title={summary}
        disabled={disabled || !choices.length}
        className={`flex w-full items-center justify-between gap-2 border border-slate-200 bg-white text-left font-normal text-slate-800 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:cursor-not-allowed disabled:text-slate-500 ${compact ? "rounded-lg px-2 py-1.5 text-xs" : "rounded-xl px-3 py-2.5 text-sm"}`}
      >
        <span id={`${id}-selection`} className="truncate">{summary}</span>
        <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.5">
          <path d="m4 6 4 4 4-4" />
        </svg>
      </button>
      <div
        ref={menu}
        id={id}
        popover="auto"
        role="group"
        aria-label={`${label} options`}
        onBeforeToggle={event => setOpen(event.newState === "open")}
        className="fixed inset-auto m-0 overflow-y-auto overscroll-contain rounded-xl border border-slate-200 bg-white p-1 text-sm font-normal text-slate-800 shadow-lg"
      >
        {open && choices.map(option => (
          <label key={option.id} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 wrap-anywhere hover:bg-slate-50 has-checked:bg-indigo-50 focus-within:ring-2 focus-within:ring-inset focus-within:ring-indigo-300">
            <input
              type="checkbox"
              className="size-4 shrink-0 accent-indigo-700"
              checked={value.includes(option.id)}
              disabled={disabled}
              onChange={event => onChange(event.target.checked
                ? [...value, option.id]
                : value.filter(id => id !== option.id))}
            />
            {option.name}
          </label>
        ))}
      </div>
    </div>
  );
}
