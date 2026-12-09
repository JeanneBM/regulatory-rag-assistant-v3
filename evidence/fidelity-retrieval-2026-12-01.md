## RAG retrieval gate

Retriever `local-tfidf` over 12 answerable and 4 control cases.

Metrics use usable evidence after the production prompt-injection guard.

Quarantined excerpts: 0

| Metric | Current |
| --- | --- |
| recall_at_1 | 0.333 |
| recall_at_3 | 0.667 |
| recall_at_5 | 0.667 |
| recall_at_8 | 0.750 |
| mrr | 0.496 |
| control_clean_rate | 0.000 |

Expected source not retrieved: HF01, HF03, HF04
