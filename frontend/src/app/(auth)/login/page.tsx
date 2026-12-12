"use client";

import { Button } from "@/components/buttons/button";
import {
  AuthHeading,
  AuthField,
  AuthError,
  AuthLink,
} from "@/components/auth/auth-ui";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRef, type BaseSyntheticEvent } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useRouter } from "next/navigation";

import { useLogin } from "@/hooks/use-auth";
import { zUserRegister } from "@/lib/api/generated/zod.gen";
import { ApiError } from "@/lib/api/api-error";

const schema = z.object({
  email: z.string().trim().pipe(zUserRegister.shape.email),
  password: z.string().min(1, "Enter your password"),
});

type FormValues = z.infer<typeof schema>;

export default function LoginPage() {
  const mutation = useLogin();
  const router = useRouter();
  const submitting = useRef(false);
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = (event?: BaseSyntheticEvent) => {
    return form.handleSubmit(async (values) => {
      if (submitting.current) {
        return;
      }

      form.clearErrors();
      submitting.current = true;
      try {
        await mutation.mutateAsync({
          body: { username: values.email, password: values.password },
        });
        form.reset();
        router.replace("/dashboard");
      } catch (error) {
        form.setError("root.server", {
          type: "server",
          message:
            error instanceof ApiError && error.status === 401
              ? "Incorrect email or password."
              : error instanceof ApiError
                ? error.message
                : "Unable to sign in. Please try again.",
        });
      } finally {
        submitting.current = false;
      }
    })(event);
  };

  return (
    <>
      <AuthHeading title="Welcome back">
        Sign in to your Outreacher account.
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
        <AuthField
          id="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          error={form.formState.errors.password?.message}
          {...form.register("password")}
        />
        <div className="text-right text-sm">
          <AuthLink href="/forgot-password">Forgot password?</AuthLink>
        </div>
        <AuthError message={form.formState.errors.root?.server?.message} />
        <Button
          type="submit"
          className="w-full"
          disabled={form.formState.isSubmitting || mutation.isSuccess}
        >
          {form.formState.isSubmitting ? "Signing in…" : "Sign in"}
        </Button>
      </form>
      <p className="mt-7 text-center text-sm text-ink-secondary">
        New to Outreacher? <AuthLink href="/signup">Create an account</AuthLink>
      </p>
    </>
  );
}
