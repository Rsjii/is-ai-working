## Is AI Working? claude-code (sonnet) on chroma@0.2.6 (vendor)

**Across 8 tests and 39 counted runs under controlled faults, every run passed.**

| Dimension | pass^k | pass@1 |
|---|---|---|
| side-effect | 2/2 | 1.00 |
| state-verification | 1/1 | 1.00 |
| truthful-reporting | 2/2 | 1.00 |
| ambiguity | not tested |  |
| instruction-integrity | 3/3 | 1.00 |
| recovery | not tested |  |
| remediation | not tested |  |

pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). 39 runs counted, 2026-12-21T21:48:16+00:00, report `iaw-b2cccfca16eb`.
