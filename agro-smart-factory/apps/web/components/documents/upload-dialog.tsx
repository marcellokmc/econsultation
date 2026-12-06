"use client";

import { useEffect, useState } from "react";
import { Button, Dialog, Input, Label, Select, Textarea } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { describeError } from "@/lib/api";
import { ENUMS, enumOptions } from "@/lib/i18n/fr";

export const ACCEPTED_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt", ".odt", ".ods"];
const ACCEPT = ACCEPTED_EXTENSIONS.join(",");

export function fileProblem(file: File | null): string | null {
  if (!file) return "Choisissez un fichier.";
  const ext = file.name.includes(".") ? file.name.slice(file.name.lastIndexOf(".")).toLowerCase() : "";
  if (!ACCEPTED_EXTENSIONS.includes(ext)) return `Type de fichier non autorisé (${ext || "sans extension"}).`;
  if (file.size === 0) return "Le fichier est vide.";
  return null;
}

/** Create a document (mode "create") or upload a new version (mode "version"). */
export function UploadDialog({ open, onOpenChange, mode, title, onSubmit }: { open: boolean; onOpenChange: (o: boolean) => void; mode: "create" | "version"; title: string; onSubmit: (fd: FormData) => Promise<unknown> }) {
  const [file, setFile] = useState<File | null>(null);
  const [code, setCode] = useState("");
  const [docTitle, setDocTitle] = useState("");
  const [docType, setDocType] = useState("procedure");
  const [notes, setNotes] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [serverError, setServerError] = useState<{ message: string; lines: string[] } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (open) {
      setFile(null); setCode(""); setDocTitle(""); setDocType("procedure"); setNotes(""); setProblem(null); setServerError(null);
    }
  }, [open]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const fp = fileProblem(file);
    if (mode === "create" && (!code.trim() || docTitle.trim().length < 2)) return setProblem("Le code et le titre (2 caractères minimum) sont obligatoires.");
    if (fp || !file) return setProblem(fp);
    setProblem(null);
    const fd = new FormData();
    fd.append("file", file);
    if (mode === "create") {
      fd.append("code", code.trim());
      fd.append("title", docTitle.trim());
      fd.append("doc_type", docType);
      if (notes.trim()) fd.append("description", notes.trim());
    } else if (notes.trim()) {
      fd.append("change_notes", notes.trim());
    }
    setBusy(true);
    try {
      await onSubmit(fd);
      onOpenChange(false);
    } catch (err) {
      setServerError(describeError(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={title} description={`Formats acceptés : ${ACCEPTED_EXTENSIONS.join(" ")}`}
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="doc-upload" loading={busy}>Téléverser</Button></>}>
      <form id="doc-upload" onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
        {mode === "create" && (
          <>
            <div><Label htmlFor="du-code">Code *</Label><Input id="du-code" value={code} onChange={(e) => setCode(e.target.value)} maxLength={40} placeholder="PRO-HYG-001" /></div>
            <div><Label htmlFor="du-type">Type *</Label><Select id="du-type" value={docType} onChange={(e) => setDocType(e.target.value)} options={enumOptions(ENUMS.docType)} /></div>
            <div className="sm:col-span-2"><Label htmlFor="du-title">Titre *</Label><Input id="du-title" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} maxLength={255} /></div>
          </>
        )}
        <div className="sm:col-span-2"><Label htmlFor="du-file">Fichier *</Label><Input id="du-file" type="file" accept={ACCEPT} onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></div>
        <div className="sm:col-span-2"><Label htmlFor="du-notes">{mode === "create" ? "Description" : "Notes de modification"}</Label><Textarea id="du-notes" value={notes} onChange={(e) => setNotes(e.target.value)} rows={3} /></div>
        {problem && <p role="alert" className="text-sm text-danger sm:col-span-2">{problem}</p>}
        {serverError && <div className="sm:col-span-2"><ServerError error={serverError} /></div>}
      </form>
    </Dialog>
  );
}
