"use client";

import { useState, type ReactNode } from "react";
import { Dialog } from "./dialog";
import { Button } from "./button";
import { Label, Textarea } from "./input";
import { t } from "@/lib/i18n/fr";

export interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: ReactNode;
  confirmLabel?: string;
  tone?: "primary" | "danger" | "warning";
  /** Ask for a mandatory (or optional) reason passed to onConfirm. */
  reason?: "required" | "optional";
  reasonLabel?: string;
  loading?: boolean;
  children?: ReactNode;
  onConfirm: (reason: string) => void | Promise<void>;
}

/** Confirmation for sensitive actions (release, reject, close, validate, approve, suspend...). */
export function ConfirmDialog({ open, onOpenChange, title, description, confirmLabel = t.common.confirm, tone = "primary", reason, reasonLabel = t.common.reason, loading, children, onConfirm }: ConfirmDialogProps) {
  const [text, setText] = useState("");
  const [touched, setTouched] = useState(false);
  const invalid = reason === "required" && text.trim() === "";
  const close = (o: boolean) => {
    if (!o) {
      setText("");
      setTouched(false);
    }
    onOpenChange(o);
  };
  return (
    <Dialog
      open={open}
      onOpenChange={close}
      title={title}
      description={description}
      size="sm"
      footer={
        <>
          <Button variant="outline" onClick={() => close(false)}>
            {t.common.cancel}
          </Button>
          <Button
            variant={tone}
            loading={loading}
            onClick={async () => {
              setTouched(true);
              if (invalid) return;
              try {
                await onConfirm(text.trim());
              } catch {
                // errors are reported by the caller (toast); keep the dialog open
              }
            }}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {children}
      {reason && (
        <div className="mt-2">
          <Label htmlFor="confirm-reason">
            {reasonLabel} {reason === "optional" && <span className="text-slate-400">{t.common.optional}</span>}
          </Label>
          <Textarea id="confirm-reason" value={text} onChange={(e) => setText(e.target.value)} aria-invalid={touched && invalid} data-autofocus />
          {touched && invalid && <p className="mt-1 text-xs text-danger">{t.common.required}</p>}
        </div>
      )}
    </Dialog>
  );
}
