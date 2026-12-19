# Cross-encoder reranking improves screening accuracy (synthetic source excerpt)

This synthetic abstract describes R2. On a small corpus of 5,000 English
abstracts, a BM25 first stage followed by a cross-encoder reranker improved
screening F1 over the BM25 baseline by 12 points on the same corpus.

Limitations reported by the authors: single domain and English only. The work
does not test a hybrid sparse+dense first stage and does not release labels.
