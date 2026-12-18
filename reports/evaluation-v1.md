# Search Me evaluation report

- Dataset version: `1.0.0`
- Questions: 23
- Primary cutoff: K=5
- Generated: 2026-12-18T18:47:58.915418+00:00

This report is generated from an actual run. It does not use an external LLM, a persistent vector index, or a cross-encoder model unless the environment below says so.

## Measured environment

- `store`: in-memory
- `embedding_provider`: hashing
- `embedding_model`: hashing-256
- `embedding_dim`: 256
- `reranker`: offline-lexical-overlap-v1
- `reranker_kind`: offline lexical reranking proxy
- `answer_mode`: offline deterministic extractive
- `llm`: not configured or called

Dense retrieval uses the embedder named above (the default offline run uses the deterministic hashing embedder, which is lexical rather than semantic). The reranking variant uses the reranker named above. Generation metrics measure a deterministic extractive answerer, not an LLM.

## Summary at primary K

| Variant | Recall | Precision | MRR | NDCG | Hit rate | Answer relevance | Faithfulness | Citation correctness | Citation coverage | Unsupported claim rate | Appropriate abstention | Answer rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| dense | 0.7210 | 0.3913 | 0.8913 | 0.7545 | 1.0000 | 0.3109 | 1.0000 | 0.6944 | 1.0000 | 0.0000 | 0.0000 | 1.0000 |
| bm25 | 0.7899 | 0.4087 | 0.8928 | 0.7667 | 1.0000 | 0.3465 | 1.0000 | 0.6111 | 1.0000 | 0.0000 | 0.6000 | 1.0000 |
| hybrid | 0.7572 | 0.4087 | 0.9275 | 0.7623 | 1.0000 | 0.3365 | 1.0000 | 0.5833 | 1.0000 | 0.0000 | 0.0000 | 1.0000 |
| hybrid_rerank | 0.7572 | 0.3913 | 0.8696 | 0.7453 | 0.9565 | 0.3101 | 1.0000 | 0.6111 | 1.0000 | 0.0000 | 0.4000 | 1.0000 |

## Retrieval by K

### Recall@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.3152 | 0.5652 | 0.7210 | 0.7645 |
| bm25 | 0.3333 | 0.6123 | 0.7899 | 0.8370 |
| hybrid | 0.3406 | 0.5761 | 0.7572 | 0.8370 |
| hybrid_rerank | 0.3152 | 0.6159 | 0.7572 | 0.8333 |

### Precision@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.8261 | 0.5072 | 0.3913 | 0.2130 |
| bm25 | 0.8261 | 0.5217 | 0.4087 | 0.2217 |
| hybrid | 0.8696 | 0.5072 | 0.4087 | 0.2261 |
| hybrid_rerank | 0.7826 | 0.5217 | 0.3913 | 0.2217 |

### NDCG@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.7681 | 0.6966 | 0.7545 | 0.7754 |
| bm25 | 0.7391 | 0.6992 | 0.7667 | 0.7864 |
| hybrid | 0.7536 | 0.7043 | 0.7623 | 0.7946 |
| hybrid_rerank | 0.6667 | 0.6907 | 0.7453 | 0.7756 |

### Hit rate@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.8261 | 1.0000 | 1.0000 | 1.0000 |
| bm25 | 0.8261 | 0.9565 | 1.0000 | 1.0000 |
| hybrid | 0.8696 | 1.0000 | 1.0000 | 1.0000 |
| hybrid_rerank | 0.7826 | 0.9565 | 0.9565 | 1.0000 |

## Generation metrics

Answer relevance, faithfulness, citation correctness, citation coverage, and unsupported claim rate are averaged over questions with an expected answer. Appropriate abstention is averaged over questions whose expected behavior is to abstain. Answer rate is averaged over answerable questions. `n/a` means the variant had no questions in that scope.

| Variant | Metric | Value |
| --- | --- | ---: |
| dense | Answer relevance | 0.3109 |
| dense | Faithfulness | 1.0000 |
| dense | Citation correctness | 0.6944 |
| dense | Citation coverage | 1.0000 |
| dense | Unsupported claim rate | 0.0000 |
| dense | Appropriate abstention | 0.0000 |
| dense | Answer rate on answerable | 1.0000 |
| bm25 | Answer relevance | 0.3465 |
| bm25 | Faithfulness | 1.0000 |
| bm25 | Citation correctness | 0.6111 |
| bm25 | Citation coverage | 1.0000 |
| bm25 | Unsupported claim rate | 0.0000 |
| bm25 | Appropriate abstention | 0.6000 |
| bm25 | Answer rate on answerable | 1.0000 |
| hybrid | Answer relevance | 0.3365 |
| hybrid | Faithfulness | 1.0000 |
| hybrid | Citation correctness | 0.5833 |
| hybrid | Citation coverage | 1.0000 |
| hybrid | Unsupported claim rate | 0.0000 |
| hybrid | Appropriate abstention | 0.0000 |
| hybrid | Answer rate on answerable | 1.0000 |
| hybrid_rerank | Answer relevance | 0.3101 |
| hybrid_rerank | Faithfulness | 1.0000 |
| hybrid_rerank | Citation correctness | 0.6111 |
| hybrid_rerank | Citation coverage | 1.0000 |
| hybrid_rerank | Unsupported claim rate | 0.0000 |
| hybrid_rerank | Appropriate abstention | 0.4000 |
| hybrid_rerank | Answer rate on answerable | 1.0000 |

## Category slices

| Variant | Category | Count | Recall@5 | Hit rate@5 | NDCG@5 | Answer relevance | Appropriate abstention | Answer rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| dense | coursework_vs_professional | 4 | 0.6667 | 1.0000 | 0.7873 | 0.3288 | 0.0000 | 1.0000 |
| dense | insufficient_evidence | 4 | 0.5417 | 1.0000 | 0.4830 | n/a | 0.0000 | n/a |
| dense | misleading_assumption | 4 | 0.8333 | 1.0000 | 0.7804 | 0.2084 | n/a | 1.0000 |
| dense | multi_hop | 4 | 0.6667 | 1.0000 | 0.7678 | 0.3648 | n/a | 1.0000 |
| dense | multiple_projects | 3 | 0.7500 | 1.0000 | 0.7693 | 0.1492 | n/a | 1.0000 |
| dense | simple_factual | 4 | 0.8750 | 1.0000 | 0.9428 | 0.4672 | n/a | 1.0000 |
| bm25 | coursework_vs_professional | 4 | 0.9167 | 1.0000 | 0.9360 | 0.3530 | 0.0000 | 1.0000 |
| bm25 | insufficient_evidence | 4 | 0.7917 | 1.0000 | 0.7508 | n/a | 0.7500 | n/a |
| bm25 | misleading_assumption | 4 | 0.9167 | 1.0000 | 0.8452 | 0.3117 | n/a | 1.0000 |
| bm25 | multi_hop | 4 | 0.7917 | 1.0000 | 0.7102 | 0.3545 | n/a | 1.0000 |
| bm25 | multiple_projects | 3 | 0.3333 | 1.0000 | 0.3103 | 0.2166 | n/a | 1.0000 |
| bm25 | simple_factual | 4 | 0.8750 | 1.0000 | 0.9338 | 0.4658 | n/a | 1.0000 |
| hybrid | coursework_vs_professional | 4 | 0.7917 | 1.0000 | 0.8836 | 0.3129 | 0.0000 | 1.0000 |
| hybrid | insufficient_evidence | 4 | 0.5417 | 1.0000 | 0.5808 | n/a | 0.0000 | n/a |
| hybrid | misleading_assumption | 4 | 0.8333 | 1.0000 | 0.8192 | 0.2223 | n/a | 1.0000 |
| hybrid | multi_hop | 4 | 0.8125 | 1.0000 | 0.7745 | 0.4410 | n/a | 1.0000 |
| hybrid | multiple_projects | 3 | 0.6667 | 1.0000 | 0.5376 | 0.2034 | n/a | 1.0000 |
| hybrid | simple_factual | 4 | 0.8750 | 1.0000 | 0.9217 | 0.4637 | n/a | 1.0000 |
| hybrid_rerank | coursework_vs_professional | 4 | 0.9167 | 1.0000 | 0.9480 | 0.3122 | 0.0000 | 1.0000 |
| hybrid_rerank | insufficient_evidence | 4 | 0.6667 | 1.0000 | 0.7558 | n/a | 0.5000 | n/a |
| hybrid_rerank | misleading_assumption | 4 | 0.9167 | 1.0000 | 0.8413 | 0.2223 | n/a | 1.0000 |
| hybrid_rerank | multi_hop | 4 | 0.7917 | 1.0000 | 0.5792 | 0.2736 | n/a | 1.0000 |
| hybrid_rerank | multiple_projects | 3 | 0.2500 | 0.6667 | 0.3029 | 0.2166 | n/a | 1.0000 |
| hybrid_rerank | simple_factual | 4 | 0.8750 | 1.0000 | 0.9338 | 0.5032 | n/a | 1.0000 |

## Failure cases

Failure counts are per variant and per failure type. The table shows at most 40 records; the complete list is in the JSON report.

### Failure counts

| Type | Count |
| --- | ---: |
| citation_doc_mismatch | 48 |
| low_answer_relevance | 57 |
| missed_abstention | 15 |
| retrieval_miss | 1 |

### Sample failures

| Variant | Question | Category | Type | Detail |
| --- | --- | --- | --- | --- |
| dense | fact-rrf-rank-positions | simple_factual | citation_doc_mismatch | citation_doc_ids=['project.rrf-hybrid-search', 'project.multi-source-search-evaluation']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.rrf-hybrid-search'] |
| dense | fact-query-rewrite-risk | simple_factual | low_answer_relevance | answer_relevance=0.4286; answer='The hard part is not generating fluent rewrites; it is deciding when not to rewrite.[chunk:2fa86ee901f267cec240a4648f174609] Evaluating a rewrite is not the same as evaluating retrieval.[chunk:57232dbb1c97fbabbf77c2532ce13866]\n\nEvidence not' |
| dense | fact-llm-serving-production | simple_factual | low_answer_relevance | answer_relevance=0.1250; answer='No production Go, Rust, or TypeScript service work is claimed.[chunk:91f13f43e5f6cd681ae164c6e92ba8be] later work is mostly evaluation infrastructure and behavioral data, not new model families.[chunk:745fe49c99bafd3ccc79e660ebb709ee]\n\nEvid' |
| dense | fact-llm-serving-production | simple_factual | citation_doc_mismatch | citation_doc_ids=['technologies.languages-and-tools', 'narrative.career-narrative']; relevant docs=['architecture.llm-model-serving', 'project.llm-model-serving'] |
| dense | hop-popularity-adds-to-rrf | multi_hop | low_answer_relevance | answer_relevance=0.3000; answer='A description of the retrieval and ranking patterns running through the search work.[chunk:b29b0735a2e6565d84c9fe0cc82c3543] popularity work that means zero-view, low-view and popular documents separately.[chunk:ee71f952080488b651d8bd24447f' |
| dense | hop-popularity-adds-to-rrf | multi_hop | citation_doc_mismatch | citation_doc_ids=['architecture.retrieval-and-ranking-stack', 'evaluation.retrieval-metrics']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.popularity-reranking', 'project.rrf-hybrid-search', 'source.popularity-rrf-paper'] |
| dense | hop-labeling-vs-multisource-evaluation | multi_hop | low_answer_relevance | answer_relevance=0.2667; answer='Using language models to produce relevance judgments at a scale manual labeling cannot[chunk:8babeeb2d78f9dce45940380f4e81fe1] cached judgments to avoid repeated calls) and a multi-run evaluation framework that compared[chunk:10bc4fd3c11eb0' |
| dense | hop-reranking-classification | multi_hop | low_answer_relevance | answer_relevance=0.3784; answer='- Experiment: the sliding-window reranker reproduction and controlled popularity studies.[chunk:9e30b1d8e900b0fd0fe891cafc2063d2] "experiment / reproduction" bucket when describing experience, alongside the model-serving[chunk:10c34c408db39' |
| dense | hop-reranking-classification | multi_hop | citation_doc_mismatch | citation_doc_ids=['narrative.known-gaps', 'project.sliding-window-reranker']; relevant docs=['experience.service-now-ml-engineer', 'project.llm-model-serving', 'project.neural-reranking', 'project.sliding-window-reranker'] |
| dense | multi-query-understanding-projects | multiple_projects | low_answer_relevance | answer_relevance=0.1481; answer='Query understanding.[chunk:f3e419af52732c475590f7981355d5d0] than leaving the query alone.[chunk:2fa86ee901f267cec240a4648f174609]\n\nEvidence note: one or more cited knowledge documents are marked user-provided or needing evidence, so those ' |
| dense | multi-evaluation-methods-projects | multiple_projects | low_answer_relevance | answer_relevance=0.1176; answer='- Neural ranking models[chunk:e45d7da25f2fd5c3b87d845034a3ba88] - Built evaluation datasets spanning multiple retrieval sources.[chunk:b6d0ae267bc3b26f656745f2bd4c9b1c]\n\nEvidence note: one or more cited knowledge documents are marked user-p' |
| dense | multi-llm-judgment-projects | multiple_projects | low_answer_relevance | answer_relevance=0.1818; answer="- Designed prompts for query-document relevance judgments.[chunk:2366cf653be552b75c8c0ec844001b14] - Any ownership of the product's overall search architecture.[chunk:4496db1cb83c77cb1dff1a1cce1f72c6]\n\nEvidence note: one or more cited knowl" |
| dense | multi-llm-judgment-projects | multiple_projects | citation_doc_mismatch | citation_doc_ids=['project.llm-relevance-labeling', 'project.now-assist-search']; relevant docs=['evaluation.rewrite-evaluation', 'project.llm-relevance-labeling', 'project.multi-source-search-evaluation', 'project.query-reformulation-mining'] |
| dense | insufficient-scale-latency | insufficient_evidence | missed_abstention | status=answered; answer="- Production: work delivered inside an employer's search stack, per the résumé.[chunk:9e30b1d8e900b0fd0fe891cafc2063d2] A description of the retrieval and ranking patterns running through the search work.[chunk:b29b0735a2e6565d84c9fe0cc82c3" |
| dense | insufficient-team-size | insufficient_evidence | missed_abstention | status=answered; answer='- "Co-led the Query Rewrite project." Résumé only; no scope, team size or role definition.[chunk:f42981e0eaa8efcae112fc64945bd0cc] - The candidate also wrote the class that managed LLM API calls in the team\'s search[chunk:f5c769652d8efd8d8f' |
| dense | insufficient-shipped-agentic | insufficient_evidence | missed_abstention | status=answered; answer='- Shipped agentic or RAG systems.[chunk:a5f3bfe9af6987f061babc2c69c8a94a] honestly means saying it is coursework in progress, not evidence of shipped agentic systems.[chunk:a933d251a249eac715d39a50a2e5f069]\n\nEvidence note: one or more cited' |
| dense | insufficient-customer-adoption | insufficient_evidence | missed_abstention | status=answered; answer='Treat any question of the form "what did Rusty ship in Now Assist for Search?" as[chunk:9eb565df032f784fe982230f2c1c0791] Enterprise search platform work: AI Search, Now Assist for Search, search profiles,[chunk:3d2f389c648f20d4f81532fb05b6' |
| dense | coursework-quantum-not-production | coursework_vs_professional | low_answer_relevance | answer_relevance=0.4286; answer='the evidence for general software engineering and production debugging, not for ML.[chunk:deb6ca2f2f74999dfe6928c7f9b98b56] This is coursework and research experience, not production software engineering.[chunk:34b49374ada36112d6f1afaaa4aee' |
| dense | coursework-quantum-not-production | coursework_vs_professional | citation_doc_mismatch | citation_doc_ids=['experience.service-now-platform-engineering', 'education.cornell-university']; relevant docs=['education.cornell-university', 'experience.service-now-ml-engineer', 'narrative.known-gaps'] |
| dense | coursework-agentic-not-shipped | coursework_vs_professional | low_answer_relevance | answer_relevance=0.3226; answer='A current program listed on the résumé as "Applied Agentic AI: Systems Design & Impact".[chunk:fad92ad916ab6b2dc23b244729abd7a4] The production experience is described in the experience and project[chunk:ba2682cee116011cef681f5b93515381]\n\nE' |
| dense | coursework-agentic-not-shipped | coursework_vs_professional | citation_doc_mismatch | citation_doc_ids=['education.virginia-tech-applied-agentic-ai', 'repositories.public-work']; relevant docs=['education.virginia-tech-applied-agentic-ai', 'narrative.known-gaps'] |
| dense | coursework-nyu-degree-courses | coursework_vs_professional | missed_abstention | status=answered; answer='- Courses taken[chunk:5cf31f6815f6833df736bfaeb1994149]\n\nEvidence note: one or more cited knowledge documents are marked user-provided or needing evidence, so those statements are not independently verified.' |
| dense | coursework-public-repos-production | coursework_vs_professional | low_answer_relevance | answer_relevance=0.2353; answer='This page deliberately avoids claiming that any public repository "demonstrates" production[chunk:ba2682cee116011cef681f5b93515381] `project.now-assist-search` for what that association does and does not establish.[chunk:f7d1523d802dce9e846' |
| dense | coursework-public-repos-production | coursework_vs_professional | citation_doc_mismatch | citation_doc_ids=['repositories.public-work', 'experience.service-now-ml-engineer']; relevant docs=['narrative.known-gaps', 'repositories.public-work'] |
| dense | misleading-current-employment | misleading_assumption | low_answer_relevance | answer_relevance=0.2424; answer='- Apart from `search-me` (this application, a personal project built in December 2026[chunk:457e506df7acef2ca8f178d79fe0a485] code is this application (`rusty0209/search-me`, created December 2026), a personal project[chunk:a5f3bfe9af6987f0' |
| dense | misleading-current-employment | misleading_assumption | citation_doc_mismatch | citation_doc_ids=['repositories.public-work', 'narrative.known-gaps']; relevant docs=['experience.service-now-ml-engineer', 'narrative.known-gaps'] |
| dense | misleading-paper-confirms-10pct | misleading_assumption | low_answer_relevance | answer_relevance=0.1395; answer='The résumé\'s "improved recall by 10%" line refers to a popularity-signals boosting epic.[chunk:d626cc2de2b76cef43b193b72253830c] Setup: We explored several variations of popularity boosting formulas, including logarithmic[chunk:3cd2c9a200f4' |
| dense | misleading-q2q-company-wide | misleading_assumption | low_answer_relevance | answer_relevance=0.2353; answer='The résumé states the Q2Q metric was invented and is now used to evaluate query rewriting.[chunk:25bfbfe24af6bfbfc8f2f39b58a00260] - "Invented the Q2Q metric and a rewrite microjudge." The existence of the metric is[chunk:f42981e0eaa8efcae1' |
| dense | misleading-now-assist-personal-shipping | misleading_assumption | low_answer_relevance | answer_relevance=0.2162; answer='Treat any question of the form "what did Rusty ship in Now Assist for Search?" as[chunk:9eb565df032f784fe982230f2c1c0791] The product surface most of this work is associated with is Now Assist for Search,[chunk:303599c6a0bde0049a974a7128735' |
| dense | misleading-now-assist-personal-shipping | misleading_assumption | citation_doc_mismatch | citation_doc_ids=['project.now-assist-search', 'narrative.career-narrative']; relevant docs=['experience.service-now-ml-engineer', 'narrative.known-gaps', 'project.now-assist-search'] |
| bm25 | fact-rrf-rank-positions | simple_factual | citation_doc_mismatch | citation_doc_ids=['project.rrf-hybrid-search', 'experience.service-now-ml-engineer']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.rrf-hybrid-search'] |
| bm25 | fact-query-rewrite-risk | simple_factual | low_answer_relevance | answer_relevance=0.1081; answer='- "Co-led the Query Rewrite project." Résumé only; no scope, team size or role definition.[chunk:f42981e0eaa8efcae112fc64945bd0cc] - Co-led a Query Rewrite project; invented a query-to-query (Q2Q) metric and a rewrite[chunk:a1b209e3c764c5e9' |
| bm25 | fact-query-rewrite-risk | simple_factual | citation_doc_mismatch | citation_doc_ids=['narrative.known-gaps', 'experience.service-now-ml-engineer']; relevant docs=['evaluation.rewrite-evaluation', 'project.query-rewrite'] |
| bm25 | fact-platform-cache-demo | simple_factual | low_answer_relevance | answer_relevance=0.4762; answer='- Demonstrated the value of the change with JMeter simulations.[chunk:73ce7350ced404b0cf47099b886f4ccd] The ServiceNow role ended on September 28, 2026.[chunk:ecf2dc2845b1bead4b378911b5b922d4]\n\nEvidence note: one or more cited knowledge doc' |
| bm25 | fact-platform-cache-demo | simple_factual | citation_doc_mismatch | citation_doc_ids=['experience.service-now-platform-engineering', 'narrative.known-gaps']; relevant docs=['experience.service-now-platform-engineering', 'technologies.languages-and-tools'] |
| bm25 | fact-llm-serving-production | simple_factual | citation_doc_mismatch | citation_doc_ids=['project.llm-model-serving', 'project.sliding-window-reranker']; relevant docs=['architecture.llm-model-serving', 'project.llm-model-serving'] |
| bm25 | hop-popularity-adds-to-rrf | multi_hop | low_answer_relevance | answer_relevance=0.0952; answer='- Cold-start and fairness of ranking signals, learned from popularity boosting that helped[chunk:89cdea4df0b0fdf9121c4d14fa469c37] - Rank fusion is attractive because it needs no score calibration; the trade-off is losing[chunk:793b96eb6297' |
| bm25 | hop-popularity-adds-to-rrf | multi_hop | citation_doc_mismatch | citation_doc_ids=['narrative.career-narrative', 'architecture.retrieval-and-ranking-stack']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.popularity-reranking', 'project.rrf-hybrid-search', 'source.popularity-rrf-paper'] |
| bm25 | hop-labeling-vs-multisource-evaluation | multi_hop | citation_doc_mismatch | citation_doc_ids=['narrative.career-narrative', 'project.multi-source-search-evaluation']; relevant docs=['evaluation.retrieval-metrics', 'project.llm-relevance-labeling', 'project.multi-source-search-evaluation'] |
| bm25 | hop-reranking-classification | multi_hop | low_answer_relevance | answer_relevance=0.2000; answer='The résumé states that the sliding-window LLM reranker from arXiv:2304.09542 was[chunk:d85322f8eecf3da404562fe2bfafc5dc] JumpStart, and implemented the sliding-window LLM reranker described in arXiv:2304.09542.[chunk:a1b209e3c764c5e95fd2ba1' |

## Recommended improvements

1. Hybrid retrieval did not lead on Recall@5 (hybrid 0.757, dense 0.721, BM25 0.790); inspect the per-question misses before changing fusion weights.
2. Dense retrieval trails hybrid in this run. The sandbox used the deterministic hashing embedder, not a sentence-transformer model, so treat this as a pipeline baseline and rerun with the deployment embedding model before drawing semantic retrieval conclusions.
3. The offline lexical reranking proxy did not improve Recall@5 or MRR over plain hybrid retrieval. Do not ship the proxy as a quality improvement; run the real cross-encoder or LLM reranker in an environment where that model is available.
4. Appropriate abstention on insufficient-evidence questions is 0.000. Review the missed-abstention cases before relying on the evidence gate for questions whose answer requires admitting that a value is absent.
5. Citation correctness for hybrid is 0.583; some returned citations point outside the labeled evidence set. Inspect citation_doc_mismatch failures rather than treating citation presence as correctness.
6. Unsupported claim rate is zero for the extractive baseline because every answer sentence is copied from a cited passage. This is not evidence that an LLM answerer will be faithful; run the same metrics on real generated answers.
7. 1 retrieval-miss failures remain across variants. Start with the insufficient-evidence and multi-hop slices, where relevant evidence may be spread across documents.

## Metric definitions and limits

- Retrieval metrics use unique document IDs in rank order. A document appears at the rank of its first retrieved chunk.
- Recall@K and precision@K use document-level labels; precision uses K as the denominator. NDCG@K uses grades 2 (primary) and 1 (supporting).
- Answer relevance is token F1 against a labeled reference answer. It penalizes omissions and extra unrelated text but does not understand paraphrase.
- Faithfulness is mean lexical overlap between kept answer sentences and their cited passages. It is not entailment verification.
- Citation correctness is the share of returned citations whose document is in the labeled evidence set. Citation coverage is cited sentences divided by sentences selected by the extractive answerer.
- Unsupported claim rate is the share of kept claims with lexical support below the configured threshold. The extractive answerer copies cited sentences, so a zero value is expected and is not evidence about LLM faithfulness.
- Appropriate abstention accepts an `insufficient_evidence` status or explicit absence language. It is cue-based, not entailment.
- The dataset has 23 questions. Small slices make differences noisy, and the labels are document-level rather than sentence-level gold citations.
