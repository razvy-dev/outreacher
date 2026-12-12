"use client";

import type { FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input, Select, Textarea } from "@/components/inputs/input";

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

      <Field
        label="Industry"
        htmlFor="org-industry"
      >
        <Select
          id="org-industry"
          name="industry"
          defaultValue=""
        >
          <option value="">Select an industry</option>
          <option value="software">Software</option>
          <option value="services">Professional services</option>
          <option value="ecommerce">E-commerce</option>
          <option value="other">Other</option>
        </Select>
      </Field>

      <Field
        label="What do you sell?"
        htmlFor="org-product"
      >
        <Textarea
          id="org-product"
          name="product"
          rows={4}
          placeholder="Describe your product or service"
        />
      </Field>

      <Field
        label="Ideal customer"
        htmlFor="org-icp"
      >
        <Textarea
          id="org-icp"
          name="icp"
          rows={4}
          placeholder="Who are you trying to reach?"
        />
      </Field>

      <Button type="submit">Save organization</Button>
    </form>
  );
}
