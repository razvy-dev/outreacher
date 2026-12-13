"use client";

import { useId, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CalendarRange,
  ChevronLeft,
  ChevronRight,
  Plus,
  SquareCheck,
  StickyNote,
  Video,
  X,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/components/buttons/button";
import { Input, Textarea } from "@/components/inputs/input";
import { PickerPopover } from "@/components/inputs/picker-popover";
import { assetsGetAssetUrlOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { client } from "@/lib/api/client";
import {
  useCampaignDayItems,
  useCampaignShorts,
  useCreateCampaignDayItem,
  useCreateCampaignShort,
  useDeleteCampaignDayItem,
  useDeleteCampaignShort,
  useUpdateCampaignDayItem,
} from "@/hooks/use-campaign-plan";
import { ApiError } from "@/lib/api/api-error";
import type {
  CampaignDayItemPublic,
  CampaignShortGenerationPublic,
  ShortPublic,
} from "@/lib/api/generated/types.gen";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
/** Months drawn at most; longer campaigns show a note instead of a huge page. */
const MAX_MONTHS = 24;

const pad = (value: number) => String(value).padStart(2, "0");
const toKey = (year: number, month: number, day: number) =>
  `${year}-${pad(month + 1)}-${pad(day)}`;

function parseKey(key: string): { year: number; month: number; day: number } {
  const [year, month, day] = key.split("-").map(Number);
  return { year, month: month - 1, day };
}

/** Whole days from `start` to `end`, both included (DST-safe via UTC). */
function countDays(start: string, end: string): number {
  const a = parseKey(start);
  const b = parseKey(end);
  const ms =
    Date.UTC(b.year, b.month, b.day) - Date.UTC(a.year, a.month, a.day);
  return Math.round(ms / 86_400_000) + 1;
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function formatLongDate(key: string): string {
  const { year, month, day } = parseKey(key);
  return new Date(year, month, day).toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });
}

/** Local `YYYY-MM-DD` of an ISO date-time, matching the grid's keys. */
export function shortDayKey(iso: string): string {
  const date = new Date(iso);
  return toKey(date.getFullYear(), date.getMonth(), date.getDate());
}

function apiMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Could not save the campaign plan. Try again.";
}

function withVideoType(file: File): File {
  if (file.type) return file;
  const extension = file.name.split(".").pop()?.toLowerCase();
  const mimeByExtension: Record<string, string> = {
    mp4: "video/mp4",
    m4v: "video/mp4",
    mov: "video/quicktime",
    webm: "video/webm",
    mkv: "video/x-matroska",
  };
  const mime = extension ? mimeByExtension[extension] : undefined;
  if (!mime) return file;
  return new File([file], file.name, {
    type: mime,
    lastModified: file.lastModified,
  });
}

type DayData = {
  shorts: (ShortPublic | CampaignShortGenerationPublic)[];
  notes: CampaignDayItemPublic[];
  tasks: CampaignDayItemPublic[];
};
type DayMap = Record<string, DayData>;
type Section = "shorts" | "notes" | "tasks";

const EMPTY_DAY: DayData = { shorts: [], notes: [], tasks: [] };

const SECTIONS: { id: Section; label: string }[] = [
  { id: "shorts", label: "Shorts" },
  { id: "notes", label: "Notes" },
  { id: "tasks", label: "Tasks" },
];

function itemCount(day: DayData | undefined): number {
  return day ? day.shorts.length + day.notes.length + day.tasks.length : 0;
}

function dayKeyFromShortDate(value: string): string {
  return value.slice(0, 10);
}

type MonthProps = {
  year: number;
  month: number;
  start: string;
  end: string;
  today: string;
  days: DayMap;
  selected: string | null;
  onSelect: (key: string, trigger: HTMLButtonElement) => void;
};

const CELL_BASE =
  "relative flex min-h-24 min-w-0 flex-col justify-between gap-2 border-b border-r border-border-subtle p-1.5 text-left sm:min-h-28 sm:p-2.5 lg:min-h-36";

function Chip({
  icon: Icon,
  count,
  label,
}: {
  icon: LucideIcon;
  count: number;
  label: string;
}) {
  if (count === 0) return null;
  return (
    <span
      title={`${count} ${label}`}
      className="inline-flex items-center gap-1 rounded-md bg-surface-strong/70 px-1.5 py-0.5 text-xs font-medium text-ink-secondary"
    >
      <Icon
        size={12}
        aria-hidden="true"
      />
      {count}
    </span>
  );
}

function Month({
  year,
  month,
  start,
  end,
  today,
  days,
  selected,
  onSelect,
}: MonthProps) {
  // Monday-first grid, padded to whole weeks so it stays a clean rectangle.
  const leading = (new Date(year, month, 1).getDay() + 6) % 7;
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const trailing = (7 - ((leading + daysInMonth) % 7)) % 7;

  return (
    <div className="overflow-hidden rounded-2xl border-l border-t border-border-subtle">
      <div
        aria-hidden="true"
        className="grid grid-cols-7 bg-surface-strong/40"
      >
        {WEEKDAYS.map((day) => (
          <span
            key={day}
            className="border-b border-r border-border-subtle py-2 text-center text-[11px] font-semibold uppercase tracking-wide text-ink-muted"
          >
            <span className="sm:hidden">{day.charAt(0)}</span>
            <span className="hidden sm:inline">{day}</span>
          </span>
        ))}
      </div>
      <ul className="grid grid-cols-7">
        {Array.from({ length: leading }, (_, index) => (
          <li
            key={`lead-${index}`}
            aria-hidden="true"
            className={`${CELL_BASE} bg-surface/20`}
          />
        ))}
        {Array.from({ length: daysInMonth }, (_, index) => {
          const day = index + 1;
          const key = toKey(year, month, day);
          const inRange = key >= start && key <= end;
          const isStart = key === start;
          const isEnd = key === end;
          const isToday = key === today;
          const data = days[key] ?? EMPTY_DAY;
          const count = itemCount(data);

          const number = (
            <span
              className={`grid size-7 place-items-center rounded-full text-sm font-semibold ${
                isToday
                  ? "bg-ink text-app-canvas"
                  : inRange
                    ? "text-ink"
                    : "text-ink-muted/60"
              }`}
            >
              {day}
            </span>
          );

          if (!inRange) {
            return (
              <li
                key={key}
                aria-label={key}
                className={`${CELL_BASE} bg-surface/20`}
              >
                {number}
              </li>
            );
          }

          return (
            <li key={key}>
              <button
                type="button"
                aria-label={`${key}${isStart ? ", start" : isEnd ? ", end" : ""}${count ? `, ${count} items` : ""}`}
                aria-haspopup="dialog"
                aria-pressed={selected === key}
                onClick={(event) => onSelect(key, event.currentTarget)}
                className={`${CELL_BASE} h-full w-full cursor-pointer bg-surface-raised/60 transition-colors hover:bg-surface-strong/70 focus-visible:z-10 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand ${
                  selected === key
                    ? "z-10 outline-2 -outline-offset-2 outline-brand"
                    : ""
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`absolute inset-x-0 top-0 h-1 ${
                    isStart || isEnd ? "bg-brand" : "bg-brand/40"
                  }`}
                />
                <span className="flex items-start justify-between gap-1">
                  {number}
                  {(isStart || isEnd) && (
                    <span
                      aria-hidden="true"
                      className="hidden rounded-full bg-brand px-2 py-0.5 text-[11px] font-bold text-brand-foreground sm:inline"
                    >
                      {isStart ? "Start" : "End"}
                    </span>
                  )}
                </span>
                {count > 0 && (
                  <span
                    aria-hidden="true"
                    className="flex flex-wrap gap-1"
                  >
                    <span className="hidden flex-wrap gap-1 sm:flex">
                      <Chip
                        icon={Video}
                        count={data.shorts.length}
                        label="shorts"
                      />
                      <Chip
                        icon={StickyNote}
                        count={data.notes.length}
                        label="notes"
                      />
                      <Chip
                        icon={SquareCheck}
                        count={data.tasks.length}
                        label="tasks"
                      />
                    </span>
                    <span className="flex gap-1 sm:hidden">
                      {data.shorts.length > 0 && (
                        <span className="size-2 rounded-full bg-brand" />
                      )}
                      {data.notes.length > 0 && (
                        <span className="size-2 rounded-full bg-info" />
                      )}
                      {data.tasks.length > 0 && (
                        <span className="size-2 rounded-full bg-success" />
                      )}
                    </span>
                  </span>
                )}
              </button>
            </li>
          );
        })}
        {Array.from({ length: trailing }, (_, index) => (
          <li
            key={`trail-${index}`}
            aria-hidden="true"
            className={`${CELL_BASE} bg-surface/20`}
          />
        ))}
      </ul>
    </div>
  );
}

type DayMenuProps = {
  dateKey: string;
  data: DayData;
  isSaving: boolean;
  readOnly: boolean;
  error: string | null;
  onAddNote: (text: string) => Promise<boolean>;
  onAddTask: (text: string) => Promise<boolean>;
  onToggleTask: (task: CampaignDayItemPublic) => Promise<boolean>;
  onDeleteItem: (itemId: string) => Promise<boolean>;
  onUploadShorts: (files: File[]) => Promise<boolean>;
  onDeleteShort: (shortId: string) => Promise<boolean>;
  onClose: () => void;
};

/** Four buttons (Shorts, Notes, Tasks, Close) and the saved list behind each one. */
function DayMenu({
  dateKey,
  data,
  isSaving,
  readOnly,
  error,
  onAddNote,
  onAddTask,
  onToggleTask,
  onDeleteItem,
  onUploadShorts,
  onDeleteShort,
  onClose,
}: DayMenuProps) {
  const [section, setSection] = useState<Section>("shorts");
  const [draft, setDraft] = useState("");
  const fileInputId = useId();

  const addText = async () => {
    const text = draft.trim();
    if (!text || isSaving) return;
    const saved =
      section === "notes" ? await onAddNote(text) : await onAddTask(text);
    if (saved) setDraft("");
  };

  const counts: Record<Section, number> = {
    shorts: data.shorts.length,
    notes: data.notes.length,
    tasks: data.tasks.length,
  };

  const removeButton =
    "shrink-0 rounded-full p-1 text-ink-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:opacity-50";

  return (
    <div className="flex w-80 max-w-full flex-col gap-3 p-4">
      <p className="text-sm font-semibold text-ink">
        {formatLongDate(dateKey)}
      </p>

      <div
        role="group"
        aria-label="Day actions"
        className="grid grid-cols-4 gap-1.5"
      >
        {SECTIONS.map((item) => (
          <Button
            key={item.id}
            variant={section === item.id ? "primary" : "secondary"}
            aria-pressed={section === item.id}
            className="min-h-10 px-2 text-xs"
            onClick={() => {
              setSection(item.id);
              setDraft("");
            }}
          >
            {item.label}
            {counts[item.id] > 0 && ` (${counts[item.id]})`}
          </Button>
        ))}
        <Button
          variant="ghost"
          className="min-h-10 px-2 text-xs"
          onClick={onClose}
        >
          Close
        </Button>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger"
        >
          {error}
        </p>
      )}

      {section === "shorts" && (
        <div className="space-y-3">
          {data.shorts.length === 0 ? (
            <p className="text-sm text-ink-muted">No shorts for this day yet.</p>
          ) : (
            <ul className="max-h-48 space-y-2 overflow-y-auto">
              {data.shorts.map((short) => (
                <li
                  key={short.id}
                  className={
                    "source_short_id" in short
                      ? "flex flex-col gap-2 rounded-lg border border-border-subtle p-2 text-sm text-ink-secondary"
                      : "flex items-center justify-between gap-2 text-sm text-ink-secondary"
                  }
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <Video
                      size={16}
                      aria-hidden="true"
                      className="shrink-0 text-ink-muted"
                    />
                    <span className="truncate">
                      {"source_short_id" in short
                        ? short.localized_name || short.source_name
                        : short.name}
                    </span>
                    {"source_short_id" in short ? (
                      <span className="shrink-0 text-xs capitalize text-ink-muted">
                        {short.status}
                      </span>
                    ) : (
                      <span className="shrink-0 text-xs text-ink-muted">
                        {formatSize(short.size)} · {short.processing_status}
                      </span>
                    )}
                    {!readOnly && !("source_short_id" in short) && (
                      <button
                        type="button"
                        aria-label={`Remove ${short.name}`}
                        disabled={isSaving}
                        className={removeButton}
                        onClick={() => void onDeleteShort(short.id)}
                      >
                        <X
                          size={16}
                          aria-hidden="true"
                        />
                      </button>
                    )}
                  </span>
                  {"source_short_id" in short && short.error_message && (
                    <p className="text-xs text-danger">{short.error_message}</p>
                  )}
                  {"source_short_id" in short &&
                    (short.voiceover_text || short.rationale) && (
                      <details className="rounded-md bg-surface-strong/35 p-2 text-xs">
                        <summary className="cursor-pointer font-semibold text-ink-secondary">
                          Localized script and notes
                        </summary>
                        {short.voiceover_text && (
                          <p className="mt-2 whitespace-pre-wrap leading-5 text-ink">
                            {short.voiceover_text}
                          </p>
                        )}
                        {short.rationale && (
                          <p className="mt-2 whitespace-pre-wrap leading-5 text-ink-muted">
                            {short.rationale}
                          </p>
                        )}
                      </details>
                    )}
                  {"source_short_id" in short && short.video_asset_id && (
                    <ShortVideoPreview assetId={short.video_asset_id} />
                  )}
                  {!("source_short_id" in short) && (
                    <ShortVideoPreview assetId={short.asset_id} />
                  )}
                </li>
              ))}
            </ul>
          )}
          {!readOnly && (
            <>
              <label htmlFor={fileInputId} className="sr-only">
                Add short videos to this day
              </label>
              <Input
                id={fileInputId}
                type="file"
                multiple
                accept="video/*"
                disabled={isSaving}
                onChange={(event) => {
                  const picked = Array.from(event.target.files ?? []);
                  event.target.value = "";
                  if (picked.length > 0) {
                    void onUploadShorts(picked);
                  }
                }}
              />
              <p className="text-xs text-ink-muted">
                Video files are uploaded immediately and transcribed in the background.
              </p>
            </>
          )}
        </div>
      )}

      {section === "notes" && (
        <div className="space-y-3">
          {data.notes.length === 0 ? (
            <p className="text-sm text-ink-muted">No notes for this day yet.</p>
          ) : (
            <ul className="max-h-48 space-y-2 overflow-y-auto">
              {data.notes.map((note) => (
                <li
                  key={note.id}
                  className="flex items-start justify-between gap-2 text-sm text-ink-secondary"
                >
                  <span className="min-w-0 whitespace-pre-wrap break-words">
                    {note.text}
                  </span>
                  {!readOnly && (
                    <button
                      type="button"
                      aria-label="Remove note"
                      disabled={isSaving}
                      className={removeButton}
                      onClick={() => void onDeleteItem(note.id)}
                    >
                      <X
                        size={16}
                        aria-hidden="true"
                      />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {!readOnly && (
            <>
              <Textarea
                rows={2}
                aria-label="New note"
                placeholder="Write a note"
                value={draft}
                disabled={isSaving}
                onChange={(event) => setDraft(event.target.value)}
              />
              <Button
                variant="secondary"
                disabled={!draft.trim() || isSaving}
                onClick={() => void addText()}
              >
                <Plus
                  size={16}
                  aria-hidden="true"
                />
                {isSaving ? "Saving…" : "Add note"}
              </Button>
            </>
          )}
        </div>
      )}

      {section === "tasks" && (
        <div className="space-y-3">
          {data.tasks.length === 0 ? (
            <p className="text-sm text-ink-muted">No tasks for this day yet.</p>
          ) : (
            <ul className="max-h-48 space-y-2 overflow-y-auto">
              {data.tasks.map((task) => (
                <li
                  key={task.id}
                  className="flex items-center justify-between gap-2 text-sm text-ink-secondary"
                >
                  <label className="flex min-w-0 items-center gap-2">
                    <input
                      type="checkbox"
                      checked={task.done}
                      disabled={readOnly || isSaving}
                      onChange={() => void onToggleTask(task)}
                    />
                    <span
                      className={`truncate ${task.done ? "line-through opacity-60" : ""}`}
                    >
                      {task.text}
                    </span>
                  </label>
                  {!readOnly && (
                    <button
                      type="button"
                      aria-label={`Remove task ${task.text}`}
                      disabled={isSaving}
                      className={removeButton}
                      onClick={() => void onDeleteItem(task.id)}
                    >
                      <X
                        size={16}
                        aria-hidden="true"
                      />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {!readOnly && (
            <>
              <Input
                aria-label="New task"
                placeholder="Add a task"
                value={draft}
                disabled={isSaving}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    void addText();
                  }
                }}
              />
              <Button
                variant="secondary"
                disabled={!draft.trim() || isSaving}
                onClick={() => void addText()}
              >
                <Plus
                  size={16}
                  aria-hidden="true"
                />
                {isSaving ? "Saving…" : "Add task"}
              </Button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function ShortVideoPreview({ assetId }: { assetId: string }) {
  const assetUrl = useQuery({
    ...assetsGetAssetUrlOptions({ client, path: { asset_id: assetId } }),
    retry: false,
    staleTime: 60_000,
  });

  if (assetUrl.isPending) {
    return <p className="text-xs text-ink-muted">Loading video preview…</p>;
  }
  if (assetUrl.isError || !assetUrl.data) {
    return (
      <p role="status" className="text-xs text-ink-muted">
        Video preview unavailable.
      </p>
    );
  }
  return (
    <video
      controls
      preload="metadata"
      className="aspect-video w-full rounded-lg bg-black"
      src={assetUrl.data.url}
      aria-label="Localized campaign short"
    />
  );
}

type CampaignCalendarProps = {
  campaignId: string;
  name: string;
  startDate: string;
  endDate: string;
  localizedShorts?: CampaignShortGenerationPublic[];
  readOnly?: boolean;
};

function todayKey(): string {
  const now = new Date();
  return toKey(now.getFullYear(), now.getMonth(), now.getDate());
}

/** Planner-style month view of the campaign; click a day for its saved details. */
export function CampaignCalendar({
  campaignId,
  name,
  startDate,
  endDate,
  localizedShorts,
  readOnly = false,
}: CampaignCalendarProps) {
  const popoverId = useId();
  const anchor = useRef<HTMLButtonElement | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [monthIndex, setMonthIndex] = useState(0);
  const [today] = useState(todayKey);
  const [actionError, setActionError] = useState<string | null>(null);

  const dayItems = useCampaignDayItems(campaignId);
  const shorts = useCampaignShorts(campaignId, localizedShorts === undefined);
  const createItem = useCreateCampaignDayItem(campaignId);
  const updateItem = useUpdateCampaignDayItem(campaignId);
  const deleteItem = useDeleteCampaignDayItem(campaignId);
  const createShort = useCreateCampaignShort(campaignId);
  const deleteShort = useDeleteCampaignShort(campaignId);

  const isSaving =
    !readOnly && (createItem.isSaving ||
    updateItem.isSaving ||
    deleteItem.isDeleting ||
    createShort.isUploading ||
    deleteShort.isDeleting);

  const days = useMemo(() => {
    const grouped: DayMap = {};
    const ensure = (key: string) => {
      grouped[key] ??= { shorts: [], notes: [], tasks: [] };
      return grouped[key];
    };
    for (const item of dayItems.data?.data ?? []) {
      const key = item.day;
      if (item.kind === "note") {
        ensure(key).notes.push(item);
      } else {
        ensure(key).tasks.push(item);
      }
    }
    if (localizedShorts) {
      for (const short of localizedShorts) {
        ensure(dayKeyFromShortDate(short.source_date)).shorts.push(short);
      }
    } else {
      for (const short of shorts.data?.data ?? []) {
        ensure(dayKeyFromShortDate(short.date)).shorts.push(short);
      }
    }
    return grouped;
  }, [dayItems.data, localizedShorts, shorts.data]);

  const videoEntries = useMemo(() => {
    const list: {
      id: string;
      title: string;
      dayKey: string;
      assetId: string;
      status?: string;
    }[] = [];
    if (localizedShorts) {
      for (const short of localizedShorts) {
        if (!short.video_asset_id) continue;
        list.push({
          id: short.id,
          title: short.localized_name || short.source_name,
          dayKey: dayKeyFromShortDate(short.source_date),
          assetId: short.video_asset_id,
          status: short.status,
        });
      }
    } else {
      for (const short of shorts.data?.data ?? []) {
        list.push({
          id: short.id,
          title: short.name,
          dayKey: dayKeyFromShortDate(short.date),
          assetId: short.asset_id,
        });
      }
    }
    return list.sort((a, b) => a.dayKey.localeCompare(b.dayKey));
  }, [localizedShorts, shorts.data]);

  const jumpToDay = (dayKey: string) => {
    const { year: targetYear, month: targetMonth } = parseKey(dayKey);
    const idx =
      (targetYear - first.year) * 12 + (targetMonth - first.month);
    if (idx >= 0 && idx < shown) {
      setMonthIndex(idx);
    }
  };

  const runAction = async (action: () => Promise<unknown>): Promise<boolean> => {
    setActionError(null);
    try {
      await action();
      return true;
    } catch (error) {
      setActionError(apiMessage(error));
      return false;
    }
  };

  const addNote = (day: string, text: string) =>
    runAction(() =>
      createItem.createItem({ day, kind: "note", text, done: false }),
    );

  const addTask = (day: string, text: string) =>
    runAction(() =>
      createItem.createItem({ day, kind: "task", text, done: false }),
    );

  const toggleTask = (task: CampaignDayItemPublic) =>
    runAction(() => updateItem.updateItem(task.id, { done: !task.done }));

  const removeItem = (itemId: string) =>
    runAction(() => deleteItem.deleteItem(itemId));

  const uploadShorts = (day: string, picked: File[]) => {
    const files = picked.map(withVideoType);
    if (files.some((file) => !file.type.startsWith("video/"))) {
      setActionError("Only video files can be saved as shorts.");
      return Promise.resolve(false);
    }
    return runAction(async () => {
      for (const file of files) {
        await createShort.createShort(file, day);
      }
    });
  };

  const removeShort = (shortId: string) =>
    runAction(() => deleteShort.deleteShort(shortId));

  const first = parseKey(startDate);
  const last = parseKey(endDate);
  const totalMonths =
    (last.year - first.year) * 12 + (last.month - first.month) + 1;
  const shown = Math.min(totalMonths, MAX_MONTHS);
  const dayCount = countDays(startDate, endDate);

  const absolute = first.month + monthIndex;
  const year = first.year + Math.floor(absolute / 12);
  const month = absolute % 12;
  const monthTitle = new Date(year, month, 1).toLocaleDateString("en-US", {
    month: "long",
    year: "numeric",
  });

  const isLoading = dayItems.isPending || (localizedShorts === undefined && shorts.isPending);
  const loadError = dayItems.error ?? shorts.error;

  const close = () => {
    setSelected(null);
    anchor.current?.focus();
  };

  const navButton =
    "grid size-9 cursor-pointer place-items-center rounded-lg border border-border-subtle text-ink-secondary transition-colors hover:bg-surface-strong/70 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:opacity-40";

  return (
    <section
      aria-labelledby="campaign-calendar-heading"
      className="material-glass space-y-5 rounded-2xl border border-border-subtle p-4 sm:p-6"
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <h2
            id="campaign-calendar-heading"
            className="flex items-center gap-2 text-lg font-semibold text-ink"
          >
            <CalendarRange
              size={20}
              aria-hidden="true"
              className="shrink-0 text-brand"
            />
            <span className="truncate">{name}</span>
          </h2>
          <p className="text-sm text-ink-secondary">
            {readOnly
              ? "Localized shorts are shown on the same dates as the source campaign."
              : "Click a day to add shorts, notes or tasks. Changes save immediately."}
          </p>
        </div>
        <p
          role="status"
          className="text-sm text-ink-secondary"
        >
          {dayCount} {dayCount === 1 ? "day" : "days"} · {startDate} → {endDate}
        </p>
      </header>

      <div className="flex items-center justify-between gap-3">
        <h3
          aria-live="polite"
          className="text-xl font-semibold text-ink sm:text-2xl"
        >
          {monthTitle}
        </h3>
        {shown > 1 && (
          <div className="flex items-center gap-2">
            <span className="whitespace-nowrap text-sm text-ink-muted">
              {monthIndex + 1} / {shown}
            </span>
            <button
              type="button"
              aria-label="Previous month"
              disabled={monthIndex === 0}
              onClick={() => setMonthIndex((current) => current - 1)}
              className={navButton}
            >
              <ChevronLeft
                size={18}
                aria-hidden="true"
              />
            </button>
            <button
              type="button"
              aria-label="Next month"
              disabled={monthIndex >= shown - 1}
              onClick={() => setMonthIndex((current) => current + 1)}
              className={navButton}
            >
              <ChevronRight
                size={18}
                aria-hidden="true"
              />
            </button>
          </div>
        )}
      </div>

      {isLoading && (
        <p
          role="status"
          className="rounded-2xl border border-border-subtle p-6 text-sm text-ink-secondary"
        >
          Loading the saved campaign plan…
        </p>
      )}

      {!isLoading && loadError && (
        <p
          role="alert"
          className="rounded-2xl border border-danger/30 bg-danger/10 p-6 text-sm text-danger"
        >
          {apiMessage(loadError)}
        </p>
      )}

      {!isLoading && !loadError && (
        <Month
          key={`${year}-${month}`}
          year={year}
          month={month}
          start={startDate}
          end={endDate}
          today={today}
          days={days}
          selected={selected}
          onSelect={(key, trigger) => {
            anchor.current = trigger;
            setSelected(key);
          }}
        />
      )}

      {totalMonths > shown && (
        <p className="text-sm text-ink-muted">
          Showing the first {shown} months of {totalMonths}.
        </p>
      )}

      {!isLoading && !loadError && videoEntries.length > 0 && (
        <div className="space-y-3 border-t border-border-subtle pt-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Video size={16} aria-hidden="true" className="text-brand" />
            Campaign videos ({videoEntries.length})
          </h3>
          <div className="grid gap-4 sm:grid-cols-2">
            {videoEntries.map((entry) => (
              <div
                key={entry.id}
                className="space-y-2 rounded-xl border border-border-subtle bg-surface-strong/25 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate text-sm font-medium text-ink">
                    {entry.title}
                  </span>
                  <button
                    type="button"
                    onClick={() => jumpToDay(entry.dayKey)}
                    className="shrink-0 cursor-pointer text-xs font-medium text-brand hover:underline focus-visible:outline-2 focus-visible:outline-brand"
                  >
                    {formatLongDate(entry.dayKey)}
                  </button>
                </div>
                <ShortVideoPreview assetId={entry.assetId} />
              </div>
            ))}
          </div>
        </div>
      )}

      <PickerPopover
        id={popoverId}
        label="Day details"
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
        anchor={anchor}
      >
        {selected && (
          <DayMenu
            key={selected}
            dateKey={selected}
            data={days[selected] ?? EMPTY_DAY}
            isSaving={isSaving}
            readOnly={readOnly}
            error={actionError}
            onAddNote={(text) => addNote(selected, text)}
            onAddTask={(text) => addTask(selected, text)}
            onToggleTask={toggleTask}
            onDeleteItem={removeItem}
            onUploadShorts={(files) => uploadShorts(selected, files)}
            onDeleteShort={removeShort}
            onClose={close}
          />
        )}
      </PickerPopover>
    </section>
  );
}
