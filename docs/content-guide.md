# Content guide

Rules for documents in `knowledge/`.

## Required frontmatter

| Field | Values | Notes |
|---|---|---|
| `doc_id` | `^[a-z0-9][a-z0-9._-]*$` | Unique, stable, never reused |
| `title` | string | Human readable |
| `doc_type` | `professional_experience`, `project`, `architecture`, `technology`, `evaluation`, `education`, `repository`, `narrative`, `source_document`, `reference` | `reference` is the default for sidecar-described files with no better classification |
| `evidence_grade` | `production`, `prototype`, `experiment`, `coursework`, `personal`, `reference` | Separates shipped work from experiments and coursework |
| `claim_status` | `verified`, `user_provided`, `needs_evidence` | See below |
| `visibility` | `public`, `private` | Private documents are filtered at query time |
| `version` | string | Bump when content changes materially |
| `updated_at` | `YYYY-MM-DD` | Date of last substantive edit |

Optional: `period`, `technologies`, `tags`, `related_docs`, `attribution`
(`origin`, `derived_from`, `urls`), `notes`.

## Claim status meanings

- `verified` — supported by a primary artifact held in the corpus (for example the
  paper in `knowledge/sources/`) or by two independent sources.
- `user_provided` — stated by Rusty in the background summary or resume, with no
  artifact in the corpus.
- `needs_evidence` — asserted somewhere, but the corpus cannot support the scope of
  the claim. Answers must not present these as established fact.

Document-level status is the **weakest** status among the document's claims. A stronger
claim inside a weaker document should say so in its own section rather than raising the
document status.

## Splitting documents

Split when the evidence grade changes. A production epic and the experiment that
evaluated it are two documents, not one, so that a retrieval result cannot blur
"shipped" into "tested".

## Non-Markdown documents

TXT, JSON and PDF files have no frontmatter. Provide `<filename>.meta.json` alongside
them with the same fields. Without a sidecar, defaults are `doc_type: reference`,
`evidence_grade: reference`, `claim_status: needs_evidence`, `visibility: private`.

## Exclusions

Never add:

- customer names, customer instance names, ticket identifiers or any customer data;
- internal repository names, internal source code, or internal documentation;
- performance review content, compensation, or personnel details;
- material prepared for other companies' interview processes.

`docs/provenance.md` records what was reviewed and deliberately excluded.

## Adding a document

1. Create the file under the right `knowledge/` subdirectory.
2. Add frontmatter and at least one `##` section.
3. Link related documents by `doc_id` in `related_docs`.
4. Run `validate`, then `ingest`.
