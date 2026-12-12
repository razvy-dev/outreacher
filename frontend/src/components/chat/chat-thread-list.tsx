"use client";

import { MessageSquare, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/buttons/button";
import type { ChatThreadPublic } from "@/lib/api/generated/types.gen";

type ChatThreadListProps = {
  threads: ChatThreadPublic[];
  activeThreadId: string | null;
  isLoading: boolean;
  isCreating: boolean;
  deletingThreadId: string | null;
  onSelectThread: (threadId: string) => void;
  onCreateThread: () => void;
  onDeleteThread: (threadId: string) => void;
};

function formatShortTime(isoDate: string): string {
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  return parsed.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ChatThreadList({
  threads,
  activeThreadId,
  isLoading,
  isCreating,
  deletingThreadId,
  onSelectThread,
  onCreateThread,
  onDeleteThread,
}: ChatThreadListProps) {
  return (
    <section
      aria-label="Saved conversations"
      className="material-glass flex min-h-0 flex-1 flex-col rounded-2xl border border-border-subtle p-4"
    >
      <div className="flex items-center justify-between gap-2 pb-3">
        <div>
          <h2 className="text-sm font-semibold text-ink">Conversations</h2>
          <p
            data-numeric
            className="text-xs text-ink-muted"
          >
            {threads.length} saved
          </p>
        </div>

        <Button
          variant="primary"
          onClick={onCreateThread}
          disabled={isCreating}
          className="min-h-9 gap-1.5 px-3 text-xs"
        >
          <Plus
            size={15}
            aria-hidden="true"
          />
          <span>{isCreating ? "Creating…" : "New chat"}</span>
        </Button>
      </div>

      {isLoading ? (
        <div
          role="status"
          className="space-y-2 py-3 text-xs text-ink-muted"
        >
          <div className="h-14 animate-pulse rounded-xl bg-surface-raised/70" />
          <div className="h-14 animate-pulse rounded-xl bg-surface-raised/50" />
        </div>
      ) : threads.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-border-subtle/80 bg-surface/40 px-4 py-8 text-center">
          <MessageSquare
            size={20}
            aria-hidden="true"
            className="mb-2 text-ink-muted"
          />
          <p className="text-xs font-medium text-ink-secondary">
            No conversations yet
          </p>
          <p className="mt-1 text-[11px] text-ink-muted">
            Ask a question to create your first persisted RAG thread.
          </p>
        </div>
      ) : (
        <ul className="min-h-0 flex-1 space-y-1.5 overflow-y-auto pr-1">
          {threads.map((thread) => {
            const isActive = thread.id === activeThreadId;
            const isDeletingThis = deletingThreadId === thread.id;

            return (
              <li
                key={thread.id}
                className={`group relative flex items-stretch rounded-xl border transition-colors ${
                  isActive
                    ? "border-brand/55 bg-surface-raised/90"
                    : "border-transparent bg-surface/45 hover:border-border-subtle hover:bg-surface-raised/55"
                }`}
              >
                <button
                  type="button"
                  onClick={() => onSelectThread(thread.id)}
                  aria-current={isActive ? "true" : undefined}
                  className="min-w-0 flex-1 px-3 py-2.5 text-left focus-visible:outline-2 focus-visible:outline-brand"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`truncate text-xs font-semibold ${
                        isActive ? "text-brand" : "text-ink"
                      }`}
                    >
                      {thread.title}
                    </span>
                    <span
                      data-numeric
                      className="shrink-0 text-[10px] text-ink-muted"
                    >
                      {formatShortTime(thread.updated_at)}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-1 text-[11px] text-ink-muted">
                    {thread.last_message_preview ?? "Empty thread"}
                  </p>
                </button>

                <button
                  type="button"
                  aria-label={`Delete conversation ${thread.title}`}
                  disabled={isDeletingThis}
                  onClick={() => onDeleteThread(thread.id)}
                  className="flex w-9 shrink-0 items-center justify-center rounded-r-xl text-ink-muted opacity-75 transition-colors hover:bg-danger/15 hover:text-danger focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-brand"
                >
                  <Trash2
                    size={14}
                    aria-hidden="true"
                  />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
