---
name: update-spec
description: Update spec documentation in local files and sync to Notion. Use when architecture or design decisions change and documentation needs updating.
---

# Update Spec Documentation

Syncs local spec files with Notion documentation when architecture or design changes.

## Workflow

1. **Identify the spec**: User will specify which spec/feature area is changing
2. **Read local spec files**: Usually in `.adam/{feature-name}/` or similar
3. **Get the changes**: User describes what changed or you infer from recent code changes
4. **Update local files**: Modify the relevant markdown spec files
5. **Sync to Notion**: Fetch the corresponding Notion page(s) and update to match

## Finding Notion Pages

- Check local spec files for Notion URLs (often in an appendix or header)
- Search Notion for the feature name if URL not found
- Parent pages often link to sub-pages for phases/details

## Best Practices

- Keep local files as source of truth, Notion as readable copy
- Update both in the same pass to avoid drift
- Focus on architecture sections, code examples, and status updates
