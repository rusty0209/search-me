# Provenance and exclusions

## Sources used

| Source | Use |
|---|---|
| Background summary supplied by Rusty (2026-12-16) | Primary statement of experience, projects, stack, education |
| Follow-up background enumeration supplied by Rusty (2026-12-16) | Product association (Now Assist for Search), employment end date, popularity signal field names, rewrite evaluation components, education |
| Resume, November 2026 | Role dates, titles, technologies, project framing |
| Popularity-Aware Reciprocal Rank Fusion paper (2026-10-14) | Method and reported experiment results; included in full under `knowledge/sources/papers/` |
| Master project timeline 2023–2026 | Project scope details where they match the supplied summary |
| Public GitHub metadata for `rusty0209` (inspected 2026-12-16) | Public repository inventory only |

## Deliberately excluded

- **Interview preparation notes.** They mix material prepared for other companies'
  processes with personal disclosures that are not professional evidence.
- **The variational quantum computing paper.** It is authored by a different person and
  does not corroborate the resume's undergraduate research bullet, so it is not evidence
  for anything in this corpus.
- **Raw resume and timeline PDFs.** Their facts are represented in curated documents
  with attribution, which avoids indexing the same content twice at different fidelity.
- **Anything covered by the prohibitions in `docs/content-guide.md`**: customer data,
  internal repositories, internal documentation, personnel or compensation details.

## Known tension recorded in the corpus

The resume states a recall improvement on a popularity-signals epic without defining the
metric, slice or experiment. The paper's experiments report gains for previously viewed
documents alongside losses for zero-view documents and for overall Recall@K. The corpus
keeps both, marks the resume framing `needs_evidence`, and does not reconcile them.

## Source labels used in `attribution.derived_from`

`derived_from` points at provenance labels, not at corpus files. The labels are:

| Label | Refers to |
|---|---|
| `resume.nov-2026` | `Rusty_Parker_Resume_Full_Page_Nov_2026.pdf`, not indexed |
| `timeline.master-2023-2026` | `Master-Project-Timeline-2023-2026.pdf`, not indexed |
| `github.listing.rusty0209` | Public repository listing inspected 2026-12-16, not indexed |
| `source.popularity-rrf-paper` | The indexed paper under `knowledge/sources/papers/` |
| `background.2026-12-16` | Follow-up background enumeration supplied by Rusty, not indexed separately |

## Corpus inventory

Checked in at 25 documents and 128 chunks with the default `CHUNK_MAX_CHARS=1000` /
`CHUNK_MIN_CHARS=200`. Claim mix at that revision: 17 `user_provided`, 6
`needs_evidence`, 2 `verified` (the paper and the public-repository inventory).
Evidence grades: 15 `production`, 3 `personal`, 3 `coursework`, 2 `prototype`,
1 `experiment`, 1 `reference`. Every
document carries an `attribution.origin`; `python -m searchme_kb validate` reports load
errors, duplicate documents and the claim-status tally without touching any store.
