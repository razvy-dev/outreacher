type PaletteSwatchProps = {
  color: string;
  label: string;
  role: string;
  value: string;
};

export function PaletteSwatch({
  color,
  label,
  role,
  value,
}: PaletteSwatchProps) {
  return (
    <article className="grid grid-cols-[3.5rem_1fr] items-center gap-4 border-t border-border-subtle py-4 first:border-t-0 sm:grid-cols-[4rem_1fr_auto]">
      <span
        aria-hidden="true"
        className="h-10 rounded-xl border border-border-subtle"
        style={{ background: color }}
      />
      <div>
        <h3 className="text-sm font-semibold text-ink">{label}</h3>
        <p className="mt-0.5 text-xs text-ink-muted">{role}</p>
      </div>
      <code className="col-start-2 font-mono text-[0.6875rem] text-ink-muted sm:col-start-auto">
        {value}
      </code>
    </article>
  );
}
