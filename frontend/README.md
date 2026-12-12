# Outreacher frontend

Run `npm install` and `npm run dev` from this directory. The FastAPI backend defaults to `http://127.0.0.1:8000`; set `API_URL` to change it. Browser requests use the same-origin `/api/v1` rewrite and cookie credentials.

## Architecture

- `src/app`: routes and layouts. Each `page.tsx` owns its validation schema, React Hook Form state, `onSubmit`, request payload mapping, error messages, navigation, and rendered UI.
- `src/hooks`: API query and mutation wrappers. Hooks use generated options with the configured client, and own cache updates. They do not navigate or render UI.
- `src/components`: all reusable React components, grouped by purpose (`inputs`, `buttons`, `auth`, `providers`). `showcase` contains examples used by `/ui`.
- `src/lib/api`: configured client, error normalization, and generated SDK/types/Zod schemas/query options. Call APIs through hooks; do not import the generated default client in pages or components.

`QueryProvider` handles unexpected API 401s directly. Auth forms opt out so invalid credentials render inline. The `(protected)` layout uses `RequireAuth` to check the current session, hide protected content until verified, redirect on 401, and offer retry for other failures. This is a UI gate; FastAPI must authorize every request. `/dashboard` is currently a minimal signed-in account page.

Login and logout clear cached data. Navigation remains in their pages. The configured API client installs error normalization when created, independently of providers or import order. Generated options always receive it explicitly.

## Components

Native controls (`Input`, `Textarea`, `Select`, `DateInput`, `TimeInput`, `DateTimeInput`, `MonthInput`) accept native input/select props, including `name`, `ref`, `value`, `defaultValue`, `onChange`, `onBlur`, `required`, `disabled`, and applicable `min`/`max`/`step` constraints. Date/time values use native ISO formats (`YYYY-MM-DD`, `HH:mm`, `YYYY-MM-DDTHH:mm`, `YYYY-MM`). Date wrappers generate unique IDs; supply `id` to override and `label=""` when composing your own field.

```tsx
<DateInput label="Follow up" {...register("followUp")} />
<TimeInput label="Send at" value={time} onChange={(event) => setTime(event.target.value)} />
```

`CustomSelect` accepts string options or `{ value, label, disabled }` objects. Single selection uses a string; `multiple` uses `string[]`. Use `value`/`onChange` for controlled forms or `defaultValue` for local state. A named native select participates in `FormData`, required validation, and native form reset. Its forwarded ref focuses the visible trigger. Use React Hook Form's `Controller` because its callback returns a value rather than a native change event:

```tsx
<Controller
  control={control}
  name="status"
  render={({ field }) => (
    <CustomSelect
      {...field}
      aria-label="Status"
      options={[
        { value: "draft", label: "Draft" },
        { value: "active", label: "Active" },
      ]}
    />
  )}
/>
```

`PickerPopover` is controlled through `open`/`onOpenChange`; it positions relative to a button ref, uses the browser top layer, and handles light dismissal and Escape. Keep instances mounted while closed for their exit animation.

## Checks and API generation

- `npm run lint`
- `npx tsc --noEmit`
- `npm run build`
- `npm run api:generate` (backend running), or set `OPENAPI_INPUT` to an exported schema.

Generated files are under `src/lib/api/generated`. Generator configuration points to `src/lib/api/client-config.ts`; keep endpoint-specific logic in hooks rather than editing generated code.
