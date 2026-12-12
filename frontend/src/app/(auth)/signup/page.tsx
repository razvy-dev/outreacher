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

import { useSignup } from "@/hooks/use-auth";
import { zUserRegister } from "@/lib/api/generated/zod.gen";
import { ApiError } from "@/lib/api/api-error";

const signupSchema = zUserRegister
  .extend({
    email: z.string().trim().pipe(zUserRegister.shape.email),
    full_name: z.string().trim().max(255),
    confirm_password: z.string().min(1, "Confirm your password"),
  })
  .refine((values) => values.password === values.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });

type SignupValues = z.infer<typeof signupSchema>;

export default function SignupPage() {
  const mutation = useSignup();
  const submitting = useRef(false);
  const form = useForm<SignupValues>({
    resolver: zodResolver(signupSchema),
    defaultValues: {
      email: "",
      full_name: "",
      password: "",
      confirm_password: "",
    },
  });

  const onSubmit = (event?: BaseSyntheticEvent) => {
    return form.handleSubmit(async (values) => {
      if (submitting.current || mutation.isSuccess) {
        return;
      }

      submitting.current = true;
      form.clearErrors();

      try {
        await mutation.mutateAsync({
          body: {
            email: values.email,
            full_name: values.full_name || null,
            password: values.password,
          },
        });
        // Clear the form after registration; mutation.data exposes the new user.
        form.reset();
      } catch (error) {
        if (
          error instanceof ApiError &&
          error.payload?.code === "email_already_registered"
        ) {
          form.setError("email", {
            type: "server",
            message: "An account with this email already exists.",
          });
        } else {
          form.setError("root.server", {
            type: "server",
            message:
              error instanceof ApiError
                ? error.message
                : "Unable to create your account. Please try again.",
          });
        }
      } finally {
        submitting.current = false;
      }
    })(event);
  };

  if (mutation.isSuccess) {
    return (
      <AuthSuccess title="Your account is ready" action="Continue to sign in">
        Sign in with your email and password to get started.
      </AuthSuccess>
    );
  }

  return (
    <>
      <AuthHeading title="Create your account">
        Start your next conversation with Outreacher.
      </AuthHeading>
      <form
        noValidate
        onSubmit={onSubmit}
        className="space-y-5"
        aria-busy={form.formState.isSubmitting}
      >
        <AuthField
          id="full_name"
          label="Full name (optional)"
          type="text"
          autoComplete="name"
          error={form.formState.errors.full_name?.message}
          {...form.register("full_name")}
        />
        <AuthField
          id="email"
          label="Email address"
          type="email"
          autoComplete="email"
          error={form.formState.errors.email?.message}
          {...form.register("email")}
        />
        <AuthField
          id="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          hint="Use 8–128 characters."
          error={form.formState.errors.password?.message}
          {...form.register("password")}
        />
        <AuthField
          id="confirm_password"
          label="Confirm password"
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
          {form.formState.isSubmitting ? "Creating account…" : "Create account"}
        </Button>
      </form>
      <p className="mt-7 text-center text-sm text-ink-secondary">
        Already have an account? <AuthLink href="/login">Sign in</AuthLink>
      </p>
    </>
  );
}
