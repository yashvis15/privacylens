# Labeling rules

Every document gets one label per requirement in `data/requirements.json`: `met`, `partially_met` or `missing`.
Labels go in `eval/labels.csv` (`doc_id, requirement_id, label, note`). Read the whole document before labeling.

## General rules

- **met**: a reader can find a specific statement that fully does what the requirement says.
- **partially_met**: the topic is mentioned, but a key detail the requirement asks for is absent or vague.
- **missing**: nothing in the document addresses the requirement.
- Judge the document's words, not what the organization probably does.
- A statement elsewhere that only mentions a keyword (for example "Privacy Commissioner" in a breach paragraph)
  does not satisfy a different requirement (P10-R2 is about complaining to the Commissioner).
- When unsure between two labels, pick the lower one and write why in `note`.

## Requirement-specific rules

| Requirement | met | partially_met |
|---|---|---|
| P1-R1 accountable person | A named person or role (Privacy Officer, DPO) is accountable | Only "our team" or a general contact handles privacy |
| P1-R2 contact details | Email, phone or address for that person or role | Only a generic "contact us" |
| P1-R3 service providers | Says providers are bound by contract or equivalent protection | Mentions providers with no protection |
| P1-R4 outside Canada | Says where data goes **and** that foreign laws/authorities may access it | Only says data is stored outside Canada |
| P2-R1 purposes | Lists specific purposes | "To improve our services" or similar only |
| P2-R2 at or before collection | Says purposes are given at or before collection | — |
| P3-R1 how consent is obtained | Describes express and/or implied consent or how it is given | "By using the site you agree" only |
| P3-R2 withdrawing consent | How to withdraw **and** what happens if you do | Only unsubscribing from marketing |
| P4-R1 types collected | Lists specific data types | "Information you provide" only |
| P4-R3 cookies | Mentions cookies/tracking **and** how to control them | Mentions cookies only |
| P5-R2 retention | A period ("24 months") or clear criteria ("deleted 30 days after closing the account") | "As long as necessary" |
| P7-R1 safeguards | Names specific measures (encryption, access controls, locked rooms) | "We take security seriously" |
| P9-R1 access | How to request access to your information | Says you can see records, no process |
| P9-R2 response time and cost | A time limit or the cost | "We respond promptly" |
| P10-R3 investigation | Says complaints are investigated | Says complaints get a reply only |

## Splits

`eval/splits.json` holds a dev set (used while tuning prompts) and a held-out test set (about a third of the
documents). Do not open held-out documents or their errors while changing prompts or retrieval. Report final
numbers on the test split only.

## Starter set

The 16 `synth-*` documents are built by `eval/build_testset.py` from labeled paragraphs in `testset_source.py`,
by deleting sections or swapping in vaguer wording. Their labels follow from how they were built, which makes
them good for checking the harness. They are not real-world policies.

## Adding real policies (to do)

1. Save the public policy as `eval/docs/real-<org>.txt` (or .pdf/.docx) and its URL in `eval/SOURCES.md`.
2. Label all 32 requirements by hand using these rules, adding rows to `labels.csv` with `note` explaining hard calls.
3. Add the doc id to `dev` or `test` in `splits.json` (keep about a third in `test`).
