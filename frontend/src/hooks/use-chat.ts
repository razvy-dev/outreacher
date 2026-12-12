"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  chatCreateChatThreadMutation,
  chatDeleteChatThreadMutation,
  chatGetChatThreadOptions,
  chatGetChatThreadQueryKey,
  chatListChatThreadsOptions,
  chatListChatThreadsQueryKey,
  chatSendChatMessageMutation,
  chatUpdateChatThreadMutation,
  organizationKnowledgeGetOrganizationKnowledgeStatusOptions,
  organizationKnowledgeGetOrganizationKnowledgeStatusQueryKey,
  organizationKnowledgeRefreshOrganizationKnowledgeMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  ChatMessageCreate,
  ChatThreadCreate,
  ChatThreadDetail,
  ChatThreadsPublic,
  ChatThreadUpdate,
  ChatTurnResponse,
} from "@/lib/api/generated/types.gen";

/** Lists all chat threads for the active organization. */
export function useChatThreads(enabled = true) {
  return useQuery({
    ...chatListChatThreadsOptions({ client }),
    enabled,
    retry: false,
  });
}

/** Loads a single chat thread and its ordered message history. */
export function useChatThread(threadId: string | null) {
  return useQuery({
    ...chatGetChatThreadOptions({
      client,
      path: { thread_id: threadId ?? "" },
    }),
    enabled: Boolean(threadId),
    retry: false,
  });
}

/** Creates a new chat thread for the active organization. */
export function useCreateChatThread() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...chatCreateChatThreadMutation({ client }),
    retry: false,
    onSuccess: (createdThread) => {
      const detail: ChatThreadDetail = {
        thread: createdThread,
        messages: [],
      };
      queryClient.setQueryData(
        chatGetChatThreadQueryKey({
          client,
          path: { thread_id: createdThread.id },
        }),
        detail,
      );
      void queryClient.invalidateQueries({
        queryKey: chatListChatThreadsQueryKey({ client }),
      });
    },
  });

  return {
    createThread: (payload: ChatThreadCreate = {}) =>
      mutation.mutateAsync({ body: payload }),
    isCreating: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Renames an existing chat thread. */
export function useUpdateChatThread() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...chatUpdateChatThreadMutation({ client }),
    retry: false,
    onSuccess: (updatedThread) => {
      void queryClient.invalidateQueries({
        queryKey: chatListChatThreadsQueryKey({ client }),
      });
      void queryClient.invalidateQueries({
        queryKey: chatGetChatThreadQueryKey({
          client,
          path: { thread_id: updatedThread.id },
        }),
      });
    },
  });

  return {
    updateThread: (threadId: string, payload: ChatThreadUpdate) =>
      mutation.mutateAsync({
        path: { thread_id: threadId },
        body: payload,
      }),
    isUpdating: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Deletes a chat thread and removes its cached messages. */
export function useDeleteChatThread() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...chatDeleteChatThreadMutation({ client }),
    retry: false,
    onSuccess: (_response, variables) => {
      const deletedId = variables.path.thread_id;
      queryClient.setQueryData<ChatThreadsPublic>(
        chatListChatThreadsQueryKey({ client }),
        (previous) => {
          if (!previous) {
            return previous;
          }
          const filtered = previous.data.filter(
            (item) => item.id !== deletedId,
          );
          return {
            data: filtered,
            count: Math.max(0, previous.count - 1),
          };
        },
      );
      queryClient.removeQueries({
        queryKey: chatGetChatThreadQueryKey({
          client,
          path: { thread_id: deletedId },
        }),
      });
      void queryClient.invalidateQueries({
        queryKey: chatListChatThreadsQueryKey({ client }),
      });
    },
  });

  return {
    deleteThread: (threadId: string) =>
      mutation.mutateAsync({
        path: { thread_id: threadId },
      }),
    isDeleting: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Sends a user message in a thread and updates thread + knowledge caches. */
export function useSendChatMessage(organizationId: string | undefined) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...chatSendChatMessageMutation({ client }),
    retry: false,
    onSuccess: (turn: ChatTurnResponse) => {
      const threadDetailKey = chatGetChatThreadQueryKey({
        client,
        path: { thread_id: turn.thread.id },
      });
      queryClient.setQueryData<ChatThreadDetail>(
        threadDetailKey,
        (previous) => {
          const existingMessages = previous?.messages ?? [];
          const knownIds = new Set(existingMessages.map((item) => item.id));
          const appended = [...existingMessages];
          if (!knownIds.has(turn.user_message.id)) {
            appended.push(turn.user_message);
          }
          if (!knownIds.has(turn.assistant_message.id)) {
            appended.push(turn.assistant_message);
          }
          return {
            thread: turn.thread,
            messages: appended,
          };
        },
      );

      if (organizationId) {
        queryClient.setQueryData(
          organizationKnowledgeGetOrganizationKnowledgeStatusQueryKey({
            client,
            path: { organization_id: organizationId },
          }),
          turn.knowledge_status,
        );
      }

      void queryClient.invalidateQueries({
        queryKey: chatListChatThreadsQueryKey({ client }),
      });
    },
  });

  return {
    sendMessage: (threadId: string, payload: ChatMessageCreate) =>
      mutation.mutateAsync({
        path: { thread_id: threadId },
        body: payload,
      }),
    lastTurn: mutation.data ?? null,
    isSending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Fetches the live status of the organization's RAG knowledge index. */
export function useOrganizationKnowledgeStatus(
  organizationId: string | undefined,
) {
  return useQuery({
    ...organizationKnowledgeGetOrganizationKnowledgeStatusOptions({
      client,
      path: { organization_id: organizationId ?? "" },
    }),
    enabled: Boolean(organizationId),
    retry: false,
  });
}

/** Triggers an explicit rebuild/sync of the organization's RAG knowledge index. */
export function useRefreshOrganizationKnowledge(
  organizationId: string | undefined,
) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...organizationKnowledgeRefreshOrganizationKnowledgeMutation({ client }),
    retry: false,
    onSuccess: (status) => {
      if (organizationId) {
        queryClient.setQueryData(
          organizationKnowledgeGetOrganizationKnowledgeStatusQueryKey({
            client,
            path: { organization_id: organizationId },
          }),
          status,
        );
      }
    },
  });

  return {
    refreshKnowledge: () => {
      if (!organizationId) {
        return Promise.reject(new Error("Organization not loaded"));
      }
      return mutation.mutateAsync({
        path: { organization_id: organizationId },
      });
    },
    isRefreshing: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}
