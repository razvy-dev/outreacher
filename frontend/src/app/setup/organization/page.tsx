"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import {
  IndustryMultiSelect,
  type SelectedIndustry,
} from "@/components/inputs/industry-multi-select";

export default function OrganizationSetupPage() {
  const [industries, setIndustries] = useState<SelectedIndustry[]>([]);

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

      <Field
        label="Industries"
        htmlFor="org-industries"
      >
        <IndustryMultiSelect
          id="org-industries"
          name="industries"
          value={industries}
          onChange={setIndustries}
        />
      </Field>

      <Button type="submit">Save organization</Button>
    </form>
  );
}
