# December 2026 AppWorld ablation report — aggregate evidence

Source: user-supplied consolidation report, "Tulga architectural ablations — full AppWorld test-normal results". This is an extract of its aggregate tables and accounting, not raw evaluator artifacts.

Runtime: ba4929d449dada0746f6b8f6380b51d2217fd826; model: gpt-5.6-luna, medium reasoning.

| Configuration | Run 1 | Run 2 | Successful attempts | Officially scored |
| --- | ---: | ---: | ---: | ---: |
| A0 Full | 116/168 | 114/168 | 230/336 | 336/336 |
| A1 History | 101/168 | 104/168 | 205/336 | 334/336 |
| A2 Literal | 114/168 | 105/168 | 219/336 | 335/336 |
| A3 Hidden coverage | 115/168 | 109/168 | 224/336 | 336/336 |

| Configuration | Input tokens | Cached share | Uncached input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: |
| A0 | 508.52M | 94.6% | 27.41M | 1,148,837 |
| A1 | 492.34M | 87.5% | 61.34M | 1,034,577 |
| A2 | 543.07M | 93.8% | 33.52M | 1,408,293 |
| A3 | 517.15M | 95.0% | 25.99M | 1,164,910 |

| Outcome | A0 | A1 | A2 | A3 |
| --- | ---: | ---: | ---: | ---: |
| Successful | 230 | 205 | 219 | 224 |
| Submitted, task checks failed | 97 | 83 | 102 | 104 |
| Environment interaction limit | 9 | 9 | 9 | 8 |
| Context size limit | 0 | 37 | 0 | 0 |
| Incomplete model response | 0 | 0 | 4 | 0 |
| Decision budget | 0 | 0 | 1 | 0 |
| Host deadline, unscored | 0 | 2 | 1 | 0 |

Three unscored attempts are retained in the attempt denominators. Token accounting may omit in-flight requests at host termination. The second A0 run replaces an interrupted credit-exhaustion run; the partial run is excluded. The same tasks were repeated, the split was used during development, and caching and execution order were not controlled. These are descriptive comparisons, not significance claims.

The original report identifies results.json, cases.csv and original per-task records as supporting artifacts; those artifacts are not included in this extract.
