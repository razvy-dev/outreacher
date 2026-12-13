# Research prompt scraping scope

- Contributor: razvan.
- Task: direct user request to broaden Prompt 3; documentation only.
- Changed `docs/plans/razvan/campaign-input-gap-agent-prompts.md` to explicitly authorize HTTP/HTML, public JSON, browser-rendered, paginated, document and multimedia extraction, plus authorized authenticated scraping.
- Retained access controls, evidence provenance, bounded execution, credential protection and source validation. No scraping provider or architecture was selected or implemented.
- Validation: inspected the edited prompt and ran `git diff --check`; no runtime checks apply to this prose change.
- Handoff: the Prompt 3 implementation agent selects source-appropriate methods within existing contributor/contract ownership.
