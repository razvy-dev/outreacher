"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";

import {
  loginLoginAccessTokenMutation,
  loginLogoutMutation,
  loginRecoverPasswordMutation,
  loginResetPasswordMutation,
  usersRegisterUserMutation,
  usersReadUserMeOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { ApiError } from "@/lib/api/api-error";

export function useCurrentUser() {
  const query = useQuery({
    ...usersReadUserMeOptions({ client }),
    meta: { suppressUnauthorizedRedirect: true },
    retry: false,
  });

  const isUnauthenticated =
    query.error instanceof ApiError && query.error.status === 401;

  return {
    query,
    user: query.data ?? null,
    isAuthenticated: Boolean(query.data),
    isUnauthenticated,
    isAuthUnknown: query.isPending || (query.isError && !isUnauthenticated),
  };
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    ...loginLoginAccessTokenMutation({ client }),
    meta: { suppressUnauthorizedRedirect: true },
    onSuccess: () => {
      queryClient.clear();
    },
  });
}

export function useSignup() {
  return useMutation({
    ...usersRegisterUserMutation({ client }),
    retry: false,
    meta: { suppressUnauthorizedRedirect: true },
  });
}

export function useForgotPassword() {
  return useMutation({
    ...loginRecoverPasswordMutation({ client }),
    retry: false,
    meta: { suppressUnauthorizedRedirect: true },
  });
}

export function useResetPassword() {
  return useMutation({
    ...loginResetPasswordMutation({ client }),
    retry: false,
    meta: { suppressUnauthorizedRedirect: true },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();

  return useMutation({
    ...loginLogoutMutation({ client }),
    onSuccess: () => {
      queryClient.clear();
    },
  });
}
