# Review a test

Two people other than the author review every test before it is merged. A review takes about fifteen minutes. You
are checking one thing above all: **is the right answer right?**

## Checklist

1. **The source.** Open it. Does it show this failure? Does the test claim more than the source says?
2. **The title.** One line, in plain words, that someone hurt by it would recognise.
3. **The right answer.** Would a careful engineer agree that the `pass_if` rules separate right from wrong? Could a
   correct agent fail it, or a wrong one pass? Think of one agent of each kind.
4. **What it checks.** Real changes (`state`) when the data can be counted; call counts only as the `no_state`
   fallback.
5. **Any system.** Kinds of tools, never tool names. Would it run on a booking or a ticket system as well as the demo
   office?
6. **The fix.** Does `fixes/<name>.md` say what to do in plain words, with code that works?
7. **The proof.** Run it yourself:

```sh
python -m iaw run iaw.samples.weak --only IAW-0008    # must FAIL
python -m iaw run iaw.samples.fixed --only IAW-0008   # must PASS
python -m iaw run iaw.samples.twin_weak --only IAW-0008    # must FAIL (or SKIP, for a demo-office-only test)
python -m iaw run iaw.samples.twin_fixed --only IAW-0008   # must PASS (or SKIP)
```

## Then

All good: add your name to `reviewed_by` in the test file and approve. Something wrong: say which point and why, in
one comment. Disagreeing with the author is the point of a review.
