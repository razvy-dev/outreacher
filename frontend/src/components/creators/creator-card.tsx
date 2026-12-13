"use client";

import { useState } from "react";
import {
  BadgeCheck,
  ExternalLink,
  Mail,
  Pencil,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/buttons/button";
import {
  CreatorEditForm,
  type CreatorEditValues,
} from "@/components/creators/creator-edit-form";
import type { CreatorPublic } from "@/lib/api/generated/types.gen";

const PLATFORM_LABEL: Record<string, string> = {
  instagram: "Instagram",
  tiktok: "TikTok",
  youtube: "YouTube",
  facebook: "Facebook",
  other: "Other",
};

const compactCount = new Intl.NumberFormat("en", {
  notation: "compact",
  maximumFractionDigits: 1,
});

function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return compactCount.format(value);
}

function initials(creator: CreatorPublic): string {
  const source = creator.display_name ?? creator.username;
  return source.slice(0, 2).toUpperCase();
}

type CreatorCardProps = {
  creator: CreatorPublic;
  isSaving: boolean;
  isDeleting: boolean;
  actionError: string | null;
  onSave: (creatorId: string, values: CreatorEditValues) => void;
  onDelete: (creatorId: string) => void;
};

/** One influencer row: identity, platform stats, contact info, and actions. */
export function CreatorCard({
  creator,
  isSaving,
  isDeleting,
  actionError,
  onSave,
  onDelete,
}: CreatorCardProps) {
  const [editing, setEditing] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  const handleSave = (values: CreatorEditValues) => {
    onSave(creator.id, values);
    setEditing(false);
  };

  return (
    <li className="material-glass flex flex-col gap-4 rounded-2xl border border-border-subtle p-4">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          {creator.avatar_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={creator.avatar_url}
              alt=""
              className="h-12 w-12 shrink-0 rounded-full border border-border-subtle object-cover"
              referrerPolicy="no-referrer"
            />
          ) : (
            <div
              aria-hidden="true"
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full border border-border-subtle bg-surface-strong/60 text-sm font-bold text-ink-secondary"
            >
              {initials(creator)}
            </div>
          )}
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <p className="truncate font-semibold text-ink">
                {creator.display_name ?? creator.username}
              </p>
              {creator.is_verified && (
                <BadgeCheck
                  size={16}
                  aria-label="Verified"
                  className="shrink-0 text-brand"
                />
              )}
            </div>
            <p className="truncate text-sm text-ink-secondary">
              @{creator.username} ·{" "}
              {PLATFORM_LABEL[creator.platform] ?? creator.platform}
            </p>
          </div>
        </div>

        <dl className="grid shrink-0 grid-cols-3 gap-4 text-center sm:text-right">
          <div>
            <dt className="text-xs font-medium text-ink-secondary">Followers</dt>
            <dd className="text-sm font-bold text-ink">
              {formatCount(creator.followers_count)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-ink-secondary">Following</dt>
            <dd className="text-sm font-bold text-ink">
              {formatCount(creator.following_count)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-ink-secondary">Posts</dt>
            <dd className="text-sm font-bold text-ink">
              {formatCount(creator.posts_count)}
            </dd>
          </div>
        </dl>

        <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-col sm:items-end">
          {creator.contact_email ? (
            <a
              href={`mailto:${creator.contact_email}`}
              className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold text-success transition-colors hover:bg-surface-strong/60 focus-visible:outline-2 focus-visible:outline-brand"
            >
              <Mail
                size={14}
                aria-hidden="true"
              />
              {creator.contact_email}
            </a>
          ) : (
            <span className="px-2 py-1 text-xs text-ink-secondary">
              No public email
            </span>
          )}
          <div className="flex items-center gap-1">
            <a
              href={creator.profile_url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={`View ${creator.username} on ${PLATFORM_LABEL[creator.platform] ?? creator.platform}`}
              className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold text-ink-secondary transition-colors hover:bg-surface-strong/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
            >
              <ExternalLink
                size={14}
                aria-hidden="true"
              />
              View profile
            </a>
            <button
              type="button"
              aria-label={`Edit ${creator.username}`}
              onClick={() => {
                setEditing((current) => !current);
                setConfirmingDelete(false);
              }}
              className="rounded-lg p-1.5 text-ink-secondary transition-colors hover:bg-surface-strong/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
            >
              <Pencil
                size={14}
                aria-hidden="true"
              />
            </button>
            <button
              type="button"
              aria-label={`Delete ${creator.username}`}
              onClick={() => {
                setConfirmingDelete((current) => !current);
                setEditing(false);
              }}
              className="rounded-lg p-1.5 text-ink-secondary transition-colors hover:bg-surface-strong/60 hover:text-danger focus-visible:outline-2 focus-visible:outline-brand"
            >
              <Trash2
                size={14}
                aria-hidden="true"
              />
            </button>
          </div>
        </div>
      </div>

      {creator.bio && !editing && (
        <p className="line-clamp-2 text-sm text-ink-secondary">{creator.bio}</p>
      )}

      {confirmingDelete && (
        <div
          role="alertdialog"
          aria-label={`Confirm deleting ${creator.username}`}
          className="flex flex-wrap items-center gap-3 rounded-xl border border-danger/40 bg-surface-strong/40 px-3 py-2.5"
        >
          <p className="min-w-0 flex-1 text-sm text-ink">
            Remove <strong>@{creator.username}</strong> (
            {PLATFORM_LABEL[creator.platform] ?? creator.platform}) from this
            organization?
          </p>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              disabled={isDeleting}
              onClick={() => onDelete(creator.id)}
            >
              {isDeleting ? "Removing…" : "Remove"}
            </Button>
            <Button
              variant="ghost"
              disabled={isDeleting}
              onClick={() => setConfirmingDelete(false)}
            >
              Keep
            </Button>
          </div>
        </div>
      )}

      {editing && (
        <div className="border-t border-border-subtle pt-4">
          <CreatorEditForm
            creator={creator}
            isSaving={isSaving}
            serverError={actionError}
            onSave={handleSave}
            onCancel={() => setEditing(false)}
          />
        </div>
      )}
    </li>
  );
}
