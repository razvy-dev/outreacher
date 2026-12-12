"use client";

import { useId, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CalendarRange,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  FileText,
  Play,
  Plus,
  SquareCheck,
  StickyNote,
  X,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/components/buttons/button";
import { Input, Textarea } from "@/components/inputs/input";
import { PickerPopover } from "@/components/inputs/picker-popover";
import { client } from "@/lib/api/client";
import { shortsListShortsOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { shortsGetShortUrl } from "@/lib/api/generated/sdk.gen";
import type { ShortPublic } from "@/lib/api/generated/types.gen";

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

type DayTask = { id: number; text: string; done: boolean };
type DayData = { files: File[]; notes: string[]; tasks: DayTask[] };
type DayMap = Record<string, DayData>;
/** Saved shorts of the campaign, by the local day of their `date`. */
type ShortMap = Record<string, ShortPublic[]>;

const NO_SHORTS: ShortPublic[] = [];

/** Local `YYYY-MM-DD` of an ISO date-time, matching the grid's keys. */
export function shortDayKey(iso: string): string {
  const date = new Date(iso);
  return toKey(date.getFullYear(), date.getMonth(), date.getDate());
}

function groupShorts(shorts: ShortPublic[]): ShortMap {
  const map: ShortMap = {};
  for (const short of shorts) {
    const key = shortDayKey(short.date);
    (map[key] ??= []).push(short);
  }
  for (const list of Object.values(map)) {
    list.sort((a, b) => a.name.localeCompare(b.name));
  }
  return map;
}
type Section = "files" | "notes" | "tasks";

const EMPTY_DAY: DayData = { files: [], notes: [], tasks: [] };

const SECTIONS: { id: Section; label: string }[] = [
  { id: "files", label: "Files" },
  { id: "notes", label: "Notes" },
  { id: "tasks", label: "Tasks" },
];

function itemCount(day: DayData | undefined, shorts: number): number {
  const own = day ? day.files.length + day.notes.length + day.tasks.length : 0;
  return own + shorts;
}

type MonthProps = {
  year: number;
  month: number;
  start: string;
  end: string;
  today: string;
  days: DayMap;
  shorts: ShortMap;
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
  shorts,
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
          const shortCount = shorts[key]?.length ?? 0;
          const count = itemCount(days[key], shortCount);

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
                        icon={Clapperboard}
                        count={shortCount}
                        label="shorts"
                      />
                      <Chip
                        icon={FileText}
                        count={data.files.length}
                        label="files"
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
                      {shortCount > 0 && (
                        <span className="size-2 rounded-full bg-ink" />
                      )}
                      {data.files.length > 0 && (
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
  shorts: ShortPublic[];
  onChange: (next: DayData) => void;
  onClose: () => void;
};

/** Four buttons (Files, Notes, Tasks, Close) and the list behind the chosen one. */
function DayMenu({ dateKey, data, shorts, onChange, onClose }: DayMenuProps) {
  const [section, setSection] = useState<Section>("files");
  const [draft, setDraft] = useState("");
  const nextTaskId = useRef(1);
  const fileInputId = useId();

  const addText = () => {
    const text = draft.trim();
    if (!text) return;
    if (section === "notes") {
      onChange({ ...data, notes: [...data.notes, text] });
    } else if (section === "tasks") {
      onChange({
        ...data,
        tasks: [...data.tasks, { id: nextTaskId.current++, text, done: false }],
      });
    }
    setDraft("");
  };

  const counts: Record<Section, number> = {
    files: data.files.length,
    notes: data.notes.length,
    tasks: data.tasks.length,
  };

  const removeButton =
    "shrink-0 rounded-full p-1 text-ink-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-brand";

  return (
    <div className="flex w-80 max-w-full flex-col gap-3 p-4">
      <p className="text-sm font-semibold text-ink">
        {formatLongDate(dateKey)}
      </p>

      {shorts.length > 0 && <DayShorts shorts={shorts} />}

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

      {section === "files" && (
        <div className="space-y-3">
          {data.files.length === 0 ? (
            <p className="text-sm text-ink-muted">No files for this day yet.</p>
          ) : (
            <ul className="max-h-48 space-y-2 overflow-y-auto">
              {data.files.map((file, index) => (
                <li
                  key={`${file.name}-${file.size}-${index}`}
                  className="flex items-center justify-between gap-2 text-sm text-ink-secondary"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <FileText
                      size={16}
                      aria-hidden="true"
                      className="shrink-0 text-ink-muted"
                    />
                    <span className="truncate">{file.name}</span>
                    <span className="shrink-0 text-ink-muted">
                      {formatSize(file.size)}
                    </span>
                  </span>
                  <button
                    type="button"
                    aria-label={`Remove ${file.name}`}
                    className={removeButton}
                    onClick={() =>
                      onChange({
                        ...data,
                        files: data.files.filter((_, i) => i !== index),
                      })
                    }
                  >
                    <X
                      size={16}
                      aria-hidden="true"
                    />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <label
            htmlFor={fileInputId}
            className="sr-only"
          >
            Add files to this day
          </label>
          <Input
            id={fileInputId}
            type="file"
            multiple
            onChange={(event) => {
              const picked = Array.from(event.target.files ?? []);
              event.target.value = "";
              if (picked.length > 0) {
                onChange({ ...data, files: [...data.files, ...picked] });
              }
            }}
          />
        </div>
      )}

      {section === "notes" && (
        <div className="space-y-3">
          {data.notes.length === 0 ? (
            <p className="text-sm text-ink-muted">No notes for this day yet.</p>
          ) : (
            <ul className="max-h-48 space-y-2 overflow-y-auto">
              {data.notes.map((note, index) => (
                <li
                  key={`${note}-${index}`}
                  className="flex items-start justify-between gap-2 text-sm text-ink-secondary"
                >
                  <span className="min-w-0 whitespace-pre-wrap break-words">
                    {note}
                  </span>
                  <button
                    type="button"
                    aria-label="Remove note"
                    className={removeButton}
                    onClick={() =>
                      onChange({
                        ...data,
                        notes: data.notes.filter((_, i) => i !== index),
                      })
                    }
                  >
                    <X
                      size={16}
                      aria-hidden="true"
                    />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Textarea
            rows={2}
            aria-label="New note"
            placeholder="Write a note"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
          <Button
            variant="secondary"
            disabled={!draft.trim()}
            onClick={addText}
          >
            <Plus
              size={16}
              aria-hidden="true"
            />
            Add note
          </Button>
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
                      onChange={(event) =>
                        onChange({
                          ...data,
                          tasks: data.tasks.map((item) =>
                            item.id === task.id
                              ? { ...item, done: event.target.checked }
                              : item,
                          ),
                        })
                      }
                    />
                    <span
                      className={`truncate ${task.done ? "line-through opacity-60" : ""}`}
                    >
                      {task.text}
                    </span>
                  </label>
                  <button
                    type="button"
                    aria-label={`Remove task ${task.text}`}
                    className={removeButton}
                    onClick={() =>
                      onChange({
                        ...data,
                        tasks: data.tasks.filter((item) => item.id !== task.id),
                      })
                    }
                  >
                    <X
                      size={16}
                      aria-hidden="true"
                    />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Input
            aria-label="New task"
            placeholder="Add a task"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                addText();
              }
            }}
          />
          <Button
            variant="secondary"
            disabled={!draft.trim()}
            onClick={addText}
          >
            <Plus
              size={16}
              aria-hidden="true"
            />
            Add task
          </Button>
        </div>
      )}
    </div>
  );
}

/** Saved shorts planned for one day; each plays inline when opened. */
function DayShorts({ shorts }: { shorts: ShortPublic[] }) {
  const [playing, setPlaying] = useState<{ id: string; url: string } | null>(
    null,
  );
  const [loading, setLoading] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  // Signed URLs expire, so ask for one only when the video is opened.
  const play = async (short: ShortPublic) => {
    if (playing?.id === short.id) {
      setPlaying(null);
      return;
    }
    setLoading(short.id);
    setFailed(null);
    const { data } = await shortsGetShortUrl({
      client,
      path: { short_id: short.id },
    });
    setLoading(null);
    if (data?.url) {
      setPlaying({ id: short.id, url: data.url });
    } else {
      setFailed(short.id);
    }
  };

  const label = (short: ShortPublic) => {
    if (loading === short.id) return "Loading…";
    return playing?.id === short.id ? "Hide" : "Play";
  };

  return (
    <div className="space-y-2">
      <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-ink-muted">
        <Clapperboard
          size={14}
          aria-hidden="true"
        />
        Shorts ({shorts.length})
      </p>
      <ul className="space-y-1.5">
        {shorts.map((short) => (
          <li
            key={short.id}
            className="space-y-2 rounded-lg bg-surface-strong/50 px-2.5 py-2 text-sm text-ink-secondary"
          >
            <span className="flex items-center justify-between gap-2">
              <span className="min-w-0 truncate">{short.name}</span>
              <button
                type="button"
                aria-label={`${label(short)} video ${short.name}`}
                aria-expanded={playing?.id === short.id}
                disabled={loading === short.id}
                onClick={() => void play(short)}
                className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-md px-1.5 py-1 text-xs font-medium text-brand hover:bg-surface-strong focus-visible:outline-2 focus-visible:outline-brand disabled:cursor-wait disabled:opacity-60"
              >
                <Play
                  size={12}
                  aria-hidden="true"
                />
                {label(short)}
              </button>
            </span>
            {playing?.id === short.id && (
              <video
                src={playing.url}
                controls
                autoPlay
                playsInline
                className="aspect-[9/16] max-h-64 w-full rounded-md bg-black object-contain"
              />
            )}
          </li>
        ))}
      </ul>
      {failed && (
        <p
          role="alert"
          className="text-xs text-danger"
        >
          The video could not be loaded. Try again.
        </p>
      )}
    </div>
  );
}

type CampaignCalendarProps = {
  name: string;
  startDate: string;
  endDate: string;
  /** Saved campaign whose shorts are drawn on their days. */
  campaignId?: string;
};

function todayKey(): string {
  const now = new Date();
  return toKey(now.getFullYear(), now.getMonth(), now.getDate());
}

/** Planner-style month view of the campaign; click a day for its details. */
export function CampaignCalendar({
  name,
  startDate,
  endDate,
  campaignId,
}: CampaignCalendarProps) {
  const popoverId = useId();
  const anchor = useRef<HTMLButtonElement | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [days, setDays] = useState<DayMap>({});
  const [monthIndex, setMonthIndex] = useState(0);
  const [today] = useState(todayKey);
  const shortsQuery = useQuery({
    ...shortsListShortsOptions({
      client,
      query: { campaign_id: campaignId ?? null },
    }),
    enabled: Boolean(campaignId),
    select: (response) => groupShorts(response.data),
  });
  const shorts = shortsQuery.data ?? {};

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
            Click a day to add files, notes or tasks.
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

      <Month
        key={`${year}-${month}`}
        year={year}
        month={month}
        start={startDate}
        end={endDate}
        today={today}
        days={days}
        shorts={shorts}
        selected={selected}
        onSelect={(key, trigger) => {
          anchor.current = trigger;
          setSelected(key);
        }}
      />

      {totalMonths > shown && (
        <p className="text-sm text-ink-muted">
          Showing the first {shown} months of {totalMonths}.
        </p>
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
            shorts={shorts[selected] ?? NO_SHORTS}
            onChange={(next) =>
              setDays((current) => ({ ...current, [selected]: next }))
            }
            onClose={close}
          />
        )}
      </PickerPopover>
    </section>
  );
}
