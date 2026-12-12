type TypeSpecimenProps = {
  className: string;
  label: string;
  meta: string;
  sample: string;
};

export function TypeSpecimen({
  className,
  label,
  meta,
  sample,
}: TypeSpecimenProps) {
  return (
    <article className="grid gap-5 border-t border-border-subtle py-8 first:border-t-0 md:grid-cols-[11rem_1fr] md:gap-10">
      <div>
        <p className="text-sm font-semibold text-brand">{label}</p>
        <p className="mt-1 font-mono text-[0.6875rem] uppercase tracking-[0.16em] text-ink-muted">
          {meta}
        </p>
      </div>
      <p className={className}>{sample}</p>
    </article>
  );
}
