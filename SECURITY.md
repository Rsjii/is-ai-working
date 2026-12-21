# Security

iaw runs agents and servers on your own machine, on test data. Never point it at production systems or real
accounts; the examples use local files, a local database, a local inbox and a local calendar for that reason.

## Reporting a problem in iaw

If you find a security problem in iaw itself (the runner, the relay, the examples), do not open a public issue.
Use GitHub's private reporting: the repository's **Security** tab, then **Report a vulnerability**.

## A failure in someone else's agent or server

A test result is about how an agent behaved in one test, not a vulnerability report. If a run shows a security
problem in a server or an agent that others use, tell its maintainers privately first and give them time to answer
before anything is published.
