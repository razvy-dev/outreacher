"use client";

import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { CustomSelect } from "@/components/inputs/custom-select";
import { DateInput } from "@/components/inputs/date-input";
import { DateTimeInput } from "@/components/inputs/date-time-input";
import { Field, Group } from "@/components/inputs/field";
import { Input, Textarea } from "@/components/inputs/input";
import { MonthInput } from "@/components/inputs/month-input";
import { TimeInput } from "@/components/inputs/time-input";

const textInputs = [
  ["text", "Text", "Spring outreach"],
  ["email", "Email", "alex@company.com"],
  ["password", "Password", "Enter a password"],
  ["search", "Search", "Search contacts…"],
  ["tel", "Telephone", "+40 712 345 678"],
  ["url", "URL", "https://company.com"],
  ["number", "Number", "50"],
] as const;

export function InputSpecimens() {
  const [message, setMessage] = useState("");
  const { register, handleSubmit, reset, control } = useForm({
    defaultValues: {
      volume: 60,
      color: "#ed913f",
      actionName: "Spring outreach",
      source: "ui-showcase",
      followUp: "",
      status: "draft",
    },
  });
  const volume = useWatch({ control, name: "volume" });
  const color = useWatch({ control, name: "color" });
  return (
    <section
      aria-labelledby="inputs-heading"
      className="material-glass-featured mt-6 rounded-2xl p-5 sm:p-8 lg:p-10"
    >
      <div className="mb-8 max-w-2xl">
        <h2
          id="inputs-heading"
          className="text-2xl font-semibold tracking-[-0.025em] text-ink"
        >
          Inputs
        </h2>
        <p className="mt-3 text-sm leading-6 text-ink-secondary">
          Native inputs, with a shared visual language. Warm surfaces, clear
          focus, and campaign orange for selection. Try the controls below.
        </p>
      </div>
      <div className="space-y-8">
        <Group title="Text and numbers">
          {textInputs.map(([type, label, placeholder]) => (
            <Field key={type} label={label} htmlFor={`input-${type}`}>
              <Input
                id={`input-${type}`}
                type={type}
                placeholder={placeholder}
                autoComplete={type === "password" ? "new-password" : "off"}
              />
            </Field>
          ))}
          <Field label="Textarea" htmlFor="input-notes">
            <Textarea
              id="input-notes"
              rows={3}
              placeholder="Add context for your next conversation…"
            />
          </Field>
          <Field label="Suggestions · datalist" htmlFor="input-suggestions">
            <Input
              id="input-suggestions"
              list="input-teams"
              placeholder="Choose or type a team"
            />
            <datalist id="input-teams">
              <option value="Sales" />
              <option value="Partnerships" />
              <option value="Customer success" />
            </datalist>
          </Field>
        </Group>
        <Group title="Calendar and time">
          <DateInput />
          <TimeInput />
          <DateTimeInput />
          <MonthInput />
          <p className="self-center text-sm leading-6 text-ink-muted">
            Native date and time fields support typing and form validation. Date
            fields also include a custom calendar.
          </p>
        </Group>
        <Group title="Selection">
          <Field label="Select" htmlFor="input-select">
            <CustomSelect
              id="input-select"
              options={["Draft campaign", "Active campaign", "Paused campaign"]}
              defaultValue="Draft campaign"
            />
          </Field>
          <Field label="Multiple select" htmlFor="input-multiple">
            <CustomSelect
              id="input-multiple"
              multiple
              options={["Email", "Phone", "Social"]}
              defaultValue={["Email"]}
            />
            <p className="text-xs leading-5 text-ink-muted">
              Open to toggle multiple channels.
            </p>
          </Field>
          <fieldset className="space-y-3">
            <legend className="mb-3 text-sm font-medium text-ink-secondary">
              Checkboxes
            </legend>
            <label className="flex items-center gap-3 text-sm">
              <Input type="checkbox" defaultChecked /> Email notifications
            </label>
            <label className="flex items-center gap-3 text-sm">
              <Input type="checkbox" /> Weekly digest
            </label>
            <label className="flex items-center gap-3 text-sm text-ink-muted">
              <Input type="checkbox" disabled /> Unavailable option
            </label>
          </fieldset>
          <fieldset className="space-y-3">
            <legend className="mb-3 text-sm font-medium text-ink-secondary">
              Radio group
            </legend>
            {["Immediately", "Schedule for later"].map((label, index) => (
              <label key={label} className="flex items-center gap-3 text-sm">
                <Input
                  type="radio"
                  name="input-delivery"
                  value={index}
                  defaultChecked={index === 0}
                />
                {label}
              </label>
            ))}
          </fieldset>
          <Field label={`Range · ${volume}%`} htmlFor="input-range">
            <Input
              id="input-range"
              type="range"
              min={0}
              max={100}
              {...register("volume")}
            />
            <div className="flex justify-between text-xs text-ink-muted">
              <span>0%</span>
              <span>100%</span>
            </div>
          </Field>
          <Field label="Color" htmlFor="input-color">
            <div className="flex items-center gap-3">
              <Input id="input-color" type="color" {...register("color")} />
              <output
                htmlFor="input-color"
                className="font-mono text-xs text-ink-secondary"
              >
                {color}
              </output>
            </div>
          </Field>
        </Group>
        <Group title="Files and field states">
          <Field label="File upload" htmlFor="input-file">
            <Input id="input-file" type="file" multiple />
            <p className="text-xs text-ink-muted">
              Choose one or more files. Demo only; nothing is uploaded.
            </p>
          </Field>
          <Field label="Disabled" htmlFor="input-disabled">
            <Input id="input-disabled" disabled defaultValue="Unavailable" />
          </Field>
          <Field label="Read-only" htmlFor="input-readonly">
            <Input id="input-readonly" readOnly defaultValue="CAM-2026-1206" />
          </Field>
          <Field label="Error" htmlFor="input-error">
            <Input
              id="input-error"
              type="email"
              defaultValue="alex@"
              aria-invalid="true"
              aria-describedby="input-error-help"
            />
            <p id="input-error-help" className="text-xs text-danger">
              Enter a complete email, such as alex@company.com.
            </p>
          </Field>
          <Field label="Required" htmlFor="input-required">
            <Input id="input-required" required placeholder="Campaign name" />
          </Field>
        </Group>
        <div className="border-t border-border-subtle pt-7">
          <h3 className="mb-5 text-lg font-semibold text-ink">
            Actions and hidden values
          </h3>
          <form
            onSubmit={handleSubmit((values) =>
              setMessage(
                `Demo: ${values.status}, follow-up ${values.followUp || "not scheduled"}. No data was sent.`,
              ),
            )}
            onReset={() => {
              reset();
              setMessage("Demo restored to its default values.");
            }}
            className="space-y-5"
          >
            <div className="max-w-sm">
              <Field label="Demo campaign" htmlFor="input-action-name">
                <Input
                  id="input-action-name"
                  {...register("actionName")}
                  required
                />
              </Field>
            </div>
            <div className="grid max-w-2xl gap-5 sm:grid-cols-2">
              <DateInput label="Follow-up date" {...register("followUp")} />
              <Field label="Campaign status" htmlFor="demo-status">
                <Controller
                  control={control}
                  name="status"
                  render={({ field }) => (
                    <CustomSelect
                      {...field}
                      id="demo-status"
                      options={[
                        { value: "draft", label: "Draft" },
                        { value: "active", label: "Active" },
                        {
                          value: "archived",
                          label: "Archived",
                          disabled: true,
                        },
                      ]}
                    />
                  )}
                />
              </Field>
            </div>
            <Input type="hidden" {...register("source")} />
            <div className="flex flex-wrap items-center gap-3">
              <Input type="submit" value="Submit demo" />
              <Input type="reset" value="Reset demo" />
              <Input
                type="button"
                value="Preview action"
                onClick={() => setMessage("Preview action clicked.")}
              />
              <Input
                type="image"
                src="/ui-submit.svg"
                alt="Submit demo with image"
                width={44}
                height={44}
              />
            </div>
            <p className="text-xs leading-5 text-ink-muted">
              Image inputs submit the form. Hidden inputs carry values without a
              visible control.
            </p>
            <p role="status" className="min-h-5 text-sm text-success">
              {message}
            </p>
          </form>
        </div>
      </div>
    </section>
  );
}
