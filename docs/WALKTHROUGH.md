# Walkthrough notes

For a 15 to 20 minute walkthrough. Say it in your own words, and open each file named here beforehand so you can explain it without notes.

## Three lines on what was built

> Dobara gives rejected health insurance claims a second look. It checks every reason and clause in the rejection letter against the customer's own policy and IRDAI's rules, using a trained classifier, clause retrieval and a deterministic rule engine.
> It says plainly when the insurer is right. When it is not, it writes an appeal in which every statement links to evidence and is machine-checked.
> FastAPI, ONNX embeddings and React in one container that fits in 512 MB and works without an API key.

## Script

**0:00 to 2:00, the problem.** A family gets a letter saying "not admissible under clause 4.3". They cannot tell whether 4.3 says that. The answer sits in a long policy and two sets of rules.

**2:00 to 7:00, the demo.**
1. Home page, then *Open the full result*. The letter cites 4.3 for cataract. Open the green slip: 4.3 is about the first 30 days, and cataract is in 4.2.
2. Click a finding and show the matching passage light up in the letter.
3. Show the cover timeline: 31 months against a 24-month wait.
4. *Correct this*: change the cover start to 1 January 2026 and save. The verdict changes, because the wait was then still running. Change it back.
5. *Appeal letter*: add "You owe me Rs 9,50,000 under Regulation 88". Save. The checker flags it.
6. *Where to send it*: enter a complaint date and show the deadlines.
7. Open the *Nose surgery* sample. The insurer is right, and Dobara says so. This is the most important screen.

**7:00 to 12:00, the code.** Follow one letter through `engine/pipeline.py`:
- `ingest/clauses.py`: how a PDF becomes numbered clauses
- `ml/grounds.py`: embedding plus classifier
- `engine/audit.py`: how a wrong citation is spotted
- `engine/rules.py`: the moratorium rule
- `engine/verify.py`: the checker

**12:00 to 15:00, the numbers.** Open *How it works*. Explain the baseline, the small test set and the interval, and that the data is synthetic.

**15:00 to 18:00, what broke** (next section). **18:00 to 20:00, where AI helped, and what comes next.**

## What broke, and how it was fixed

| Problem | Fix |
|---|---|
| Clause search found the right clause only about half the time, because every clause in a policy sounds alike. | Re-rank by how much each clause belongs to the predicted reason. |
| The first clause-search score, 92.3%, was too good. The test handed the matcher the correct reason, while the live app has to predict it. | Scored it the way the app runs: 83.1%, and 2 of 61 correct citations wrongly flagged. The lower numbers are published. |
| A heading, "4.3 30-Day Waiting Period", was merged into clause 4.2, because a line starting with a number looks like running text. | Changed the heading rule and added a test. |
| Opening a case blanked the whole app. `window.scrollTo` returns a promise in newer browsers, and React ran it as a cleanup function. | Wrapped the effect in braces and added an error boundary. |
| Recording the date of a complaint rebuilt the appeal and wiped the user's edits. | Complaint dates now only move deadlines. Covered by a test. |
| PyTorch would not fit in 512 MB. | ONNX Runtime with an int8 model. Peak memory about 300 MB with a 450-clause policy. |

## Decisions and trade-offs

- **Rules in code, not in a prompt.** "Is 59 months and 30 days more than 60 months?" must have one answer. A model reads language, and code decides.
- **A small classifier, not only an LLM.** Free to run, fast, testable and private. The cost is that it knows only 12 reasons and needs labelled data.
- **"Unclear" is an allowed answer.** Wrongly accusing an insurer hurts the user's credibility, so there is a gap between "supports" and "mismatch".
- **SQLite with expiry.** The data is medical and short-lived. A larger service would need Postgres and accounts.

## Likely questions

**Why not send everything to an LLM?** It can invent clauses and misjudge dates, and the user cannot tell. Here it is optional, and its output must pass the same checks.

**How do you stop hallucination?** Facts need a quote found in the letter. Drafts are rejected if a figure, date or source is not in the evidence. The limit: a false claim with no figure, date or rule gets through.

**How good is the classifier really?** 90.9% on 77 synthetic sentences, with a 95% interval of 82 to 96. I would expect less on real letters, and the first next step is to collect some with consent.

**How did you keep the test set clean?** The first test set influenced a change, so it became the development set. A new one was written and the classifier was scored on it after it was frozen. The clause-search score was later corrected because the test was wrong, not to raise the number.

**What if the policy is badly formatted?** It warns when it finds few clauses, and says so when it finds none. Tables and two-column layouts are a known weak spot.

**Prompt injection in an uploaded letter?** Uploaded text is marked as data, the model has no tools, and its output is checked. The worst likely case is a poor draft that the checker rejects.

**How would it scale?** Processing is one job at a time by design on a small server. Next would be a job queue, several workers and Postgres.

**What next?** Real letters with consent, a lawyer's review of the rules, Hindi and other languages, and an Ombudsman complaint form.

## Where AI helped

Be open about this. Claude Code wrote most of the code, the training sentences, the tests and these notes. Before the walkthrough, read `engine/audit.py`, `engine/rules.py` and `engine/verify.py` line by line, change something small yourself, and be ready to say why each part is there.
