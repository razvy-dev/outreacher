"use client";

import Link from "next/link";
import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  ArrowLeft,
  Check,
  MessageSquareText,
  PanelLeft,
  Pencil,
  Sparkles,
  X,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { ChatComposer } from "@/components/chat/chat-composer";
import { ChatMessageList } from "@/components/chat/chat-message-list";
import { ChatThreadList } from "@/components/chat/chat-thread-list";
import { KnowledgeStatusCard } from "@/components/chat/knowledge-status-card";
import { Input } from "@/components/inputs/input";
import { FieldError, LinkButton, Notice } from "@/components/setup/setup-ui";
import {
  useChatThread,
  useChatThreads,
  useCreateChatThread,
  useDeleteChatThread,
  useOrganizationKnowledgeStatus,
  useRefreshOrganizationKnowledge,
  useSendChatMessage,
  useUpdateChatThread,
} from "@/hooks/use-chat";
import { useCurrentOrganization } from "@/hooks/use-products";

const renameSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, "Enter a conversation title.")
    .max(255, "Title must be 255 characters or fewer."),
});

type RenameFormValues = z.infer<typeof renameSchema>;

function ThreadRenameInlineForm({
  initialTitle,
  isSaving,
  onCancel,
  onSave,
}: {
  initialTitle: string;
  isSaving: boolean;
  onCancel: () => void;
  onSave: (title: string) => Promise<void>;
}) {
  const form = useForm<RenameFormValues>({
    resolver: zodResolver(renameSchema),
    defaultValues: {
      title: initialTitle,
    },
  });

  const handleSubmit = form.handleSubmit(async (values) => {
    await onSave(values.title);
  });

  const titleError = form.formState.errors.title?.message;

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-1 flex-wrap items-center gap-2"
    >
      <div className="min-w-[12rem] flex-1">
        <Input
          aria-label="Conversation title"
          aria-invalid={Boolean(titleError)}
          disabled={isSaving}
          className="min-h-9 py-1.5 text-sm"
          {...form.register("title")}
        />
        <FieldError
          id="thread-rename-error"
          message={titleError}
        />
      </div>
      <Button
        type="submit"
        variant="primary"
        disabled={isSaving}
        aria-label="Save conversation title"
        className="min-h-9 px-3 text-xs"
      >
        <Check
          size={15}
          aria-hidden="true"
        />
      </Button>
      <Button
        type="button"
        variant="ghost"
        disabled={isSaving}
        onClick={onCancel}
        aria-label="Cancel renaming"
        className="min-h-9 px-2 text-xs"
      >
        <X
          size={15}
          aria-hidden="true"
        />
      </Button>
    </form>
  );
}

export function ChatWorkspace() {
  const organization = useCurrentOrganization();
  const organizationId = organization.data?.id;

  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [autoRefreshKnowledge, setAutoRefreshKnowledge] = useState(true);
  const [pendingUserPrompt, setPendingUserPrompt] = useState<string | null>(
    null,
  );
  const [deletingThreadId, setDeletingThreadId] = useState<string | null>(null);
  const [isRenaming, setIsRenaming] = useState(false);
  const [mobileRailOpen, setMobileRailOpen] = useState(false);
  const [autoRefreshNotice, setAutoRefreshNotice] = useState(false);

  const threadsQuery = useChatThreads(Boolean(organizationId));
  const threads = threadsQuery.data?.data ?? [];

  const activeThreadId =
    selectedThreadId && threads.some((item) => item.id === selectedThreadId)
      ? selectedThreadId
      : (threads[0]?.id ?? null);

  const activeThreadMeta =
    threads.find((item) => item.id === activeThreadId) ?? null;

  const threadDetailQuery = useChatThread(activeThreadId);
  const createThreadMutation = useCreateChatThread();
  const updateThreadMutation = useUpdateChatThread();
  const deleteThreadMutation = useDeleteChatThread();
  const sendMessageMutation = useSendChatMessage(organizationId);
  const knowledgeStatusQuery = useOrganizationKnowledgeStatus(organizationId);
  const refreshKnowledgeMutation =
    useRefreshOrganizationKnowledge(organizationId);

  const handleCreateThread = async () => {
    sendMessageMutation.reset();
    setIsRenaming(false);
    const created = await createThreadMutation.createThread({});
    setSelectedThreadId(created.id);
    setMobileRailOpen(false);
  };

  const handleSelectThread = (threadId: string) => {
    sendMessageMutation.reset();
    setIsRenaming(false);
    setSelectedThreadId(threadId);
    setMobileRailOpen(false);
  };

  const handleDeleteThread = async (threadId: string) => {
    setDeletingThreadId(threadId);
    try {
      await deleteThreadMutation.deleteThread(threadId);
      if (selectedThreadId === threadId) {
        setSelectedThreadId(null);
        setIsRenaming(false);
      }
    } finally {
      setDeletingThreadId(null);
    }
  };

  const handleSendPrompt = async (content: string) => {
    sendMessageMutation.reset();
    setAutoRefreshNotice(false);
    setPendingUserPrompt(content);

    try {
      let targetThreadId = activeThreadId;
      if (!targetThreadId) {
        const created = await createThreadMutation.createThread({});
        targetThreadId = created.id;
        setSelectedThreadId(created.id);
      }

      const turn = await sendMessageMutation.sendMessage(targetThreadId, {
        content,
        auto_refresh_knowledge: autoRefreshKnowledge,
      });
      if (turn.knowledge_refreshed) {
        setAutoRefreshNotice(true);
      }
    } finally {
      setPendingUserPrompt(null);
    }
  };

  const handleRenameSave = async (title: string) => {
    if (!activeThreadId) {
      return;
    }
    await updateThreadMutation.updateThread(activeThreadId, { title });
    setIsRenaming(false);
  };

  const handleManualRefresh = () => {
    refreshKnowledgeMutation.reset();
    void refreshKnowledgeMutation.refreshKnowledge().catch(() => {
      // Mutation error state renders inside KnowledgeStatusCard.
    });
  };

  if (organization.isPending) {
    return (
      <main className="material-canvas relative min-h-dvh p-6 sm:p-10">
        <div className="mx-auto max-w-5xl">
          <p
            role="status"
            className="text-sm text-ink-secondary"
          >
            Loading organization workspace…
          </p>
        </div>
      </main>
    );
  }

  if (organization.isError || !organization.data) {
    return (
      <main className="material-canvas relative min-h-dvh p-6 sm:p-10">
        <div className="mx-auto max-w-2xl space-y-6">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-ink-secondary transition-colors hover:text-ink"
          >
            <ArrowLeft
              size={16}
              aria-hidden="true"
            />
            <span>Back to dashboard</span>
          </Link>

          <Notice
            tone="danger"
            title="Set up your organization first"
          >
            <p className="text-sm text-ink-secondary">
              Organization knowledge RAG requires an active organization
              profile. Complete onboarding to index your brand, ICP, and
              products.
            </p>
            <LinkButton href="/setup/organization">
              Set up organization
            </LinkButton>
          </Notice>
        </div>
      </main>
    );
  }

  const messages = threadDetailQuery.data?.messages ?? [];
  const currentTitle =
    threadDetailQuery.data?.thread.title ??
    activeThreadMeta?.title ??
    "Organization Knowledge Assistant";

  return (
    <main className="material-canvas relative min-h-dvh overflow-hidden">
      <div
        aria-hidden="true"
        className="material-atmosphere pointer-events-none absolute inset-0"
      />
      <div
        aria-hidden="true"
        className="material-refraction-field pointer-events-none absolute inset-0"
      />

      <div className="relative mx-auto flex min-h-dvh max-w-7xl flex-col gap-4 p-4 sm:p-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-xl border border-border-subtle/80 bg-surface/75 px-3 py-2 text-xs font-semibold text-ink-secondary transition-colors hover:border-brand/50 hover:text-ink"
            >
              <ArrowLeft
                size={15}
                aria-hidden="true"
              />
              <span>Dashboard</span>
            </Link>

            <div>
              <div className="flex items-center gap-2">
                <MessageSquareText
                  size={16}
                  aria-hidden="true"
                  className="text-brand"
                />
                <h1 className="text-lg font-semibold text-ink sm:text-xl">
                  Organization Intelligence Chat
                </h1>
              </div>
              <p className="text-xs text-ink-secondary">
                {organization.data.name} · Messages API + MCP Knowledge RAG
              </p>
            </div>
          </div>

          <div className="lg:hidden">
            <Button
              variant="secondary"
              onClick={() => setMobileRailOpen((previous) => !previous)}
              aria-expanded={mobileRailOpen}
              className="min-h-10 gap-2 px-3.5 text-xs"
            >
              <PanelLeft
                size={15}
                aria-hidden="true"
              />
              <span>{mobileRailOpen ? "Hide sidebar" : "Threads & Index"}</span>
            </Button>
          </div>
        </header>

        <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
          <aside
            aria-label="Chat sidebar"
            className={`flex-col gap-4 lg:flex lg:h-[calc(100dvh-7.5rem)] ${
              mobileRailOpen ? "flex" : "hidden"
            }`}
          >
            <KnowledgeStatusCard
              status={knowledgeStatusQuery.data}
              isLoading={knowledgeStatusQuery.isPending}
              isRefreshing={refreshKnowledgeMutation.isRefreshing}
              refreshError={refreshKnowledgeMutation.error}
              autoRefresh={autoRefreshKnowledge}
              onAutoRefreshChange={setAutoRefreshKnowledge}
              onRefresh={handleManualRefresh}
            />

            <ChatThreadList
              threads={threads}
              activeThreadId={activeThreadId}
              isLoading={threadsQuery.isPending}
              isCreating={createThreadMutation.isCreating}
              deletingThreadId={deletingThreadId}
              onSelectThread={handleSelectThread}
              onCreateThread={() => void handleCreateThread()}
              onDeleteThread={(threadId) => void handleDeleteThread(threadId)}
            />
          </aside>

          <section
            aria-label="Active chat conversation"
            className="material-glass-featured flex h-[calc(100dvh-9rem)] min-h-[32rem] flex-col overflow-hidden rounded-2xl border border-border-subtle lg:h-[calc(100dvh-7.5rem)]"
          >
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle/80 bg-surface/55 px-4 py-3 sm:px-5">
              {isRenaming && activeThreadId ? (
                <ThreadRenameInlineForm
                  initialTitle={currentTitle}
                  isSaving={updateThreadMutation.isUpdating}
                  onCancel={() => setIsRenaming(false)}
                  onSave={handleRenameSave}
                />
              ) : (
                <div className="flex min-w-0 items-center gap-2">
                  <h2 className="truncate text-sm font-semibold text-ink sm:text-base">
                    {currentTitle}
                  </h2>
                  {activeThreadId ? (
                    <button
                      type="button"
                      aria-label="Rename conversation"
                      onClick={() => setIsRenaming(true)}
                      className="rounded-lg p-1.5 text-ink-muted transition-colors hover:bg-surface-strong/70 hover:text-brand focus-visible:outline-2 focus-visible:outline-brand"
                    >
                      <Pencil
                        size={14}
                        aria-hidden="true"
                      />
                    </button>
                  ) : null}
                </div>
              )}

              {autoRefreshNotice ? (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-success/45 bg-success/15 px-2.5 py-1 text-[11px] font-semibold text-success">
                  <Sparkles
                    size={12}
                    aria-hidden="true"
                  />
                  <span>Knowledge index auto-synced</span>
                </span>
              ) : null}
            </div>

            <ChatMessageList
              organizationName={organization.data.name}
              messages={messages}
              pendingUserPrompt={pendingUserPrompt}
              isLoadingThread={
                Boolean(activeThreadId) && threadDetailQuery.isPending
              }
              onSelectStarterPrompt={(prompt) => {
                if (!sendMessageMutation.isSending) {
                  void handleSendPrompt(prompt);
                }
              }}
            />

            <ChatComposer
              isSending={
                sendMessageMutation.isSending || createThreadMutation.isCreating
              }
              sendError={
                sendMessageMutation.error ?? createThreadMutation.error
              }
              onSend={handleSendPrompt}
            />
          </section>
        </div>
      </div>
    </main>
  );
}
