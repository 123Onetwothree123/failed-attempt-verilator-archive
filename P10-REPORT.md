# P10 report: calibrated cost model and compile-time autotune

Date: 2026-12-06. Owner: P10 lead. Base: master `e06d445` (P7 frozen:
g192, maskor, lazy-pre, commit-changed). Worktree
`/home/abc/gsim-sv-proto-p10`, branch `p10`.

Status: in progress.  This report is filled after the primary and variant
autotune runs; the model section is final.

## 1. Model

Per-step time fitted by NNLS over 25 measured 200k-prefix points (9 P7
fusion, 8 group caps, 8 codegen levers):

| term | coefficient |
|---|---:|
| constant | 2.298 us/step |
| `c_op` (A) | 0.0167 ns/op |
| `c_check` (checks) | 0.3591 ns/check |
| `c_commit` (commits) | 0.5631 ns/commit |
| `c_call` (calls) | 0.1819 ns/call |

Fit quality: train RMSE 2.7%, max 10.6% (b8f4, a known prefix-vs-full
outlier).  Six-point holdout (g160, g256, m32, b8f4, lazy-off, chunk16):
mean absolute error 2.3%, max 3.8%, all within 20%.  Holdout top-1 misses
(chunk16 is only 0.05% from default), top-2 hits.  Full-set ranking: measured
best b4f8, predicted best b4f4, top-2 hit.

The constant is the dominant term on this design (2.3 of 2.7 us/step); the
variable terms move by only 5-15% across the feasible grid.  This is why the
model is a ranker, not an absolute predictor, and why the prefix measurement
remains the primary screen.

## 2. Autotune

(filled after runs)

## 3. Validation gate

(filled after runs)

## 4. Cache, budget, failure modes

(filled after runs)

## 5. Branch and commits

(filled after runs)
