"""Bonus feature: source creator role, local analog creators and outreach drafts.

For one campaign workflow run and its target country the feature
(1) proposes the role of the creator named in the source campaign and asks the
user to confirm or correct it, (2) only then searches comparable creators in the
target country in three categories, keeping only candidates with a business
email found verbatim on a public page, and (3) prepares outreach drafts for
human review. Nothing is ever sent.

There is deliberately no ``models.py``: results persist in existing
``campaign_workflow_artifact`` rows (node ids CA01 source role, CA02 candidates
with signals and evidence, CA03 outreach drafts), job state in
``campaign_workflow_attempt`` and the role confirmation in
``campaign_workflow_approval`` (gate ``creator_role``). No migration is needed.
"""
