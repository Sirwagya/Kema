# CI

`github-actions-ci.yml` is the GitHub Actions workflow (backend pytest on a pgvector
Postgres, frontend vitest + tsc + build). It lives here because the token used for
automated pushes cannot create files under `.github/workflows/`.

To enable it: copy it to `.github/workflows/ci.yml` and push with a token that has the
`workflow` scope (or add the file through the GitHub web UI).

Dataset-dependent backend tests skip when the PS01 xlsx is not ingested (it is not in
the repo); run the full suite locally after `scripts/ingest_dataset.py`.
