# v3 acceptance run 2026-12-11T15:34 UTC

Backend: azure-ai-search-hybrid; chat: chat; verifier: chat; linked exceptions per question: 4; corpus: 732c169b1a18592aa611827b3b4282d091a546387bff0d75eadca14139f86f87.

| Criterion | Required | Result | Detail |
| --- | --- | --- | --- |
| Preflight: Strict model verification enabled | yes | pass | strict |
| Preflight: Azure backend selected | yes | pass | azure |
| Preflight: Model verification with strict policy | yes | pass | verify=True, policy=strict |
| Preflight: Clean source checkout with recorded commit | yes | pass | {'commit': '3fb3f6654dc6adecdcd1d1fb246e0efe91eec29e', 'dirty': False} |
| Preflight: Deployed web endpoint configured | yes | pass | https://web.example.invalid |
| Preflight: Deployed image matches CLI commit | yes | pass | 3fb3f6654dc6adecdcd1d1fb246e0efe91eec29e |
| Preflight: Web uses Azure Search, model verification and strict policy | yes | pass | azure-ai-search-hybrid |
| Preflight: Web and CLI model deployments match | yes | pass | {'chat': 'chat', 'verifier': 'chat'} |
| Preflight: Web and CLI retrieval settings match | yes | pass | {'search_endpoint': 'https://search.example.invalid', 'search_alias': 'regrag', 'openai_endpoint': 'https://model.example.invalid/', 'embedding': 'embedding', 'embedding_dimensions': 1536, 'top_k': 8, 'semantic_ranker': True, 'min_reranker_score': 1.2} |
| Preflight: Web and CLI exception limits match | yes | pass | 4 |
| Preflight: CLI retriever is Azure Search | yes | pass | azure-ai-search-hybrid |
| Preflight: Web and CLI corpus snapshots match | yes | pass | 732c169b1a18592aa611827b3b4282d091a546387bff0d75eadca14139f86f87 |
| Preflight: AI Act 53(2) linked to 53(1)(a), (b) | yes | pass | exception_to: ['AI_ACT-art-53-par-1-pt-a', 'AI_ACT-art-53-par-1-pt-b', 'GPAI_TRANSPARENCY-page-1-part-1', 'GPAI_TRANSPARENCY-page-2-part-1'] |
| Preflight: GPAI Transparency linked to AI Act 53(2) | yes | pass | exceptions: ['AI_ACT-art-53-par-2'] |
| Preflight: retrieval brings AI Act 53(2) for the 53(1) question | yes | pass | search 8, linked ['AI_ACT-art-53-par-2', 'AI_ACT-art-54-par-6'] |
| No technical errors in any run | yes | pass | {'exceptions-linking-on': 0, 'exceptions-linking-off': 0, 'pilot': 0, 'guidance': 0} |
| exceptions-linking-on: complete case cohort | yes | pass | 8/8 cases |
| exceptions-linking-off: complete case cohort | yes | pass | 8/8 cases |
| pilot: complete case cohort | yes | pass | 10/10 cases |
| guidance: complete case cohort | yes | pass | 12/12 cases |
| Linking on: every expected exception reaches the model | yes | pass | 8/8 |
| Linking on: every expected exception is cited or shown to the reader | yes | pass | 8/8 (cited in the answer: 4/8) |
| Linking on: every answerable exception case has an answer citing its expected source | yes | pass | 8/8 |
| Comparison: linking off (v3 ablation) on the same questions | no | info | retrieved 2/8, cited 1/8, cited or shown 8/8 |
| pilot: citations and abstentions no worse than v2 | yes | pass | cited 8/8 (v2 8/8), abstained 2/2 (v2 2/2) |
| guidance: citations and abstentions no worse than v2 | yes | pass | cited 10/10 (v2 10/10), abstained 2/2 (v2 2/2) |
| Web API answers and returns exception_check | yes | pass | {"status_code": 200, "status": "answered", "exception_check": "complete", "missing": [], "linked_in_evidence": ["AI_ACT-art-53-par-2", "AI_ACT-art-54-par-6"]} |

| Run | Expected source cited | Abstentions | Exceptions retrieved | Cited | Cited or shown | Answers with unstated linked exceptions | Claims shown | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exceptions-linking-on | 8/8 | 0/0 | 8/8 | 4/8 | 8/8 | 4 | 26 | 44210 |
| exceptions-linking-off | 8/8 | 0/0 | 2/8 | 1/8 | 8/8 | 7 | 25 | 32573 |
| pilot | 8/8 | 2/2 | 2/2 | 1/2 | 2/2 | 3 | 28 | 52858 |
| guidance | 10/10 | 2/2 | 1/1 | 0/1 | 1/1 | 1 | 37 | 86482 |

Reports with every claim, its quotation and a manual-review column:

- exceptions-linking-on: eval-20261211T154420Z.json, eval-20261211T154420Z.md
- exceptions-linking-off: eval-20261211T154455Z.json, eval-20261211T154455Z.md
- pilot: eval-20261211T154627Z.json, eval-20261211T154627Z.md
- guidance: eval-20261211T154917Z.json, eval-20261211T154917Z.md

Model labels are not a fidelity review: fill in the manual column before quoting results.
