"use client";

import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Check,
  PanelLeft,
  Pencil,
  X,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { ChatComposer } from "@/components/chat/chat-composer";
import { ChatMessageList } from "@/components/chat/chat-message-list";
import { ChatThreadList } from "@/components/chat/chat-thread-list";
import { Input } from "@/components/inputs/input";
import { FieldError, LinkButton, Notice } from "@/components/setup/setup-ui";
import {
  useChatThread,
  useChatThreads,
  useCreateChatThread,
  useDeleteChatThread,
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
  const [pendingUserPrompt, setPendingUserPrompt] = useState<string | null>(
    null,
  );
  const [deletingThreadId, setDeletingThreadId] = useState<string | null>(null);
  const [isRenaming, setIsRenaming] = useState(false);
  const [mobileRailOpen, setMobileRailOpen] = useState(false);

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
    setPendingUserPrompt(content);

    try {
      let targetThreadId = activeThreadId;
      if (!targetThreadId) {
        const created = await createThreadMutation.createThread({});
        targetThreadId = created.id;
        setSelectedThreadId(created.id);
      }

      await sendMessageMutation.sendMessage(targetThreadId, {
        content,
        auto_refresh_knowledge: true,
      });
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

  if (organization.isPending) {
    return (
      <div className="flex min-h-0 flex-1 items-center justify-center">
        <p
          role="status"
          className="text-sm text-ink-secondary"
        >
          Loading organization workspace…
        </p>
      </div>
    );
  }

  if (organization.isError || !organization.data) {
    return (
      <div className="mx-auto w-full max-w-2xl space-y-6">
        <Notice
          tone="danger"
          title="Set up your organization first"
        >
          <p className="text-sm text-ink-secondary">
            Organization knowledge RAG requires an active organization profile.
            Complete onboarding to index your brand, ICP, and products.
          </p>
          <LinkButton href="/setup/organization">
            Set up organization
          </LinkButton>
        </Notice>
      </div>
    );
  }

  const messages = threadDetailQuery.data?.messages ?? [];
  const currentTitle =
    threadDetailQuery.data?.thread.title ??
    activeThreadMeta?.title ??
    "Organization Knowledge Assistant";

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <div className="grid min-h-0 flex-1 gap-4 overflow-y-auto lg:grid-cols-[19rem_minmax(0,1fr)] lg:overflow-visible">
        <aside
          aria-label="Chat sidebar"
          className={
            mobileRailOpen
              ? "flex max-h-[70dvh] min-h-0 flex-col gap-4 overflow-y-auto lg:max-h-none lg:overflow-visible"
              : "hidden min-h-0 flex-col lg:flex"
          }
        >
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
          className="material-glass-featured flex min-h-[26rem] flex-col overflow-hidden rounded-2xl border border-border-subtle lg:min-h-0"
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

            <Button
              variant="ghost"
              onClick={() => setMobileRailOpen((previous) => !previous)}
              aria-expanded={mobileRailOpen}
              aria-label={
                mobileRailOpen ? "Hide conversations" : "Show conversations"
              }
              className="min-h-9 gap-2 px-2.5 text-xs lg:hidden"
            >
              <PanelLeft
                size={15}
                aria-hidden="true"
              />
            </Button>
          </div>

          <ChatMessageList
            messages={messages}
            pendingUserPrompt={pendingUserPrompt}
            isLoadingThread={
              Boolean(activeThreadId) && threadDetailQuery.isPending
            }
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
  );
}
