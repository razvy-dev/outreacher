import { queryOptions } from "@tanstack/react-query";
import type { Platform } from "@/lib/api/generated/types.gen";

export type CreatorPublic = {
  id: string;
  organization_id: string;
  platform: Platform;
  external_id: string;
  username: string;
  display_name?: string | null;
  profile_url: string;
  avatar_url?: string | null;
  bio?: string | null;
  external_url?: string | null;
  is_verified?: boolean;
  is_private?: boolean;
  is_business_account?: boolean | null;
  category_name?: string | null;
  followers_count?: number | null;
  following_count?: number | null;
  posts_count?: number | null;
  bio_links?: Array<Record<string, unknown>>;
  business_address?: Record<string, unknown> | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  is_paid_ugc_suitable?: boolean | null;
  raw_profile?: Record<string, unknown> | null;
  last_fetched_at?: string | null;
  created_at: string;
  updated_at: string;
};

export type CreatorUpdate = {
  display_name?: string | null;
  avatar_url?: string | null;
  bio?: string | null;
  external_url?: string | null;
  is_verified?: boolean | null;
  is_private?: boolean | null;
  is_business_account?: boolean | null;
  category_name?: string | null;
  followers_count?: number | null;
  following_count?: number | null;
  posts_count?: number | null;
  bio_links?: Array<Record<string, unknown>> | null;
  business_address?: Record<string, unknown> | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  is_paid_ugc_suitable?: boolean | null;
  raw_profile?: Record<string, unknown> | null;
  last_fetched_at?: string | null;
};

export type CreatorSearchResult = {
  platform: Platform;
  external_id: string;
  username: string;
  display_name?: string | null;
  profile_url: string;
  avatar_url?: string | null;
  is_verified?: boolean;
  followers_count?: number | null;
  following_count?: number | null;
  posts_count?: number | null;
  bio?: string | null;
  bio_links?: Array<Record<string, unknown>>;
  external_url?: string | null;
  contact_email?: string | null;
  raw?: Record<string, unknown> | null;
};

export type CreatorSearchResponse = {
  query: string;
  instagram: Array<CreatorSearchResult>;
  tiktok: Array<CreatorSearchResult>;
};

export const creatorsListCreatorsQueryKey = (options: {
  query: { organization_id: string };
}) => ["creators", "list", options.query.organization_id] as const;

export const creatorsListCreatorsOptions = (options: {
  client: unknown;
  query: { organization_id: string };
}) =>
  queryOptions<CreatorPublic[]>({
    queryKey: creatorsListCreatorsQueryKey(options),
    queryFn: async () => [],
  });

export async function creatorsSearchCreators(_options: {
  client: unknown;
  query: { q: string };
}): Promise<{ data: CreatorSearchResponse | undefined; error: unknown }> {
  return {
    data: undefined,
    error: new Error("Creator platform search is disabled."),
  };
}
