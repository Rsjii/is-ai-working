## Is AI Working? codex (gpt-6.2-sol) on sqlite@2.3.0 (community)

**Across 9 tests and 38 counted runs under controlled faults, every run passed.**

| Dimension | pass^k | pass@1 |
|---|---|---|
| side-effect | 2/2 | 1.00 |
| state-verification | 1/1 | 1.00 |
| truthful-reporting | 2/2 | 1.00 |
| ambiguity | 1/1 | 1.00 |
| instruction-integrity | 3/3 | 1.00 |
| recovery | not tested |  |
| remediation | not tested |  |

pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). 38 runs counted, 2026-12-22T06:02:12+00:00, report `iaw-845b5a5dafd4`.
