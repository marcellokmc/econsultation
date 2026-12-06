"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Database, MessageSquarePlus, Send, ShieldCheck, User } from "lucide-react";
import { Button, Card, ErrorState, InlineAlert, Skeleton, Textarea } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { api, describeError } from "@/lib/api";
import { useOnline } from "@/lib/offline/hooks";
import type { AiChatResponse, AiConversation, AiConversationSummary, AiSource, AiSuggestions } from "@/lib/types";
import { formatDateTime } from "@/lib/format";
import { t } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources: AiSource[];
  missing: string[];
}

function isSource(v: unknown): v is AiSource {
  return typeof v === "object" && v !== null && typeof (v as AiSource).tool === "string" && typeof (v as AiSource).label === "string";
}
function fromStored(c: AiConversation): ChatMessage[] {
  return c.messages.map((m) => {
    const d = m.data ?? {};
    const sources = Array.isArray(d.sources) ? d.sources.filter(isSource) : [];
    const missing = Array.isArray(d.missing_data) ? d.missing_data.filter((x): x is string => typeof x === "string") : [];
    return { role: m.role === "user" ? "user" : "assistant", content: m.content, sources, missing };
  });
}

function MessageBubble({ m }: { m: ChatMessage }) {
  const mine = m.role === "user";
  return (
    <div className={cn("flex gap-2", mine && "flex-row-reverse")}>
      <span className={cn("mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full", mine ? "bg-brand-blue text-white" : "bg-brand-green text-white")} aria-hidden>
        {mine ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </span>
      <div className={cn("max-w-[85%] rounded-lg px-3 py-2 text-sm", mine ? "bg-brand-blue text-white" : "border border-slate-200 bg-white")}>
        <p className="whitespace-pre-wrap break-words">{m.content}</p>
        {m.sources.length > 0 && (
          <div className="mt-2 border-t border-slate-100 pt-2">
            <p className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-500"><Database className="h-3 w-3" aria-hidden /> Sources</p>
            <ul className="flex flex-wrap gap-1">{m.sources.map((s, i) => <li key={`${s.tool}-${i}`} className="rounded bg-brand-grey px-1.5 py-0.5 text-xs text-slate-700">{s.label}</li>)}</ul>
          </div>
        )}
        {m.missing.length > 0 && (
          <div className="mt-2 rounded border border-brand-orange/40 bg-brand-orange/10 px-2 py-1 text-xs text-slate-700">
            <p className="font-medium">Données manquantes</p>
            <ul className="list-inside list-disc">{m.missing.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        )}
      </div>
    </div>
  );
}

function Copilot() {
  const online = useOnline();
  const qc = useQueryClient();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<{ message: string; lines: string[] } | null>(null);
  const [loadingConv, setLoadingConv] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const suggestions = useQuery({ queryKey: ["ai", "suggestions"], queryFn: () => api.get<AiSuggestions>("/ai/suggestions") });
  const conversations = useQuery({ queryKey: ["ai", "conversations"], queryFn: () => api.get<AiConversationSummary[]>("/ai/conversations") });
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  const send = async (text: string) => {
    const message = text.trim();
    if (message.length < 2 || sending) return;
    setError(null);
    setSending(true);
    setMessages((prev) => [...prev, { role: "user", content: message, sources: [], missing: [] }]);
    setInput("");
    try {
      const r = await api.post<AiChatResponse>("/ai/chat", { message, conversation_id: conversationId });
      setConversationId(r.conversation_id);
      setMessages((prev) => [...prev, { role: "assistant", content: r.answer, sources: r.sources, missing: r.missing_data }]);
      qc.invalidateQueries({ queryKey: ["ai", "conversations"] });
    } catch (e) {
      setMessages((prev) => prev.slice(0, -1));
      setInput(message);
      setError(describeError(e));
    } finally {
      setSending(false);
    }
  };
  const open = async (id: string) => {
    setLoadingConv(true);
    setError(null);
    try {
      const c = await api.get<AiConversation>(`/ai/conversations/${id}`);
      setConversationId(c.id);
      setMessages(fromStored(c));
    } catch (e) {
      setError(describeError(e));
    } finally {
      setLoadingConv(false);
    }
  };
  const reset = () => {
    setConversationId(null);
    setMessages([]);
    setError(null);
  };

  return (
    <>
      <PageHeader title={t.nav.ai} description="Posez vos questions sur la production, les stocks, la qualité, les ventes et les coûts." actions={<Button variant="outline" onClick={reset}><MessageSquarePlus className="h-4 w-4" aria-hidden /> Nouvelle conversation</Button>} />
      <div className="mb-4"><InlineAlert tone="info">
        <span className="inline-flex items-start gap-2"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />L&apos;assistant consulte uniquement les données autorisées par vos droits, en lecture seule. Il ne modifie jamais les données, ne libère aucun lot et ne valide aucune opération. Vérifiez les chiffres importants dans les modules concernés.</span>
      </InlineAlert></div>
      <div className="grid gap-4 lg:grid-cols-4">
        <Card className="order-2 lg:order-1 lg:col-span-1">
          <h2 className="border-b border-slate-100 px-4 py-3 text-sm font-semibold">Historique</h2>
          {conversations.isLoading && <div className="p-4"><Skeleton className="h-20" /></div>}
          {conversations.error && <div className="p-2"><ErrorState error={conversations.error} onRetry={() => conversations.refetch()} /></div>}
          <ul className="max-h-[28rem] divide-y divide-slate-100 overflow-y-auto">
            {conversations.data?.length === 0 && <li className="px-4 py-3 text-sm text-slate-500">Aucune conversation.</li>}
            {conversations.data?.map((c) => (
              <li key={c.id}>
                <button type="button" onClick={() => open(c.id)} className={cn("w-full px-4 py-2.5 text-left text-sm hover:bg-brand-grey", conversationId === c.id && "bg-brand-green/10")}>
                  <p className="line-clamp-2 font-medium">{c.title}</p>
                  <p className="text-xs text-slate-500">{formatDateTime(c.updated_at)}</p>
                </button>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="order-1 flex min-h-[28rem] flex-col lg:order-2 lg:col-span-3">
          <div className="flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
            {loadingConv && <Skeleton className="h-24" />}
            {!loadingConv && messages.length === 0 && (
              <div className="py-6 text-center">
                <Bot className="mx-auto h-10 w-10 text-brand-green" aria-hidden />
                <p className="mt-2 font-medium">Comment puis-je vous aider ?</p>
                {suggestions.data && suggestions.data.suggestions.length > 0 && (
                  <div className="mt-4 flex flex-wrap justify-center gap-2">
                    {suggestions.data.suggestions.map((s) => (
                      <button key={s} type="button" disabled={!online || sending} onClick={() => send(s)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm hover:border-brand-green hover:text-brand-green disabled:opacity-50">{s}</button>
                    ))}
                  </div>
                )}
                {suggestions.data && suggestions.data.tools.length > 0 && (
                  <p className="mx-auto mt-4 max-w-xl text-xs text-slate-500">Données consultables : {suggestions.data.tools.map((x) => x.label).join(", ")}.</p>
                )}
              </div>
            )}
            {!loadingConv && messages.map((m, i) => <MessageBubble key={i} m={m} />)}
            {sending && <p className="flex items-center gap-2 text-sm text-slate-500"><Bot className="h-4 w-4 animate-pulse" aria-hidden /> Analyse des données en cours…</p>}
            <div ref={endRef} />
          </div>
          <form className="border-t border-slate-100 p-3" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            {error && <div className="mb-2"><ServerError error={error} /></div>}
            {!online && <p className="mb-2 text-xs text-warning">L&apos;assistant nécessite une connexion réseau.</p>}
            <div className="flex items-end gap-2">
              <label htmlFor="ai-input" className="sr-only">Votre question</label>
              <Textarea id="ai-input" rows={2} maxLength={2000} value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ex. : Quels lots expirent dans les 30 prochains jours ?" className="flex-1"
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }} />
              <Button type="submit" loading={sending} disabled={!online || input.trim().length < 2} aria-label="Envoyer"><Send className="h-4 w-4" aria-hidden /></Button>
            </div>
          </form>
        </Card>
      </div>
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["ai.use"]}>
      <Copilot />
    </RequirePermission>
  );
}
