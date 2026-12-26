# दोबारा Dobara

**A second look at a rejected health insurance claim.**

Upload the insurer's rejection letter and your policy. Dobara checks each reason the insurer gives against your own policy and IRDAI's rules, tells you honestly whether it holds up, writes an appeal in which every statement points to its evidence, and works out where to send it and by when.

**Live app:** <https://dobara-ou4j.onrender.com> (free hosting: after a quiet spell the first visit takes about a minute to wake)

![Home page: a rejection letter with Dobara's notes on it](docs/images/home.jpg)

## The problem

Press coverage of IRDAI's 2024-25 annual report puts health claims repudiated at about Rs 11,412 crore in one year, with another Rs 18,521 crore disallowed under policy terms ([Business Upturn](https://www.businessupturn.com/sectors/health/indias-health-insurance-claim-rejection-crisis-rs-30000-crore-denied-in-one-year-and-irdai-is-finally-cracking-down)). We cite the press here because we did not check these figures in the report itself.

A family that gets one of these letters has to answer three hard questions:

1. Does the clause the insurer cites say what the letter claims?
2. Is the insurer allowed to refuse for this reason at all?
3. If not, what do I write, to whom, and by what date?

The answers are public, but they are spread over a 40-page policy, an IRDAI circular and the Insurance Ombudsman Rules.

## What it does

| Step | What you see |
|---|---|
| **Reads the letter** | Finds the reasons, clauses, dates and amounts, and highlights them in the letter. You can correct anything. |
| **Audits the citation** | Compares the reason with every clause in your policy. Says so when the insurer cites a clause that is about something else, and names the one that fits. |
| **Tests the rules** | Works out waiting periods, the 60-month moratorium, grace periods and process duties in ordinary code. |
| **Gives a verdict** | Strong, worth contesting, needs one more detail, or *the insurer looks right*. |
| **Writes the appeal** | An editable letter. Every paragraph links to its evidence, and your edits are checked too. Exports to Word. |
| **Plans the route** | Insurer, then Insurance Ombudsman, with dates for your case. |
| **Answers questions** | From your policy and the rules only. Meant to refuse when neither covers it. |

![Result page: the letter on the left, findings with their evidence on the right](docs/images/result.jpg)
![Appeal page: an editable letter with evidence under each paragraph](docs/images/appeal.jpg)

## Architecture

```mermaid
flowchart LR
  L[Rejection letter] --> R[Read text]
  P[Policy PDF] --> C[Split into clauses]
  R --> F[Facts: dates, amounts]
  R --> G[Reason classifier]
  C --> E[Clause embeddings]
  G --> A[Citation audit]
  E --> A
  F --> U[Rule engine]
  A --> U
  K[(21 provisions<br/>IRDAI, Ombudsman)] --> U
  U --> V[Verdict and findings]
  V --> D[Appeal draft]
  D --> X[Evidence checker]
  X --> W[Editor and Word file]
```

One container: FastAPI serves the JSON API and the built React app. Cases live in SQLite under unguessable ids and expire after 24 hours.

```
backend/app/ingest/    PDF text, clause splitting
backend/app/ml/        embeddings, reason classifier, retrieval
backend/app/engine/    facts, citation audit, rules, route, draft, checker, Q&A, Claude
backend/ml/            training data, training and evaluation scripts
frontend/src/          React app
```

### Where the AI is, and where it is not

- **Learned:** sentence embeddings (`bge-small-en-v1.5`, int8, on ONNX Runtime) feed a logistic regression classifier trained for this project on 256 labelled sentences. It sorts a sentence into one of 12 rejection reasons, or none. The predicted reason then re-ranks clause search.
- **Not learned:** dates, waiting periods, limits, the verdict and deadlines. These must be right and repeatable, so they are plain, tested code.
- **Optional Claude (`claude-opus-5-6`):** with an API key, it reads scans and photos, helps with untidy letters, and improves the wording of the appeal and answers. Its output is never trusted directly. Extracted facts need a quote that exists in the letter, and a draft that fails the evidence checker is thrown away in favour of the rule-written one.

Without a key everything works except reading scans and photos.

## Measured results

Produced by `python -m ml.evaluate` on sentences kept out of training, and shown in the app under *How it works*.

| Test | Dobara | Comparison |
|---|---|---|
| Reason classification, 77 sentences, 13 classes | **90.9%** (95% interval 82 to 96) | TF-IDF baseline 76.6% |
| Right clause ranked first, 65 reasons, 45 clauses | **83.1%** (72 to 90) | hybrid search 52.3%, BM25 41.5% |
| Correct citations wrongly flagged | **2 of 61** | |
| Wrong citations caught | **90.6%** | 6.5% "unclear", 2.9% missed |
| Tampered letters caught by the checker | **77 of 77** | 0 of 22 good paragraphs flagged |
| Off-topic questions refused | **6 of 8** | the weakest result |

Read these with care:

- **The data is synthetic.** Training and test sentences were written with AI help to sound like real letters. We had no real rejection letters. Expect lower scores on real ones.
- Clause search was measured on one fictional sample policy.
- The checker was tested on the kinds of error it was built to catch. It cannot catch a false claim that contains no figure, date or rule.
- The Claude path is tested with stand-in responses only. It has not been run against the live API.

## Run it locally

Needs Python 3.12 and Node 22 or later.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m app.ml.embedder        # downloads the 34 MB embedding model once

cd ../frontend
npm ci && npm run build

cd ../backend
uvicorn app.main:app --port 8000
```

Open <http://localhost:8000>. For live reload, also run `npm run dev` in `frontend/` and open port 5173. Or use Docker: `docker build -t dobara . && docker run -p 8000:8000 dobara`.

```bash
pytest                    # tests
ruff check .              # lint
python -m ml.train        # retrain the classifier
python -m ml.evaluate     # reproduce the table above
```

## Environment variables

All are optional. Copy `.env.example` to `.env`.

| Name | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Turns on Claude. Stays on the server and is never sent to the browser. |
| `DOBARA_LLM_MODEL` | `claude-opus-5-6` | Which Claude model to use |
| `DOBARA_DB_PATH` | `backend/dobara.db` | SQLite file |
| `DOBARA_CASE_TTL_HOURS` | `24` | When cases are deleted |
| `DOBARA_MAX_UPLOAD_MB` | `10` | Size limit for each file |
| `DOBARA_RATE_LIMIT_PER_MINUTE` | `20` | Changes allowed per visitor per minute |

## Deploy

`render.yaml` describes a free Render web service. In Render choose **New, Blueprint** and pick this repository. The free plan sleeps after 15 minutes without visitors, and the first visit then takes about a minute.

## Privacy and security

- No account. Cases are deleted after 24 hours or at once with the delete button, and letters are never logged.
- Anyone with a case link can open it. Ids are 144-bit random values.
- With a Claude key set, the text of uploaded letters is sent to Anthropic.
- Uploaded text is treated as data. Model output passes the same checks as everything else.
- Upload size and page limits, rate limiting and a strict content security policy.

## Limits

- Information, not legal advice.
- The rules are as we read them on 26 December 2026. Provisions known only from secondary reports are marked in the app. Press reports mention a newer health master circular whose text we could not find.
- It does not judge medical necessity. It asks for the treating doctor's certificate.
- English only.

## Sources and licences

IRDAI Master Circular on Health Insurance Business (29 May 2024). Insurance Ombudsman Rules 2017, as amended to 9 November 2023. Embedding model [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT). Fonts: Anek and Source Serif 4 (SIL Open Font License). The sample insurer, people and letters are fictional.

Built with the help of Claude Code.
