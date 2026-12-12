"use client";

import type { FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";

export default function OrganizationSetupPage() {
  // Placeholder: the form intentionally submits nowhere yet.
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="space-y-5"
    >
      <Field
        label="Organization name"
        htmlFor="org-name"
      >
        <Input
          id="org-name"
          name="name"
          placeholder="Acme Inc."
        />
      </Field>

      <Field
        label="Website"
        htmlFor="org-website"
      >
        <Input
          id="org-website"
          name="website"
          type="url"
          placeholder="https://acme.com"
        />
      </Field>

      <Button type="submit">Save organization</Button>
    </form>
  );
}
