# Railway Docker cache mount fix

- Contributor: razvan
- Task: Fix Railway backend Dockerfile parser error for uv cache mounts.
- Changed `backend/Dockerfile` to add `id=uv-cache` to both BuildKit cache mounts so Railway accepts the Dockerfile.
- Architectural decisions: none; this is a build-configuration compatibility fix.
- Checks: inspected `git diff` and working-tree status; automated Railway build was not run locally.
- Limitations/follow-up: push the change to GitHub and confirm the Railway backend redeploy succeeds.
