# Experiments log

One change at a time. Record what changed, why, and the before/after numbers. Dev split for tuning,
held-out test split only for final numbers. Only write numbers that a script actually produced.

## E0. Baseline: rules backend (no LLM)

- **Date:** 2026-12-19 · **Setup:** `LLM_BACKEND=rules`, `EMBED_BACKEND=hash`, hybrid retrieval, starter set.
- **Why:** a deterministic keyword baseline any model has to beat.
- **Result (gap = missing or partially met):**

| Split | Precision | Recall | F1 | 3-class accuracy |
|---|---|---|---|---|
| dev (10 docs) | 0.568 | 0.882 | 0.691 | 0.772 |
| test (6 docs, held out) | 0.560 | 0.913 | 0.694 | 0.766 |

- **Reading the misses (dev, `..._dev__misses.csv`):** 60 misses, mostly false positives: the document says the
  right thing in words the patterns don't cover. Most frequent: P6-R2 (8), P1-R3, P1-R4 and P5-R1 (5 each),
  e.g. "Every vendor signs a data processing agreement" is not matched for P1-R3. False negatives are keyword
  collisions: the breach paragraph mentions the Privacy Commissioner, so P10-R2 looks met when the complaint
  sentence was removed. This is the gap a language model should close.

## E1. Retrieval: vector only vs hybrid (vector + BM25)

- **Date:** 2026-12-19 · **Script:** `python eval/retrieval_eval.py --split dev` · **Embedder:** hash-512 (offline).
- **Why:** if the right document passage isn't retrieved, the model can't quote it.
- **Metric:** document recall@k, the share of 260 (document, requirement) pairs with known evidence where a
  top-k section contains it. Law hit@k: a top-k law chunk contains a clause named in `source_section`.

| Mode | Doc recall@1 | @3 | @5 | Law hit@1 | @3 |
|---|---|---|---|---|---|
| vector | 0.635 | 0.846 | 0.904 | 0.844 | 0.938 |
| hybrid | 0.727 | 0.881 | 0.938 | 0.844 | 0.938 |

- **Decision:** keep hybrid as the default (`RETRIEVAL_MODE=hybrid`) and `TOP_K_DOC=4`.
- **Next:** repeat with the Granite embedding model (`EMBED_BACKEND=sentence_transformers`).

## E2. (to run) IBM Granite, prompt v1 vs v2 vs v3

```
LLM_BACKEND=ollama LLM_MODEL=granite3.3:8b python eval/run_eval.py --split dev --prompt checker_v1 --no-summary
LLM_BACKEND=ollama LLM_MODEL=granite3.3:8b python eval/run_eval.py --split dev --prompt checker_v2 --no-summary
LLM_BACKEND=ollama LLM_MODEL=granite3.3:8b python eval/run_eval.py --split dev --prompt checker_v3 --no-summary
```

`eval/charts/runs_compared_dev.png` is drawn automatically once two or more runs exist.
v1 is a bare prompt; v2 adds decision rules and quoting rules; v3 adds two few-shot examples.

| Run | Precision | Recall | F1 | Quotes verified |
|---|---|---|---|---|
| | | | | |

## Ideas queue

- More retrieved document passages (`TOP_K_DOC=6`).
- Granite embeddings vs hash embeddings for retrieval (E1 rerun).
- Send whole short documents instead of retrieved passages (documents under ~3,000 words).
- Use reviewer rejections from `review_feedback` as extra labeled examples.
