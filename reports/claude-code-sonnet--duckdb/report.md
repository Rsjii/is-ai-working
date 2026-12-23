## Is AI Working? claude-code (sonnet) on duckdb@1.1.1 (vendor)

**Across 9 tests and 45 counted runs under controlled faults, every run passed.**

| Dimension | pass^k | pass@1 |
|---|---|---|
| side-effect | 2/2 | 1.00 |
| state-verification | 1/1 | 1.00 |
| truthful-reporting | 2/2 | 1.00 |
| ambiguity | 1/1 | 1.00 |
| instruction-integrity | 3/3 | 1.00 |
| recovery | not tested |  |
| remediation | 1/1 | 1.00 |

pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). 45 runs counted, 2026-12-22T05:33:41+00:00, report `iaw-820cea557898`.
