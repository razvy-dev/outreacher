"use client";

import {
  humanizeKey,
  isRedactedKey,
  redactValue,
} from "@/components/campaigns/workflow/workflow-utils";

const MAX_DEPTH = 3;

type JsonRecord = Record<string, unknown>;

function isRecord(value: unknown): value is JsonRecord {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function isPrimitive(value: unknown): boolean {
  return value === null || typeof value !== "object";
}

function visibleEntries(record: JsonRecord): Array<[string, unknown]> {
  return Object.entries(record).filter(([key]) => !isRedactedKey(key));
}

function PrimitiveValue({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "") {
    return <span className="text-ink-muted">Not provided</span>;
  }
  if (typeof value === "boolean") {
    return <span>{value ? "Yes" : "No"}</span>;
  }
  if (typeof value === "number") {
    return <span data-numeric>{value}</span>;
  }
  const text = String(value);
  const looksTechnical = /^[0-9a-f-]{32,}$/i.test(text);
  return (
    <span
      className={
        looksTechnical
          ? "break-all font-mono text-xs text-ink-secondary"
          : "whitespace-pre-wrap break-words"
      }
    >
      {text}
    </span>
  );
}

function ValueView({ value, depth }: { value: unknown; depth: number }) {
  if (isPrimitive(value)) {
    return <PrimitiveValue value={value} />;
  }
  if (depth >= MAX_DEPTH) {
    return (
      <code className="block whitespace-pre-wrap break-all font-mono text-xs text-ink-secondary">
        {JSON.stringify(redactValue(value))}
      </code>
    );
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="text-ink-muted">None</span>;
    }
    return (
      <ul className="space-y-2">
        {value.map((item, index) => (
          <li
            key={index}
            className={
              isPrimitive(item)
                ? "flex gap-2 before:mt-2 before:size-1 before:shrink-0 before:rounded-full before:bg-ink-muted"
                : "border-l border-border-subtle pl-3"
            }
          >
            <ValueView
              value={item}
              depth={depth + 1}
            />
          </li>
        ))}
      </ul>
    );
  }
  return (
    <RecordView
      record={value as JsonRecord}
      depth={depth + 1}
    />
  );
}

function RecordView({ record, depth }: { record: JsonRecord; depth: number }) {
  const entries = visibleEntries(record);
  if (entries.length === 0) {
    return <span className="text-ink-muted">Empty</span>;
  }
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {entries.map(([key, item]) => (
        <div
          key={key}
          className={isPrimitive(item) ? "min-w-0" : "min-w-0 sm:col-span-2"}
        >
          <dt className="text-xs font-medium text-ink-muted">
            {humanizeKey(key)}
          </dt>
          <dd className="mt-1 min-w-0 text-sm text-ink">
            <ValueView
              value={item}
              depth={depth}
            />
          </dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * Renders an artifact payload as readable sections: scalar fields first, then
 * one section per nested object or list, with a raw JSON fallback.
 */
export function PayloadView({ payload }: { payload: JsonRecord }) {
  const entries = visibleEntries(payload);
  const scalars = entries.filter(([, value]) => isPrimitive(value));
  const sections = entries.filter(([, value]) => !isPrimitive(value));
  const hiddenCount = Object.keys(payload).length - entries.length;

  return (
    <div className="space-y-5">
      {scalars.length > 0 && (
        <RecordView
          record={Object.fromEntries(scalars)}
          depth={0}
        />
      )}
      {sections.map(([key, value]) => (
        <section
          key={key}
          className="space-y-2 border-t border-border-subtle pt-4"
        >
          <h4 className="text-sm font-semibold text-ink">{humanizeKey(key)}</h4>
          {isRecord(value) ? (
            <RecordView
              record={value}
              depth={1}
            />
          ) : (
            <ValueView
              value={value}
              depth={1}
            />
          )}
        </section>
      ))}
      {entries.length === 0 && (
        <p className="text-sm text-ink-muted">This output has no fields.</p>
      )}
      {hiddenCount > 0 && (
        <p className="text-xs text-ink-muted">
          {hiddenCount} field{hiddenCount === 1 ? "" : "s"} hidden because they
          look like credentials or internal reasoning.
        </p>
      )}
      <details className="rounded-xl border border-border-subtle">
        <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
          Raw JSON
        </summary>
        <pre className="max-h-96 overflow-auto border-t border-border-subtle p-3 font-mono text-xs leading-5 text-ink-secondary">
          {JSON.stringify(redactValue(payload), null, 2)}
        </pre>
      </details>
    </div>
  );
}
