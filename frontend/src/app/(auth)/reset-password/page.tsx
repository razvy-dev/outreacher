"use client";

import { Button } from "@/components/buttons/button";
import {
  AuthHeading,
  AuthField,
  AuthError,
  AuthLink,
  AuthSuccess,
} from "@/components/auth/auth-ui";

import { zodResolver } from "@hookform/resolvers/zod";
import { useSearchParams } from "next/navigation";
import { useRef, type BaseSyntheticEvent, Suspense } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useResetPassword } from "@/hooks/use-auth";
import { zNewPassword } from "@/lib/api/generated/zod.gen";
import { ApiError } from "@/lib/api/api-error";

const schema = zNewPassword
  .pick({ new_password: true })
  .extend({ confirm_password: z.string().min(1, "Confirm your password") })
  .refine((values) => values.new_password === values.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });

type FormValues = z.infer<typeof schema>;

function ResetPasswordContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token");
  const mutation = useResetPassword();
  const submitting = useRef(false);
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { new_password: "", confirm_password: "" },
  });

  const onSubmit = (event?: BaseSyntheticEvent) => {
    return form.handleSubmit(async (values) => {
      if (submitting.current || mutation.isSuccess) {
        return;
      }

      form.clearErrors();
      if (!token?.trim()) {
        form.setError("root.server", {
          type: "server",
          message: "This reset link is missing a token. Request a new link.",
        });
        return;
      }

      submitting.current = true;
      try {
        await mutation.mutateAsync({
          body: { token, new_password: values.new_password },
        });
        form.reset();
      } catch (error) {
        form.setError("root.server", {
          type: "server",
          message:
            error instanceof ApiError &&
            error.payload?.code === "invalid_reset_token"
              ? "This reset link is invalid or expired. Request a new link."
              : error instanceof ApiError
                ? error.message
                : "Unable to reset your password. Please try again.",
        });
      } finally {
        submitting.current = false;
      }
    })(event);
  };

  if (mutation.isSuccess) {
    return (
      <AuthSuccess title="Password updated">
        Your new password is ready. Use it the next time you sign in.
      </AuthSuccess>
    );
  }

  if (!token?.trim()) {
    return (
      <>
        <AuthHeading title="Request a new link">
          This password reset link is incomplete. Request a new link to reset
          your password.
        </AuthHeading>
        <AuthLink href="/forgot-password">Request reset link</AuthLink>
      </>
    );
  }

  return (
    <>
      <AuthHeading title="Set a new password">
        Choose a new password for your Outreacher account.
      </AuthHeading>
      <form
        noValidate
        onSubmit={onSubmit}
        className="space-y-5"
        aria-busy={form.formState.isSubmitting}
      >
        <AuthField
          id="new_password"
          label="New password"
          type="password"
          autoComplete="new-password"
          hint="Use 8–128 characters."
          error={form.formState.errors.new_password?.message}
          {...form.register("new_password")}
        />
        <AuthField
          id="confirm_password"
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          error={form.formState.errors.confirm_password?.message}
          {...form.register("confirm_password")}
        />
        <AuthError message={form.formState.errors.root?.server?.message} />
        <Button
          type="submit"
          className="w-full"
          disabled={form.formState.isSubmitting || mutation.isSuccess}
        >
          {form.formState.isSubmitting
            ? "Resetting password…"
            : "Reset password"}
        </Button>
      </form>
      <p className="mt-7 text-center text-sm">
        <AuthLink href="/forgot-password">Request a new reset link</AuthLink>
      </p>
    </>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <p role="status" className="text-sm text-ink-secondary">
          Loading password reset…
        </p>
      }
    >
      <ResetPasswordContent />
    </Suspense>
  );
}
