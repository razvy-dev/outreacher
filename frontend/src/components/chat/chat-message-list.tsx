"use client";

import { useState } from "react";
import {
  BookOpen,
  Bot,
  ChevronDown,
  ChevronUp,
  User as UserIcon,
  Wrench,
} from "lucide-react";
import type {
  ChatMessagePublic,
  OrganizationKnowledgeCitation,
} from "@/lib/api/generated/types.gen";

type ChatMessageListProps = {
  messages: ChatMessagePublic[];
  pendingUserPrompt: string | null;
  isLoadingThread: boolean;
};

const SOURCE_KIND_LABELS: Record<string, string> = {
  organization: "Organization",
  profile: "Profile",
  brand: "Brand",
  icp: "ICP",
  product: "Product",
  guideline: "Guideline",
};

function CitationDrawer({
  citations,
}: {
  citations: OrganizationKnowledgeCitation[];
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="mt-3 border-t border-border-subtle/70 pt-3">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((previous) => !previous)}
        className="inline-flex items-center gap-2 rounded-lg border border-brand/35 bg-surface/75 px-2.5 py-1.5 text-xs font-semibold text-brand transition-colors hover:border-brand hover:bg-surface-raised"
      >
        <BookOpen
          size={13}
          aria-hidden="true"
        />
        <span data-numeric>
          {citations.length}{" "}
          {citations.length === 1 ? "grounded source" : "grounded sources"}
        </span>
        {expanded ? (
          <ChevronUp
            size={14}
            aria-hidden="true"
          />
        ) : (
          <ChevronDown
            size={14}
            aria-hidden="true"
          />
        )}
      </button>

      {expanded ? (
        <ul className="mt-2.5 space-y-2">
          {citations.map((citation) => {
            const kindLabel =
              SOURCE_KIND_LABELS[citation.source_kind] ?? citation.source_kind;
            const similarityPct = Math.round(
              Math.max(0, Math.min(1, citation.score)) * 100,
            );

            return (
              <li
                key={citation.passage_id}
                className="rounded-xl border border-border-subtle/80 bg-surface/85 p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-md border border-brand/40 bg-brand/15 px-2 py-0.5 text-[10px] font-bold tracking-wide text-brand uppercase">
                      {kindLabel}
                    </span>
                    <span className="font-semibold text-ink">
                      {citation.source_title}
                    </span>
                    {citation.locator ? (
                      <span className="rounded-md bg-surface-strong/80 px-1.5 py-0.5 text-[10px] text-ink-secondary">
                        {citation.locator}
                      </span>
                    ) : null}
                  </div>
                  <span
                    data-numeric
                    className="text-[11px] font-medium text-ink-muted"
                  >
                    {similarityPct}% match
                  </span>
                </div>
                <p className="mt-2 whitespace-pre-wrap text-ink-secondary leading-relaxed">
                  {citation.excerpt}
                </p>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}

export function ChatMessageList({
  messages,
  pendingUserPrompt,
  isLoadingThread,
}: ChatMessageListProps) {
  if (isLoadingThread) {
    return (
      <div
        role="status"
        className="flex flex-1 flex-col justify-center space-y-4 p-6"
      >
        <div className="h-16 w-3/4 animate-pulse rounded-2xl bg-surface-raised/65" />
        <div className="ml-auto h-12 w-1/2 animate-pulse rounded-2xl bg-surface-strong/55" />
        <div className="h-24 w-4/5 animate-pulse rounded-2xl bg-surface-raised/65" />
      </div>
    );
  }

  if (messages.length === 0 && !pendingUserPrompt) {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <p className="text-sm text-ink-secondary">
          Ask anything about your organization.
        </p>
      </div>
    );
  }

  return (
    <div
      role="log"
      aria-live="polite"
      className="flex-1 space-y-5 overflow-y-auto p-4 sm:p-6"
    >
      {messages.map((message) => {
        const isUser = message.role === "user";

        return (
          <article
            key={message.id}
            className={`flex items-start gap-3 ${
              isUser ? "justify-end" : "justify-start"
            }`}
          >
            {!isUser ? (
              <span
                aria-hidden="true"
                className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-brand/40 bg-surface-raised text-brand"
              >
                <Bot size={16} />
              </span>
            ) : null}

            <div
              className={`max-w-3xl rounded-2xl px-4 py-3.5 text-sm ${
                isUser
                  ? "border border-brand/45 bg-brand/20 text-ink"
                  : "material-panel-raised text-ink"
              }`}
            >
              {!isUser ? (
                <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] text-ink-muted">
                  <span className="font-semibold text-ink-secondary">
                    Outreacher Assistant
                  </span>
                  {message.tool_calls_count > 0 ? (
                    <span
                      data-numeric
                      className="inline-flex items-center gap-1 rounded-full border border-info/40 bg-info/15 px-2 py-0.5 font-medium text-info"
                    >
                      <Wrench
                        size={11}
                        aria-hidden="true"
                      />
                      <span>
                        {message.tool_calls_count} MCP{" "}
                        {message.tool_calls_count === 1 ? "call" : "calls"}
                      </span>
                    </span>
                  ) : null}
                  {message.model ? (
                    <span className="font-mono text-[10px] text-ink-muted">
                      {message.model}
                    </span>
                  ) : null}
                </div>
              ) : null}

              <div className="whitespace-pre-wrap leading-relaxed">
                {message.content}
              </div>

              {!isUser && message.citations.length > 0 ? (
                <CitationDrawer citations={message.citations} />
              ) : null}
            </div>

            {isUser ? (
              <span
                aria-hidden="true"
                className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-border-subtle bg-surface-strong text-ink-secondary"
              >
                <UserIcon size={16} />
              </span>
            ) : null}
          </article>
        );
      })}

      {pendingUserPrompt ? (
        <>
          <article className="flex items-start justify-end gap-3">
            <div className="max-w-3xl rounded-2xl border border-brand/45 bg-brand/20 px-4 py-3.5 text-sm text-ink">
              <div className="whitespace-pre-wrap leading-relaxed">
                {pendingUserPrompt}
              </div>
            </div>
            <span
              aria-hidden="true"
              className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-border-subtle bg-surface-strong text-ink-secondary"
            >
              <UserIcon size={16} />
            </span>
          </article>

          <article
            role="status"
            className="flex items-start justify-start gap-3"
          >
            <span
              aria-hidden="true"
              className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-brand/40 bg-surface-raised text-brand"
            >
              <Bot size={16} />
            </span>
            <div className="material-panel-raised flex items-center gap-2.5 rounded-2xl px-4 py-3.5 text-xs text-ink-secondary">
              <Wrench
                size={14}
                aria-hidden="true"
                className="animate-spin text-brand"
              />
              <span>
                Querying organization knowledge over MCP &amp; synthesizing
                grounded answer…
              </span>
            </div>
          </article>
        </>
      ) : null}
    </div>
  );
}
