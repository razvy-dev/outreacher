"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  organizationsGetCurrentOrganizationOptions,
  productsCreateProductMutation,
  productsDeleteProductMutation,
  productsGetProductOptions,
  productsGetProductQueryKey,
  productsListProductsOptions,
  productsListProductsQueryKey,
  productsUpdateProductMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  ProductCreate,
  ProductUpdate,
} from "@/lib/api/generated/types.gen";

/** Active organization resolved from the authenticated user's session. */
export function useCurrentOrganization() {
  return useQuery({
    ...organizationsGetCurrentOrganizationOptions({ client }),
    retry: false,
  });
}

/** Lists all products belonging to the authenticated user's active organization. */
export function useProducts() {
  return useQuery({
    ...productsListProductsOptions({ client }),
    retry: false,
  });
}

/** Fetches a single product by ID for the active organization. */
export function useProduct(productId: string | undefined) {
  return useQuery({
    ...productsGetProductOptions({
      client,
      path: { product_id: productId ?? "" },
    }),
    enabled: Boolean(productId),
    retry: false,
  });
}

/**
 * Creates a product for the authenticated user's active organization
 * (POST /products/).
 */
export function useCreateProduct() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...productsCreateProductMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: productsListProductsQueryKey({ client }),
      }),
  });

  return {
    createProduct: (product: ProductCreate) =>
      mutation.mutateAsync({ body: product }),
    product: mutation.data ?? null,
    error: mutation.error,
    isSaving: mutation.isPending,
    isSaved: mutation.isSuccess,
    reset: mutation.reset,
  };
}

/** Updates an existing product (PATCH /products/{product_id}). */
export function useUpdateProduct() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...productsUpdateProductMutation({ client }),
    retry: false,
    onSuccess: (product, variables) => {
      queryClient.setQueryData(
        productsGetProductQueryKey({
          client,
          path: { product_id: variables.path.product_id },
        }),
        product,
      );
      queryClient.invalidateQueries({
        queryKey: productsListProductsQueryKey({ client }),
      });
    },
  });

  return {
    updateProduct: (productId: string, product: ProductUpdate) =>
      mutation.mutateAsync({
        path: { product_id: productId },
        body: product,
      }),
    product: mutation.data ?? null,
    error: mutation.error,
    isSaving: mutation.isPending,
    reset: mutation.reset,
  };
}

/** Deletes a product (DELETE /products/{product_id}). */
export function useDeleteProduct() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...productsDeleteProductMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: productsListProductsQueryKey({ client }),
      }),
  });

  return {
    deleteProduct: (productId: string) =>
      mutation.mutateAsync({
        path: { product_id: productId },
      }),
    error: mutation.error,
    isDeleting: mutation.isPending,
    reset: mutation.reset,
  };
}
