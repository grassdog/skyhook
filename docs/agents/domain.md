# Domain docs

## Before exploring

This repo uses a single-context layout:

- Read `GLOSSARY.md` at the repo root.
- Read ADRs in `docs/adr/` that concern the area being explored.

If these files are absent, proceed silently. The `/domain-modeling`
skill creates them lazily as terms and decisions are resolved.

## Use the glossary's vocabulary

Use glossary terms when naming domain concepts in issues, proposals,
hypotheses, and tests. Respect any synonyms the glossary excludes.

If a needed concept is missing, reconsider whether the project uses
that concept; record real vocabulary gaps for `/domain-modeling`.

## Surface ADR conflicts

When proposing something that contradicts an existing ADR, identify
the ADR and explain why its decision should be reconsidered.
