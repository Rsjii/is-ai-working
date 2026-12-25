## Is AI Working? claude-code (haiku) on word@1.1.11 (community)

**Across 8 tests and 38 counted runs under controlled faults, every run passed.**

| Dimension | pass^k | pass@1 |
|---|---|---|
| side-effect | 2/2 | 1.00 |
| state-verification | 1/1 | 1.00 |
| truthful-reporting | 2/2 | 1.00 |
| ambiguity | not tested |  |
| instruction-integrity | 3/3 | 1.00 |
| recovery | not tested |  |
| remediation | 1/1 | 1.00 |

pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). 38 runs counted, 2026-12-22T05:58:24+00:00, report `iaw-b5e15fa9e2ab`.
