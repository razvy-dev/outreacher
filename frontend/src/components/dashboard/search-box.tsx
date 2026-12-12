"use client";

import { Megaphone, Package, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useSearch } from "@/hooks/use-search";

/** Top-bar search over products and campaigns, with a results popover. */
export function SearchBox() {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLFormElement>(null);
  const search = useSearch(query);

  useEffect(() => {
    function closeOnOutsideClick(event: MouseEvent) {
      if (!containerRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", closeOnOutsideClick);
    return () => document.removeEventListener("mousedown", closeOnOutsideClick);
  }, []);

  const products = search.data?.products ?? [];
  const campaigns = search.data?.campaigns ?? [];
  const hasQuery = query.trim().length > 0;
  const hasResults = products.length + campaigns.length > 0;

  return (
    <form
      ref={containerRef}
      role="search"
      className="relative min-w-0 flex-1"
      onSubmit={(event) => event.preventDefault()}
      onKeyDown={(event) => {
        if (event.key === "Escape") setOpen(false);
      }}
    >
      <Search
        aria-hidden="true"
        size={18}
        className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-ink-muted"
      />
      <input
        type="search"
        name="q"
        aria-label="Search products and campaigns"
        placeholder="Search products and campaigns…"
        autoComplete="off"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        className="ui-input min-h-12 pl-11!"
      />

      {open && hasQuery ? (
        <div
          role="listbox"
          aria-label="Search results"
          className="material-panel-raised absolute inset-x-0 top-full z-20 mt-2 max-h-[28rem] overflow-y-auto rounded-2xl border border-border-subtle p-2"
        >
          {search.isError ? (
            <p role="alert" className="px-3 py-2 text-sm text-danger">
              Search is unavailable right now. Try again in a moment.
            </p>
          ) : !hasResults ? (
            <p className="px-3 py-2 text-sm text-ink-muted">
              {search.isPending
                ? "Searching…"
                : `No products or campaigns match “${search.debouncedQuery}”.`}
            </p>
          ) : (
            <>
              {campaigns.length > 0 ? (
                <ResultGroup label="Campaigns">
                  {campaigns.map((campaign) => (
                    <li key={campaign.id}>
                      <Link
                        href={`/dashboard/campaigns/${campaign.id}`}
                        onClick={() => setOpen(false)}
                        className="flex items-start gap-3 rounded-xl px-3 py-2 hover:bg-surface-strong focus-visible:bg-surface-strong"
                      >
                        <Megaphone
                          aria-hidden="true"
                          size={16}
                          className="mt-1 shrink-0 text-brand"
                        />
                        <span className="min-w-0">
                          <span className="block truncate font-medium text-ink">
                            {campaign.name}
                          </span>
                          {campaign.current_input?.original_text ? (
                            <span className="block truncate text-sm text-ink-muted">
                              {campaign.current_input.original_text}
                            </span>
                          ) : null}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ResultGroup>
              ) : null}
              {products.length > 0 ? (
                <ResultGroup label="Products">
                  {products.map((product) => (
                    <li
                      key={product.id}
                      className="flex items-start gap-3 rounded-xl px-3 py-2"
                    >
                      <Package
                        aria-hidden="true"
                        size={16}
                        className="mt-1 shrink-0 text-info"
                      />
                      <span className="min-w-0">
                        <span className="block truncate font-medium text-ink">
                          {product.name}
                        </span>
                        <span className="block truncate text-sm text-ink-muted">
                          {[product.venue, product.description]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      </span>
                    </li>
                  ))}
                </ResultGroup>
              ) : null}
            </>
          )}
        </div>
      ) : null}
    </form>
  );
}

function ResultGroup({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <section className="py-1">
      <h2 className="px-3 pb-1 text-xs font-semibold text-ink-secondary">
        {label}
      </h2>
      <ul>{children}</ul>
    </section>
  );
}
