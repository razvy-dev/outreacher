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
import { useRef, type BaseSyntheticEvent } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useForgotPassword } from "@/hooks/use-auth";
import { zUserRegister } from "@/lib/api/generated/zod.gen";
import { ApiError } from "@/lib/api/api-error";

const schema = z.object({
  email: z.string().trim().pipe(zUserRegister.shape.email),
});

type FormValues = z.infer<typeof schema>;

export default function ForgotPasswordPage() {
  const mutation = useForgotPassword();
  const submitting = useRef(false);
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { email: "" },
  });

  const onSubmit = (event?: BaseSyntheticEvent) => {
    return form.handleSubmit(async (values) => {
      if (submitting.current || mutation.isSuccess) {
        return;
      }

      form.clearErrors();
      submitting.current = true;
      try {
        await mutation.mutateAsync({ path: { email: values.email } });
        form.reset();
      } catch (error) {
        form.setError("root.server", {
          type: "server",
          message:
            error instanceof ApiError
              ? error.message
              : "Unable to request a reset link. Please try again.",
        });
      } finally {
        submitting.current = false;
      }
    })(event);
  };

  if (mutation.isSuccess) {
    return (
      <AuthSuccess title="Check your inbox">
        If an account exists for that email, you’ll receive a password reset
        link. Check your spam folder if it doesn’t arrive.
      </AuthSuccess>
    );
  }

  return (
    <>
      <AuthHeading title="Forgot password?">
        Enter your account email and we’ll send you a link to reset your
        password.
      </AuthHeading>
      <form
        noValidate
        onSubmit={onSubmit}
        className="space-y-5"
        aria-busy={form.formState.isSubmitting}
      >
        <AuthField
          id="email"
          label="Email address"
          type="email"
          autoComplete="email"
          error={form.formState.errors.email?.message}
          {...form.register("email")}
        />
        <AuthError message={form.formState.errors.root?.server?.message} />
        <Button
          type="submit"
          className="w-full"
          disabled={form.formState.isSubmitting || mutation.isSuccess}
        >
          {form.formState.isSubmitting
            ? "Sending reset link…"
            : "Send reset link"}
        </Button>
      </form>
      <p className="mt-7 text-center text-sm">
        <AuthLink href="/login">Back to sign in</AuthLink>
      </p>
    </>
  );
}
