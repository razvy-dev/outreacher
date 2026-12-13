"use client";

import { useState } from "react";
import { Play } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { useAssetUrl } from "@/hooks/use-campaign-workflow";
import {
  HashText,
  LoadingLine,
} from "@/components/campaigns/workflow/workflow-ui";

type AssetRef = { asset_id?: unknown; checksum?: unknown; mime?: unknown };

function isPlayable(mime: string): boolean {
  return (
    mime.startsWith("video/") ||
    mime.startsWith("audio/") ||
    mime.startsWith("image/")
  );
}

function AssetPlayer({ assetId, mime }: { assetId: string; mime: string }) {
  const url = useAssetUrl(assetId, true);
  if (url.isPending) {
    return <LoadingLine>Loading private asset…</LoadingLine>;
  }
  if (url.isError) {
    return (
      <p
        role="alert"
        className="text-sm text-danger"
      >
        This asset could not be opened. It may still be processing or no
        longer available.
      </p>
    );
  }
  if (mime.startsWith("video/")) {
    return (
      <video
        controls
        preload="metadata"
        src={url.data.url}
        className="h-auto max-h-[28rem] w-auto max-w-full rounded-xl bg-black sm:max-w-xs"
      >
        <track kind="captions" />
      </video>
    );
  }
  if (mime.startsWith("audio/")) {
    return (
      <audio
        controls
        src={url.data.url}
        className="w-full"
      />
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- signed, short-lived private URL
    <img
      src={url.data.url}
      alt="Artifact asset preview"
      className="max-h-72 rounded-xl"
    />
  );
}

function AssetRow({ asset }: { asset: AssetRef }) {
  const [open, setOpen] = useState(false);
  const assetId = typeof asset.asset_id === "string" ? asset.asset_id : "";
  const mime = typeof asset.mime === "string" ? asset.mime : "unknown";
  const checksum = typeof asset.checksum === "string" ? asset.checksum : null;

  return (
    <li className="space-y-3 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <span className="font-medium text-ink">{mime}</span>
        <span className="inline-flex items-center gap-1 text-xs text-ink-muted">
          id
          <HashText
            value={assetId}
            label="asset id"
          />
        </span>
        <span className="inline-flex items-center gap-1 text-xs text-ink-muted">
          checksum
          <HashText
            value={checksum}
            label="checksum"
          />
        </span>
        {assetId && isPlayable(mime) && !open && (
          <Button
            variant="ghost"
            onClick={() => setOpen(true)}
          >
            <Play
              size={14}
              aria-hidden="true"
            />
            Preview
          </Button>
        )}
      </div>
      {open && (
        <AssetPlayer
          assetId={assetId}
          mime={mime}
        />
      )}
    </li>
  );
}

/** Private assets referenced by an artifact, previewable on demand. */
export function AssetRefs({ assets }: { assets: AssetRef[] }) {
  if (assets.length === 0) return null;
  return (
    <ul className="divide-y divide-border-subtle">
      {assets.map((asset, index) => (
        <AssetRow
          key={`${String(asset.asset_id)}-${index}`}
          asset={asset}
        />
      ))}
    </ul>
  );
}
