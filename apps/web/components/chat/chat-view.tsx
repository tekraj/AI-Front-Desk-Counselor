"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Globe, Loader2, Mail, MessagesSquare, Phone, Search, Send, UserCheck, XCircle } from "lucide-react";
import { useDeferredValue, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { useChannel } from "@/components/providers/realtime-provider";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api";
import { formatSmart, timeAgo } from "@/lib/format";
import type { ChatMessage } from "@/lib/types";
import { cn } from "@/lib/utils";
import { type ChatFilters, chatService } from "@/services/chat";

type Folder = "waiting" | "active" | "mine" | "closed";

export function ChatView() {
  const [folder, setFolder] = useState<Folder>("waiting");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const deferredSearch = useDeferredValue(search);
  const stats = useQuery({ queryKey: ["chat", "stats"], queryFn: () => chatService.stats(), refetchInterval: 60_000 });
  const filters: ChatFilters = {
    status: folder === "mine" ? "" : folder,
    mine: folder === "mine" || undefined,
    search: deferredSearch || undefined,
    page_size: 50,
  };
  const sessions = useQuery({
    queryKey: ["chat", "sessions", filters],
    queryFn: () => chatService.sessions(filters),
    placeholderData: keepPreviousData,
  });

  const count = (f: Folder) =>
    f === "waiting" ? stats.data?.waiting : f === "active" ? stats.data?.active : f === "mine" ? stats.data?.mine : undefined;

  return (
    <div className="flex h-[calc(100svh-7.5rem)] flex-col gap-4 md:h-[calc(100svh-9rem)]">
      <PageHeader title="Live Chat" description="Conversations from the website chat widget, in real time." />
      <Card className="grid min-h-0 flex-1 grid-cols-1 gap-0 overflow-hidden py-0 md:grid-cols-[340px_1fr]">
        <div className={cn("flex min-h-0 flex-col border-r", selectedId && "hidden md:flex")}>
          <div className="space-y-3 border-b p-3">
            <Tabs value={folder} onValueChange={(v) => setFolder(v as Folder)}>
              <TabsList className="w-full">
                {(["waiting", "active", "mine", "closed"] as Folder[]).map((f) => (
                  <TabsTrigger key={f} value={f} className="flex-1 text-xs capitalize">
                    {f}
                    {!!count(f) && <span className="ml-1 rounded-full bg-primary/15 px-1.5 text-[10px] text-primary">{count(f)}</span>}
                  </TabsTrigger>
                ))}
              </TabsList>
            </Tabs>
            <div className="relative">
              <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input className="pl-8" placeholder="Search visitor…" value={search} onChange={(e) => setSearch(e.target.value)} />
            </div>
          </div>
          <ScrollArea className="min-h-0 flex-1">
            {sessions.isPending ? (
              <div className="space-y-2 p-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div>
            ) : !sessions.data?.items.length ? (
              <p className="p-6 text-center text-sm text-muted-foreground">No conversations.</p>
            ) : (
              sessions.data.items.map((s) => (
                <button
                  key={s.id}
                  onClick={() => setSelectedId(s.id)}
                  className={cn(
                    "flex w-full flex-col gap-1 border-b px-4 py-3 text-left transition-colors hover:bg-muted/50",
                    selectedId === s.id && "bg-muted",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium">{s.visitor_name ?? "Website visitor"}</span>
                    <span className="shrink-0 text-[11px] text-muted-foreground">{timeAgo(s.last_message_at)}</span>
                  </div>
                  <p className="line-clamp-1 text-xs text-muted-foreground">{s.last_message_preview ?? "No messages yet"}</p>
                  <div className="flex items-center gap-1.5">
                    <StatusBadge status={s.status} pulse={s.status === "waiting"} />
                    {s.handled_by === "ai" && <StatusBadge status="ai" label="AI" />}
                    {s.assigned_to && <span className="truncate text-[11px] text-muted-foreground">→ {s.assigned_to.full_name}</span>}
                  </div>
                </button>
              ))
            )}
          </ScrollArea>
        </div>
        <div className={cn("min-h-0", !selectedId && "hidden md:block")}>
          {selectedId ? (
            <Conversation key={selectedId} sessionId={selectedId} onBack={() => setSelectedId(null)} />
          ) : (
            <EmptyState icon={MessagesSquare} title="Select a conversation" description="Pick a chat from the inbox to read and reply." />
          )}
        </div>
      </Card>
    </div>
  );
}

function Conversation({ sessionId, onBack }: { sessionId: string; onBack: () => void }) {
  const { user, can } = useAuth();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const session = useQuery({ queryKey: ["chat", "session", sessionId], queryFn: () => chatService.session(sessionId) });
  const messagesKey = ["chat", "messages", sessionId];
  const messages = useQuery({ queryKey: messagesKey, queryFn: () => chatService.messages(sessionId) });

  // Messages arrive on the session channel; session metadata updates arrive
  // on chat:inbox (handled globally in LiveNotifications).
  useChannel<ChatMessage>(`chat:session_${sessionId}`, (event) => {
    if (event.type === "chat.message.created") {
      const msg = event.data;
      queryClient.setQueryData<ChatMessage[]>(messagesKey, (old = []) =>
        old.some((m) => m.id === msg.id) ? old : [...old, msg],
      );
    }
  });

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.data?.length]);

  const send = useMutation({
    mutationFn: (content: string) => chatService.send(sessionId, content),
    onSuccess: (msg) => {
      setDraft("");
      queryClient.setQueryData<ChatMessage[]>(messagesKey, (old = []) =>
        old.some((m) => m.id === msg.id) ? old : [...old, msg],
      );
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  const assign = useMutation({
    mutationFn: () => chatService.assign(sessionId),
    onSuccess: (s) => {
      queryClient.setQueryData(["chat", "session", sessionId], s);
      queryClient.invalidateQueries({ queryKey: ["chat", "sessions"] });
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  const close = useMutation({
    mutationFn: () => chatService.close(sessionId),
    onSuccess: (s) => {
      queryClient.setQueryData(["chat", "session", sessionId], s);
      queryClient.invalidateQueries({ queryKey: ["chat"] });
      toast.success("Conversation closed");
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const s = session.data;
  const closed = s?.status === "closed";
  const canReply = can("chat:respond") && !closed;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b px-4 py-3">
        <Button variant="ghost" size="sm" className="md:hidden" onClick={onBack}>← Inbox</Button>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="truncate font-medium">{s?.visitor_name ?? "Website visitor"}</span>
            {s && <StatusBadge status={s.status} />}
          </div>
          <div className="flex flex-wrap gap-x-3 text-xs text-muted-foreground">
            {s?.visitor_email && <span className="inline-flex items-center gap-1"><Mail className="size-3" />{s.visitor_email}</span>}
            {s?.visitor_phone && <span className="inline-flex items-center gap-1"><Phone className="size-3" />{s.visitor_phone}</span>}
            {s?.source_site && <span className="inline-flex items-center gap-1"><Globe className="size-3" />{s.source_site}</span>}
            {s?.assigned_to && <span>Assigned to {s.assigned_to.id === user?.id ? "you" : s.assigned_to.full_name}</span>}
          </div>
        </div>
        {can("chat:respond") && !closed && s?.assigned_to?.id !== user?.id && (
          <Button size="sm" variant="outline" onClick={() => assign.mutate()} disabled={assign.isPending}>
            <UserCheck /> Take over
          </Button>
        )}
        {can("chat:respond") && !closed && (
          <Button size="sm" variant="outline" onClick={() => close.mutate()} disabled={close.isPending}>
            <XCircle /> Close
          </Button>
        )}
      </div>
      <ScrollArea className="min-h-0 flex-1">
        <div className="space-y-3 p-4">
          {messages.isPending && <Skeleton className="h-24 w-2/3" />}
          {messages.data?.map((m) => <MessageBubble key={m.id} message={m} />)}
          <div ref={bottomRef} />
        </div>
      </ScrollArea>
      <form
        className="flex items-end gap-2 border-t p-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.trim()) send.mutate(draft.trim());
        }}
      >
        <Textarea
          rows={1}
          className="max-h-40 min-h-10 resize-none"
          placeholder={closed ? "This conversation is closed." : canReply ? "Type a reply… (Enter to send, Shift+Enter for a new line)" : "You don't have permission to reply."}
          disabled={!canReply}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              if (draft.trim()) send.mutate(draft.trim());
            }
          }}
        />
        <Button type="submit" size="icon" disabled={!canReply || !draft.trim() || send.isPending} aria-label="Send">
          {send.isPending ? <Loader2 className="animate-spin" /> : <Send />}
        </Button>
      </form>
    </div>
  );
}

function MessageBubble({ message: m }: { message: ChatMessage }) {
  if (m.sender_type === "system") {
    return <p className="text-center text-xs text-muted-foreground">{m.content}</p>;
  }
  const mine = m.sender_type === "staff" || m.sender_type === "agent";
  return (
    <div className={cn("flex flex-col gap-1", mine ? "items-end" : "items-start")}>
      <div
        className={cn(
          "max-w-[80%] rounded-2xl px-3.5 py-2 text-sm whitespace-pre-wrap",
          m.sender_type === "staff" && "rounded-br-sm bg-primary text-primary-foreground",
          m.sender_type === "agent" && "rounded-br-sm bg-violet-600 text-white",
          m.sender_type === "visitor" && "rounded-bl-sm bg-muted",
        )}
      >
        {m.content}
      </div>
      <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
        {m.sender_type === "agent" && <Bot className="size-3" />}
        {m.sender_name ?? (m.sender_type === "visitor" ? "Visitor" : "Staff")} · {formatSmart(m.created_at)}
      </span>
    </div>
  );
}
