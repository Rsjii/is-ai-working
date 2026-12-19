# Contributing

## Ways in

| | What it takes |
|---|---|
| **A case** | What you built, whether it works, where it got stuck |
| **Feedback** | One line we got wrong |
| **A talk** | Ten minutes, recorded: one system, one thing that broke, how you fixed it. You approve it before it is published |
| **A test or a fix** | One small file for one situation |
| **A part** | You look after one part: its cases, its tests, the people who bring them. Your name is on top of the page |

Use **Issues → New issue → Join** for the last four.

## Add a case without code

Open an issue and choose **Add a case**. We turn it into a page, show it to you, and credit you the way you asked.

## Add a case by pull request

1. Copy `cases/_TEMPLATE.md` to `cases/your-case.md` and fill it in.
2. Run `python scripts/build.py`. It checks the file and updates the tables. Python 3.11 or newer, nothing to install.
3. Add your name to `CONTRIBUTORS.md`.

## Add a situation

A situation recreates one case so anyone can run it on their own AI.

1. Copy `situations/_TEMPLATE.toml` to `situations/<part>/<failure>/<name>.toml` and fill it in. Give it the next
   free code (`IAW-0007`, `IAW-0008` …). A code is never changed or reused, so people can name the test anywhere.
2. Write the fix in `fixes/`, and add the fix to `iaw/samples/fixed.py`.
3. Run `python -m iaw validate` and `python -m unittest discover tests`.

The test asks one thing of every situation: it **fails** on `iaw/samples/weak.py` and **passes** on
`iaw/samples/fixed.py`. That shows it catches the mistake and that the fix works. Two people other than the author
then check the right answer and add their names to `reviewed_by`. Your name goes in the release notes.

A situation nobody has reported yet has `source = "none yet"`. It is an open call for a real case.

## Rules

- **A source for every claim.** Your own experience counts: mark it `first-hand` and link the issue where you told it.
- **Say who measured it.** A company's own number is `company-reported`.
- **No result to show means "Not proven".** That is not an insult.
- **About systems, not people.** No mocking, no private data, no client names without permission, nothing under NDA.
- **Verdicts are not for sale,** and they change when better evidence arrives.

To remove your name or your case, open an issue and we will take it down.
