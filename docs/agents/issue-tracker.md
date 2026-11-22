# Issue tracker: GitHub

Issues and specs live in GitHub Issues for `grassdog/skyhook`.
Use the `gh` CLI from this repo.

## Operations

- Verify the target: `gh repo view --json nameWithOwner`.
- Create: `gh issue create --title "..." --body-file <file>`.
  Write multiline bodies to a temporary file with actual newlines.
- Read: `gh issue view <number> --json number,title,body,labels,comments`.
- List: `gh issue list --state open --json number,title,body,labels,comments`.
  Add label and state filters as needed.
- Comment: `gh issue comment <number> --body-file <file>`.
- Label: `gh issue edit <number> --add-label "..."` or `--remove-label "..."`.
  Read `docs/agents/triage-labels.md` for label names.
- Close: post the explanation as a comment, then `gh issue close <number>`.
  Post comments separately even when the issue is already closed.

Before creating the first issue in a session, verify that the target is
`grassdog/skyhook`. If it differs, resolve the target before publishing.

When a skill says "publish to the issue tracker", create a GitHub issue.
When it says "fetch the relevant ticket", read the GitHub issue.

## Relationships and blocking

- Create a sub-issue: `gh issue create --parent <parent> ...`.
- Link an existing child: `gh issue edit <parent> --add-sub-issue <child>`.
- Add a dependency: `gh issue edit <child> --add-blocked-by <blocker>`.
- Count open blockers:
  `gh api repos/grassdog/skyhook/issues/<number> --jq .issue_dependencies_summary.blocked_by`.

If native relationships are unavailable, put `Part of #<parent>` and
`Blocked by: #<number>, #<number>` at the top of the child body.
Also list children in the parent using a task list.
An issue is startable when every blocker is closed.

## Pull requests as a triage surface

**PRs as a request surface: no.**

## Wayfinding operations

For `/wayfinder`:

- Keep the map in one issue labelled `wayfinder:map`, with
  Notes / Decisions-so-far / Fog sections.
- Link tickets as sub-issues of the map. Use `wayfinder:<type>` labels,
  where type is `research`, `prototype`, `grilling`, or `task`.
- Select the first open child in map order with no open blockers or assignee.
- Claim with `gh issue edit <number> --add-assignee @me`.
- Resolve by commenting with the answer, closing the ticket, and adding
  a gist and link to the map's Decisions-so-far.
