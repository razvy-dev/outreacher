"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import {
  IndustryMultiSelect,
  type SelectedIndustry,
} from "@/components/inputs/industry-multi-select";
import {
  CountryMultiSelect,
  type SelectedCountry,
} from "@/components/inputs/country-multi-select";
import {
  LanguageMultiSelect,
  type SelectedLanguage,
} from "@/components/inputs/language-multi-select";
import { useSaveOrganization } from "@/hooks/use-organization-setup";
import { ApiError } from "@/lib/api/api-error";

/** The API stores one value per field, so a new pick replaces the old one. */
function keepLast<T>(items: T[]): T[] {
  return items.slice(-1);
}

export default function OrganizationSetupPage() {
  const [industries, setIndustries] = useState<SelectedIndustry[]>([]);
  const [countries, setCountries] = useState<SelectedCountry[]>([]);
  const [languages, setLanguages] = useState<SelectedLanguage[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const router = useRouter();
  const { saveOrganization, organization, isSaving, isSaved } =
    useSaveOrganization();

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const formData = new FormData(event.currentTarget);
    const name = String(formData.get("name") ?? "").trim();
    const website = String(formData.get("website") ?? "").trim();

    if (!name) {
      setFormError("Enter the organization name.");
      return;
    }
    if (!website) {
      setFormError("Enter the organization website.");
      return;
    }
    if (industries.length === 0) {
      setFormError("Select an industry.");
      return;
    }
    if (countries.length === 0) {
      setFormError("Select the home country.");
      return;
    }
    if (languages.length === 0) {
      setFormError("Select the primary language.");
      return;
    }

    try {
      const saved = await saveOrganization({
        name,
        website,
        industry_code: industries[0].code,
        home_country_code: countries[0].code,
        primary_language_code: languages[0].code,
      });
      router.push(`/setup/profile/${saved.id}`);
    } catch (error) {
      setFormError(
        error instanceof ApiError
          ? error.message
          : "Unable to save the organization. Try again.",
      );
    }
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
          disabled={isSaved}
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
          disabled={isSaved}
        />
      </Field>

      <Field
        label="Industry"
        htmlFor="org-industries"
      >
        <IndustryMultiSelect
          placeholder="Select an industry"
          id="org-industries"
          name="industries"
          value={industries}
          onChange={(value) => setIndustries(keepLast(value))}
        />
      </Field>

      <Field
        label="Home country"
        htmlFor="org-countries"
      >
        <CountryMultiSelect
          placeholder="Select a country"
          id="org-countries"
          name="countries"
          value={countries}
          onChange={(value) => setCountries(keepLast(value))}
        />
      </Field>

      <Field
        label="Primary language"
        htmlFor="org-languages"
      >
        <LanguageMultiSelect
          placeholder="Select a language"
          id="org-languages"
          name="languages"
          value={languages}
          onChange={(value) => setLanguages(keepLast(value))}
        />
      </Field>

      {formError && (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          {formError}
        </p>
      )}

      {isSaved && organization && (
        <p
          role="status"
          className="text-sm text-success"
        >
          Saved “{organization.name}”. Taking you to the next step…
        </p>
      )}

      <Button
        type="submit"
        disabled={isSaving || isSaved}
      >
        {isSaving ? "Saving…" : isSaved ? "Saved" : "Save organization"}
      </Button>
    </form>
  );
}
