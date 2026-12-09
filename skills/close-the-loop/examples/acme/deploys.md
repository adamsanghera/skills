# deploys (Acme)

- Source: the release API. It records deploys made with the release tool, so a hotfix
  pushed by hand won't show up. If a service looks stale, check its running image tag on
  the cluster dashboard.
- Service names are the release tool's (`billing-api`), not the repo directory names.
