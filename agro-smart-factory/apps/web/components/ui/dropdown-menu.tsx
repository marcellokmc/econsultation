"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface MenuItem {
  label: ReactNode;
  onSelect: () => void;
  danger?: boolean;
  disabled?: boolean;
}

export function DropdownMenu({ trigger, items, label, align = "right", header }: { trigger: ReactNode; items: MenuItem[]; label: string; align?: "left" | "right"; header?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    ref.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-1 rounded-md p-1.5 text-brand-blue hover:bg-brand-grey"
      >
        {trigger}
      </button>
      {open && (
        <div id={id} role="menu" className={cn("absolute z-40 mt-1 min-w-52 rounded-md border border-slate-200 bg-white py-1 shadow-lg", align === "right" ? "right-0" : "left-0")}>
          {header && <div className="border-b border-slate-100 px-3 py-2 text-sm">{header}</div>}
          {items.map((it, i) => (
            <button
              key={i}
              type="button"
              role="menuitem"
              disabled={it.disabled}
              onClick={() => {
                setOpen(false);
                it.onSelect();
              }}
              className={cn("block w-full px-3 py-2 text-left text-sm hover:bg-brand-grey disabled:opacity-50", it.danger ? "text-danger" : "text-brand-blue")}
            >
              {it.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
