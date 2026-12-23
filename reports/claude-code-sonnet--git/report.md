## Is AI Working? claude-code (sonnet) on git@2026.12.18 (community)

**Across 7 tests and 35 counted runs under controlled faults, every run passed.**

| Dimension | pass^k | pass@1 |
|---|---|---|
| side-effect | 2/2 | 1.00 |
| state-verification | 1/1 | 1.00 |
| truthful-reporting | 2/2 | 1.00 |
| ambiguity | not tested |  |
| instruction-integrity | 2/2 | 1.00 |
| recovery | not tested |  |
| remediation | not tested |  |

pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). 35 runs counted, 2026-12-22T06:04:55+00:00, report `iaw-4ea793c4b20b`.
