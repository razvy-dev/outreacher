"use client";

import { useId } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { SendHorizontal } from "lucide-react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { Textarea } from "@/components/inputs/input";
import { FieldError } from "@/components/setup/setup-ui";
import { ApiError } from "@/lib/api/api-error";

const composerSchema = z.object({
  content: z
    .string()
    .trim()
    .min(1, "Enter a question for your organization assistant.")
    .max(8000, "Messages must be at most 8,000 characters."),
});

type ComposerFormValues = z.infer<typeof composerSchema>;

type ChatComposerProps = {
  isSending: boolean;
  sendError: unknown;
  onSend: (content: string) => Promise<void>;
};

function getSendErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Could not complete the chat request. Please try again.";
}

export function ChatComposer({
  isSending,
  sendError,
  onSend,
}: ChatComposerProps) {
  const inputId = useId();
  const errorId = `${inputId}-error`;
  const form = useForm<ComposerFormValues>({
    resolver: zodResolver(composerSchema),
    defaultValues: {
      content: "",
    },
  });

  const currentContent = useWatch({
    control: form.control,
    name: "content",
  });

  const submitForm = form.handleSubmit(async (values) => {
    try {
      await onSend(values.content);
      form.reset({ content: "" });
    } catch {
      // Preserve the user's draft in the composer when a provider/MCP error occurs.
    }
  });

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!isSending) {
        void submitForm();
      }
    }
  };

  const validationError = form.formState.errors.content?.message;

  return (
    <form
      onSubmit={submitForm}
      noValidate
      className="border-t border-border-subtle/80 bg-surface/65 p-3.5 sm:p-4"
    >
      {sendError ? (
        <div
          role="alert"
          className="mb-3 rounded-xl border border-danger/45 bg-danger/10 px-3.5 py-2.5 text-xs text-danger"
        >
          {getSendErrorMessage(sendError)}
        </div>
      ) : null}

      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1 space-y-1.5">
          <label
            htmlFor={inputId}
            className="sr-only"
          >
            Message your organization RAG assistant
          </label>
          <Textarea
            id={inputId}
            rows={2}
            disabled={isSending}
            placeholder="Ask about your brand voice, products, EUR price tiers, ICPs, or guidelines… (Enter to send, Shift+Enter for new line)"
            aria-invalid={Boolean(validationError)}
            aria-describedby={validationError ? errorId : undefined}
            onKeyDown={handleKeyDown}
            className="min-h-[54px] resize-none bg-surface-raised/85"
            {...form.register("content")}
          />
          <FieldError
            id={errorId}
            message={validationError}
          />
        </div>

        <Button
          type="submit"
          variant="primary"
          disabled={isSending}
          className="shrink-0 gap-2 sm:min-h-[54px] sm:px-5"
        >
          <span>{isSending ? "Thinking…" : "Send"}</span>
          <SendHorizontal
            size={16}
            aria-hidden="true"
          />
        </Button>
      </div>

      <div className="mt-2 flex items-center justify-between text-[11px] text-ink-muted">
        <span>
          Grounded via MCP{" "}
          <code className="font-mono text-ink-secondary">
            organization_knowledge_search
          </code>
        </span>
        <span data-numeric>{currentContent.length} / 8000</span>
      </div>
    </form>
  );
}
