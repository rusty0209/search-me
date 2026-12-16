# Search Me evaluation report

- Dataset version: `1.0.0`
- Questions: 23
- Primary cutoff: K=5
- Generated: 2026-12-16T20:45:03.069796+00:00

This report is generated from an actual run. It does not use an external LLM, Qdrant, or a cross-encoder model.

## Measured environment

- `store`: in-memory
- `embedding_provider`: sentence-transformers
- `embedding_model`: sentence-transformers/all-MiniLM-L6-v2
- `embedding_dim`: 384
- `reranker`: cross-encoder/ms-marco-MiniLM-L-6-v2
- `reranker_kind`: cross-encoder (sentence-transformers)
- `answer_mode`: offline deterministic extractive
- `llm`: not configured or called
- `qdrant`: not used

The sandbox has no sentence-transformers model, no Qdrant instance, and no LLM key. Dense retrieval therefore uses the deterministic hashing embedder, and the reranking variant uses an offline lexical reranking proxy. Generation metrics measure a deterministic extractive answerer, not an LLM.

## Summary at primary K

| Variant | Recall | Precision | MRR | NDCG | Hit rate | Answer relevance | Faithfulness | Citation correctness | Citation coverage | Unsupported claim rate | Appropriate abstention | Answer rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| dense | 0.8514 | 0.4522 | 0.9022 | 0.8125 | 1.0000 | 0.3273 | 1.0000 | 0.7222 | 1.0000 | 0.0000 | 0.2000 | 1.0000 |
| bm25 | 0.7826 | 0.4087 | 0.8928 | 0.7589 | 1.0000 | 0.3242 | 1.0000 | 0.5556 | 1.0000 | 0.0000 | 0.6000 | 1.0000 |
| hybrid | 0.8370 | 0.4435 | 0.9493 | 0.8401 | 1.0000 | 0.3003 | 1.0000 | 0.6111 | 1.0000 | 0.0000 | 0.4000 | 1.0000 |
| hybrid_rerank | 0.7391 | 0.3913 | 0.8543 | 0.7449 | 1.0000 | 0.3233 | 1.0000 | 0.5278 | 1.0000 | 0.0000 | 0.2000 | 1.0000 |

## Retrieval by K

### Recall@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.3333 | 0.6196 | 0.8514 | 0.8514 |
| bm25 | 0.3333 | 0.6123 | 0.7826 | 0.8478 |
| hybrid | 0.3623 | 0.6486 | 0.8370 | 0.8696 |
| hybrid_rerank | 0.3152 | 0.5507 | 0.7391 | 0.8370 |

### Precision@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.8261 | 0.5362 | 0.4522 | 0.2261 |
| bm25 | 0.8261 | 0.5217 | 0.4087 | 0.2261 |
| hybrid | 0.9130 | 0.5507 | 0.4435 | 0.2348 |
| hybrid_rerank | 0.7826 | 0.4928 | 0.3913 | 0.2217 |

### NDCG@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.7681 | 0.7287 | 0.8125 | 0.8125 |
| bm25 | 0.7101 | 0.6997 | 0.7589 | 0.7874 |
| hybrid | 0.8551 | 0.7758 | 0.8401 | 0.8516 |
| hybrid_rerank | 0.7246 | 0.6742 | 0.7449 | 0.7832 |

### Hit rate@K

| Variant | K=1 | K=3 | K=5 | K=10 |
| --- | ---: | ---: | ---: | ---: |
| dense | 0.8261 | 0.9565 | 1.0000 | 1.0000 |
| bm25 | 0.8261 | 0.9565 | 1.0000 | 1.0000 |
| hybrid | 0.9130 | 1.0000 | 1.0000 | 1.0000 |
| hybrid_rerank | 0.7826 | 0.8696 | 1.0000 | 1.0000 |

## Generation metrics

Answer relevance, faithfulness, citation correctness, citation coverage, and unsupported claim rate are averaged over questions with an expected answer. Appropriate abstention is averaged over questions whose expected behavior is to abstain. Answer rate is averaged over answerable questions. `n/a` means the variant had no questions in that scope.

| Variant | Metric | Value |
| --- | --- | ---: |
| dense | Answer relevance | 0.3273 |
| dense | Faithfulness | 1.0000 |
| dense | Citation correctness | 0.7222 |
| dense | Citation coverage | 1.0000 |
| dense | Unsupported claim rate | 0.0000 |
| dense | Appropriate abstention | 0.2000 |
| dense | Answer rate on answerable | 1.0000 |
| bm25 | Answer relevance | 0.3242 |
| bm25 | Faithfulness | 1.0000 |
| bm25 | Citation correctness | 0.5556 |
| bm25 | Citation coverage | 1.0000 |
| bm25 | Unsupported claim rate | 0.0000 |
| bm25 | Appropriate abstention | 0.6000 |
| bm25 | Answer rate on answerable | 1.0000 |
| hybrid | Answer relevance | 0.3003 |
| hybrid | Faithfulness | 1.0000 |
| hybrid | Citation correctness | 0.6111 |
| hybrid | Citation coverage | 1.0000 |
| hybrid | Unsupported claim rate | 0.0000 |
| hybrid | Appropriate abstention | 0.4000 |
| hybrid | Answer rate on answerable | 1.0000 |
| hybrid_rerank | Answer relevance | 0.3233 |
| hybrid_rerank | Faithfulness | 1.0000 |
| hybrid_rerank | Citation correctness | 0.5278 |
| hybrid_rerank | Citation coverage | 1.0000 |
| hybrid_rerank | Unsupported claim rate | 0.0000 |
| hybrid_rerank | Appropriate abstention | 0.2000 |
| hybrid_rerank | Answer rate on answerable | 1.0000 |

## Category slices

| Variant | Category | Count | Recall@5 | Hit rate@5 | NDCG@5 | Answer relevance | Appropriate abstention | Answer rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| dense | coursework_vs_professional | 4 | 0.7917 | 1.0000 | 0.9003 | 0.2272 | 0.0000 | 1.0000 |
| dense | insufficient_evidence | 4 | 0.7917 | 1.0000 | 0.6502 | n/a | 0.2500 | n/a |
| dense | misleading_assumption | 4 | 1.0000 | 1.0000 | 0.8735 | 0.2616 | n/a | 1.0000 |
| dense | multi_hop | 4 | 0.8750 | 1.0000 | 0.8783 | 0.3331 | n/a | 1.0000 |
| dense | multiple_projects | 3 | 0.5833 | 1.0000 | 0.5333 | 0.1595 | n/a | 1.0000 |
| dense | simple_factual | 4 | 1.0000 | 1.0000 | 0.9694 | 0.5881 | n/a | 1.0000 |
| bm25 | coursework_vs_professional | 4 | 0.9167 | 1.0000 | 0.9192 | 0.3092 | 0.0000 | 1.0000 |
| bm25 | insufficient_evidence | 4 | 0.6667 | 1.0000 | 0.7259 | n/a | 0.7500 | n/a |
| bm25 | misleading_assumption | 4 | 0.9167 | 1.0000 | 0.8584 | 0.2996 | n/a | 1.0000 |
| bm25 | multi_hop | 4 | 0.8750 | 1.0000 | 0.6939 | 0.2989 | n/a | 1.0000 |
| bm25 | multiple_projects | 3 | 0.3333 | 1.0000 | 0.3103 | 0.2166 | n/a | 1.0000 |
| bm25 | simple_factual | 4 | 0.8750 | 1.0000 | 0.9338 | 0.4658 | n/a | 1.0000 |
| hybrid | coursework_vs_professional | 4 | 0.7917 | 1.0000 | 0.9052 | 0.2978 | 0.0000 | 1.0000 |
| hybrid | insufficient_evidence | 4 | 0.7917 | 1.0000 | 0.7745 | n/a | 0.5000 | n/a |
| hybrid | misleading_assumption | 4 | 0.9167 | 1.0000 | 0.9116 | 0.2031 | n/a | 1.0000 |
| hybrid | multi_hop | 4 | 0.9375 | 1.0000 | 0.8880 | 0.2914 | n/a | 1.0000 |
| hybrid | multiple_projects | 3 | 0.5000 | 1.0000 | 0.4986 | 0.1423 | n/a | 1.0000 |
| hybrid | simple_factual | 4 | 1.0000 | 1.0000 | 0.9772 | 0.5266 | n/a | 1.0000 |
| hybrid_rerank | coursework_vs_professional | 4 | 0.7917 | 1.0000 | 0.9184 | 0.2779 | 0.0000 | 1.0000 |
| hybrid_rerank | insufficient_evidence | 4 | 0.6667 | 1.0000 | 0.7424 | n/a | 0.2500 | n/a |
| hybrid_rerank | misleading_assumption | 4 | 0.7917 | 1.0000 | 0.7647 | 0.2331 | n/a | 1.0000 |
| hybrid_rerank | multi_hop | 4 | 0.8125 | 1.0000 | 0.6881 | 0.3673 | n/a | 1.0000 |
| hybrid_rerank | multiple_projects | 3 | 0.4167 | 1.0000 | 0.3249 | 0.1949 | n/a | 1.0000 |
| hybrid_rerank | simple_factual | 4 | 0.8750 | 1.0000 | 0.9260 | 0.4997 | n/a | 1.0000 |

## Failure cases

Failure counts are per variant and per failure type. The table shows at most 40 records; the complete list is in the JSON report.

### Failure counts

| Type | Count |
| --- | ---: |
| citation_doc_mismatch | 48 |
| low_answer_relevance | 57 |
| missed_abstention | 13 |

### Sample failures

| Variant | Question | Category | Type | Detail |
| --- | --- | --- | --- | --- |
| dense | fact-rrf-rank-positions | simple_factual | citation_doc_mismatch | citation_doc_ids=['project.rrf-hybrid-search', 'project.popularity-reranking']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.rrf-hybrid-search'] |
| dense | fact-query-rewrite-risk | simple_factual | low_answer_relevance | answer_relevance=0.3871; answer='- Query-to-query (Q2Q) similarity between a generated rewrite and a reference rewrite.[chunk:113fb1e66a4763f72f7d551975c074f9] The hard part is not generating fluent rewrites; it is deciding when not to rewrite.[chunk:2fa86ee901f267cec240a4' |
| dense | hop-popularity-adds-to-rrf | multi_hop | low_answer_relevance | answer_relevance=0.1463; answer='The included paper, `source.popularity-rrf-paper`, formalizes the approach as[chunk:fbe5118f646505d9028551a9915b1754] - Rank fusion is attractive because it needs no score calibration; the trade-off is losing[chunk:793b96eb62971e630cd4981ed' |
| dense | hop-rewrite-evidence-gap | multi_hop | low_answer_relevance | answer_relevance=0.3889; answer='Q2Q metric and a rewrite microjudge were created during this work; that claim is[chunk:e6a9acca1986c4f05c995cc4fb93a49d] - "Invented the Q2Q metric and a rewrite microjudge." The existence of the metric is[chunk:93e2a87d890dea4eca3d5f507d96' |
| dense | hop-labeling-vs-multisource-evaluation | multi_hop | low_answer_relevance | answer_relevance=0.4186; answer='- Used LLM relevance judgments alongside strict relevance filters.[chunk:b6d0ae267bc3b26f656745f2bd4c9b1c] Evaluation signal — labels decide whether a ranking change ships, where systematic bias[chunk:b2bf09d8e399141af75588cbd0b7fb31]\n\nEvid' |
| dense | hop-reranking-classification | multi_hop | low_answer_relevance | answer_relevance=0.3784; answer='- Experiment: the sliding-window reranker reproduction and controlled popularity studies.[chunk:9e30b1d8e900b0fd0fe891cafc2063d2] "experiment / reproduction" bucket when describing experience, alongside the model-serving[chunk:23dc432d679a5' |
| dense | hop-reranking-classification | multi_hop | citation_doc_mismatch | citation_doc_ids=['narrative.known-gaps', 'project.sliding-window-reranker']; relevant docs=['experience.service-now-ml-engineer', 'project.llm-model-serving', 'project.neural-reranking', 'project.sliding-window-reranker'] |
| dense | multi-query-understanding-projects | multiple_projects | low_answer_relevance | answer_relevance=0.2162; answer='- Search and retrieval work was associated with Now Assist for Search.[chunk:bbc9dd864e371baff9c1ad1228dff107] Search ranking models need labeled query-document pairs.[chunk:5777f425f58bc3f91ec9d5013fded663]\n\nEvidence note: one or more cite' |
| dense | multi-query-understanding-projects | multiple_projects | citation_doc_mismatch | citation_doc_ids=['project.now-assist-search', 'project.llm-relevance-labeling']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.query-reformulation-mining', 'project.query-rewrite', 'project.search-signal-mining'] |
| dense | multi-evaluation-methods-projects | multiple_projects | low_answer_relevance | answer_relevance=0.1000; answer='Report per source type when results come from several retrieval sources.[chunk:ee71f952080488b651d8bd24447f6df9] - Built evaluation datasets spanning multiple retrieval sources.[chunk:b6d0ae267bc3b26f656745f2bd4c9b1c]\n\nEvidence note: one or' |
| dense | multi-llm-judgment-projects | multiple_projects | low_answer_relevance | answer_relevance=0.1622; answer='Search ranking models need labeled query-document pairs.[chunk:5777f425f58bc3f91ec9d5013fded663] - LLM-as-judge judgments, with disagreement analysis against ground truth[chunk:77d5508e0ceeef67e79199e6e1037470]\n\nEvidence note: one or more c' |
| dense | multi-llm-judgment-projects | multiple_projects | citation_doc_mismatch | citation_doc_ids=['project.llm-relevance-labeling', 'evaluation.retrieval-metrics']; relevant docs=['evaluation.rewrite-evaluation', 'project.llm-relevance-labeling', 'project.multi-source-search-evaluation', 'project.query-reformulation-mining'] |
| dense | insufficient-scale-latency | insufficient_evidence | missed_abstention | status=answered; answer='No component diagram, service topology, index sizes or traffic figures are supplied.[chunk:6943da2e6b1a856e025eedf27807229e] - "Co-led the Query Rewrite project." Résumé only; no scope, team size or role definition.[chunk:93e2a87d890dea4eca' |
| dense | insufficient-shipped-agentic | insufficient_evidence | missed_abstention | status=answered; answer='- Shipped agentic or RAG systems.[chunk:65948fb6d0ef7f1420552008705b76c9] Treat any question of the form "what did Rusty ship in Now Assist for Search?" as[chunk:9eb565df032f784fe982230f2c1c0791]\n\nEvidence note: one or more cited knowledge ' |
| dense | insufficient-customer-adoption | insufficient_evidence | missed_abstention | status=answered; answer='Enterprise search platform work: AI Search, Now Assist for Search, search profiles,[chunk:3d2f389c648f20d4f81532fb05b68acb] - Whether any specific change shipped to customers.[chunk:4496db1cb83c77cb1dff1a1cce1f72c6]\n\nEvidence note: one or m' |
| dense | coursework-quantum-not-production | coursework_vs_professional | low_answer_relevance | answer_relevance=0.2400; answer='A variational quantum computing paper[chunk:4837bad3ccd22f6e1459301064b90137] Interviewers should expect no production agent architecture claims to be supported by it.[chunk:a933d251a249eac715d39a50a2e5f069]\n\nEvidence note: one or more cite' |
| dense | coursework-quantum-not-production | coursework_vs_professional | citation_doc_mismatch | citation_doc_ids=['education.cornell-university', 'education.virginia-tech-applied-agentic-ai']; relevant docs=['education.cornell-university', 'experience.service-now-ml-engineer', 'narrative.known-gaps'] |
| dense | coursework-agentic-not-shipped | coursework_vs_professional | low_answer_relevance | answer_relevance=0.1714; answer='Interviewers should expect no production agent architecture claims to be supported by it.[chunk:a933d251a249eac715d39a50a2e5f069] Enterprise search platform work: AI Search, Now Assist for Search, search profiles,[chunk:3d2f389c648f20d4f815' |
| dense | coursework-agentic-not-shipped | coursework_vs_professional | citation_doc_mismatch | citation_doc_ids=['education.virginia-tech-applied-agentic-ai', 'technologies.languages-and-tools']; relevant docs=['education.virginia-tech-applied-agentic-ai', 'narrative.known-gaps'] |
| dense | coursework-nyu-degree-courses | coursework_vs_professional | missed_abstention | status=answered; answer='- Degree sought[chunk:79141d85b9a4133047ca7d839e5f2f13]\n\nEvidence note: one or more cited knowledge documents are marked user-provided or needing evidence, so those statements are not independently verified.' |
| dense | coursework-public-repos-production | coursework_vs_professional | low_answer_relevance | answer_relevance=0.2703; answer='This page deliberately avoids claiming that any public repository "demonstrates" production[chunk:ba2682cee116011cef681f5b93515381] Work centered on search relevance for an enterprise search product: re-ranking results,[chunk:dbb0d6f53a2dd0' |
| dense | coursework-public-repos-production | coursework_vs_professional | citation_doc_mismatch | citation_doc_ids=['repositories.public-work', 'experience.service-now-ml-engineer']; relevant docs=['narrative.known-gaps', 'repositories.public-work'] |
| dense | misleading-current-employment | misleading_assumption | low_answer_relevance | answer_relevance=0.1714; answer='Work centered on search relevance for an enterprise search product: re-ranking results,[chunk:dbb0d6f53a2dd0969128f3de2d68cfdc] Treat any question of the form "what did Rusty ship in Now Assist for Search?" as[chunk:9eb565df032f784fe982230f' |
| dense | misleading-current-employment | misleading_assumption | citation_doc_mismatch | citation_doc_ids=['experience.service-now-ml-engineer', 'project.now-assist-search']; relevant docs=['experience.service-now-ml-engineer', 'narrative.known-gaps'] |
| dense | misleading-paper-confirms-10pct | misleading_assumption | low_answer_relevance | answer_relevance=0.1951; answer='The résumé\'s "improved recall by 10%" line refers to a popularity-signals boosting epic.[chunk:d626cc2de2b76cef43b193b72253830c] - "Improved recall by 10%" on a popularity-signals boosting epic.[chunk:93e2a87d890dea4eca3d5f507d969aa9]\n\nEvid' |
| dense | misleading-q2q-company-wide | misleading_assumption | low_answer_relevance | answer_relevance=0.2353; answer='- "Invented the Q2Q metric and a rewrite microjudge." The existence of the metric is[chunk:93e2a87d890dea4eca3d5f507d969aa9] The résumé states the Q2Q metric was invented and is now used to evaluate query rewriting.[chunk:25bfbfe24af6bfbfc8' |
| dense | misleading-now-assist-personal-shipping | misleading_assumption | low_answer_relevance | answer_relevance=0.4444; answer='Enterprise search platform work: AI Search, Now Assist for Search, search profiles,[chunk:3d2f389c648f20d4f81532fb05b68acb] - Which features, modules or releases the work landed in.[chunk:4496db1cb83c77cb1dff1a1cce1f72c6]\n\nEvidence note: on' |
| dense | misleading-now-assist-personal-shipping | misleading_assumption | citation_doc_mismatch | citation_doc_ids=['technologies.languages-and-tools', 'project.now-assist-search']; relevant docs=['experience.service-now-ml-engineer', 'narrative.known-gaps', 'project.now-assist-search'] |
| bm25 | fact-rrf-rank-positions | simple_factual | citation_doc_mismatch | citation_doc_ids=['project.rrf-hybrid-search', 'experience.service-now-ml-engineer']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.rrf-hybrid-search'] |
| bm25 | fact-query-rewrite-risk | simple_factual | low_answer_relevance | answer_relevance=0.1081; answer='- "Co-led the Query Rewrite project." Résumé only; no scope, team size or role definition.[chunk:93e2a87d890dea4eca3d5f507d969aa9] - Co-led a Query Rewrite project; invented a query-to-query (Q2Q) metric and a rewrite[chunk:a1b209e3c764c5e9' |
| bm25 | fact-query-rewrite-risk | simple_factual | citation_doc_mismatch | citation_doc_ids=['narrative.known-gaps', 'experience.service-now-ml-engineer']; relevant docs=['evaluation.rewrite-evaluation', 'project.query-rewrite'] |
| bm25 | fact-platform-cache-demo | simple_factual | low_answer_relevance | answer_relevance=0.4762; answer='- Demonstrated the value of the change with JMeter simulations.[chunk:73ce7350ced404b0cf47099b886f4ccd] The ServiceNow role ended on September 28, 2026.[chunk:ecf2dc2845b1bead4b378911b5b922d4]\n\nEvidence note: one or more cited knowledge doc' |
| bm25 | fact-platform-cache-demo | simple_factual | citation_doc_mismatch | citation_doc_ids=['experience.service-now-platform-engineering', 'narrative.known-gaps']; relevant docs=['experience.service-now-platform-engineering', 'technologies.languages-and-tools'] |
| bm25 | fact-llm-serving-production | simple_factual | citation_doc_mismatch | citation_doc_ids=['project.llm-model-serving', 'project.sliding-window-reranker']; relevant docs=['architecture.llm-model-serving', 'project.llm-model-serving'] |
| bm25 | hop-popularity-adds-to-rrf | multi_hop | low_answer_relevance | answer_relevance=0.0952; answer='- Cold-start and fairness of ranking signals, learned from popularity boosting that helped[chunk:89cdea4df0b0fdf9121c4d14fa469c37] - Rank fusion is attractive because it needs no score calibration; the trade-off is losing[chunk:793b96eb6297' |
| bm25 | hop-popularity-adds-to-rrf | multi_hop | citation_doc_mismatch | citation_doc_ids=['narrative.career-narrative', 'architecture.retrieval-and-ranking-stack']; relevant docs=['architecture.retrieval-and-ranking-stack', 'project.popularity-reranking', 'project.rrf-hybrid-search', 'source.popularity-rrf-paper'] |
| bm25 | hop-rewrite-evidence-gap | multi_hop | low_answer_relevance | answer_relevance=0.3889; answer='Q2Q metric and a rewrite microjudge were created during this work; that claim is[chunk:e6a9acca1986c4f05c995cc4fb93a49d] - "Invented the Q2Q metric and a rewrite microjudge." The existence of the metric is[chunk:93e2a87d890dea4eca3d5f507d96' |
| bm25 | hop-labeling-vs-multisource-evaluation | multi_hop | citation_doc_mismatch | citation_doc_ids=['narrative.career-narrative', 'project.multi-source-search-evaluation']; relevant docs=['evaluation.retrieval-metrics', 'project.llm-relevance-labeling', 'project.multi-source-search-evaluation'] |
| bm25 | hop-reranking-classification | multi_hop | low_answer_relevance | answer_relevance=0.2000; answer='The résumé states that the sliding-window LLM reranker from arXiv:2304.09542 was[chunk:d85322f8eecf3da404562fe2bfafc5dc] JumpStart, and implemented the sliding-window LLM reranker described in arXiv:2304.09542.[chunk:a1b209e3c764c5e95fd2ba1' |
| bm25 | multi-query-understanding-projects | multiple_projects | low_answer_relevance | answer_relevance=0.1935; answer='Query understanding.[chunk:f3e419af52732c475590f7981355d5d0] - Query understanding from real telemetry rather than invented examples.[chunk:89cdea4df0b0fdf9121c4d14fa469c37]\n\nEvidence note: one or more cited knowledge documents are marked u' |

## Recommended improvements

1. Hybrid retrieval did not lead on Recall@5 (hybrid 0.837, dense 0.851, BM25 0.783); inspect the per-question misses before changing fusion weights.
2. Cross-encoder reranking moved Recall@5 from 0.837 to 0.739 and MRR from 0.949 to 0.854 against plain hybrid retrieval on this small, self-authored dataset. Enable it only if the gain justifies its extra latency and memory.
3. Appropriate abstention on insufficient-evidence questions is 0.400. Review the missed-abstention cases before relying on the evidence gate for questions whose answer requires admitting that a value is absent.
4. Citation correctness for hybrid is 0.611; some returned citations point outside the labeled evidence set. Inspect citation_doc_mismatch failures rather than treating citation presence as correctness.
5. Unsupported claim rate is zero for the extractive baseline because every answer sentence is copied from a cited passage. This is not evidence that an LLM answerer will be faithful; run the same metrics on real generated answers.

## Metric definitions and limits

- Retrieval metrics use unique document IDs in rank order. A document appears at the rank of its first retrieved chunk.
- Recall@K and precision@K use document-level labels; precision uses K as the denominator. NDCG@K uses grades 2 (primary) and 1 (supporting).
- Answer relevance is token F1 against a labeled reference answer. It penalizes omissions and extra unrelated text but does not understand paraphrase.
- Faithfulness is mean lexical overlap between kept answer sentences and their cited passages. It is not entailment verification.
- Citation correctness is the share of returned citations whose document is in the labeled evidence set. Citation coverage is cited sentences divided by sentences selected by the extractive answerer.
- Unsupported claim rate is the share of kept claims with lexical support below the configured threshold. The extractive answerer copies cited sentences, so a zero value is expected and is not evidence about LLM faithfulness.
- Appropriate abstention accepts an `insufficient_evidence` status or explicit absence language. It is cue-based, not entailment.
- The dataset has 23 questions. Small slices make differences noisy, and the labels are document-level rather than sentence-level gold citations.
