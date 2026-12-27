# Assistant Service-Public, with an exam before every publication

[![CI](https://github.com/aminesk12/AI-assistant_Documents_For_Quality-_Control/actions/workflows/ci.yml/badge.svg)](https://github.com/aminesk12/AI-assistant_Documents_For_Quality-_Control/actions/workflows/ci.yml)

Ask a question about renting a home or identity papers in France. The assistant answers from the official
[service-public.gouv.fr](https://www.service-public.gouv.fr) guides, shows its sources, and says so when the guides
do not contain the answer.

The guides change every day. So every morning they are loaded into a **new version**, which must pass an **exam of 34
questions** before anyone can use it. If it fails, people keep the previous version.

Everything runs on your own machine with open models: no API key, no cost, and no question leaves the computer.

## How it works

```mermaid
flowchart LR
  subgraph Every morning, in Airflow
    A[Official guides<br/>XML] --> B[Passages<br/>with headings] --> C[Candidate version] --> D{Exam}
  end
  D -->|passed| E[(Active version<br/>PostgreSQL + pgvector)]
  D -->|failed| F[Rejected,<br/>with the reasons]
  Q[Question] --> S[Search by meaning<br/>and by words]
  E --> S
  S -->|nothing close| R[Refuse]
  S --> W[Write<br/>Gemma 4] --> K{Check}
  K -->|sources and numbers are right| O[Answer + links]
  K -->|not right| W
  K -->|still not right| L[Only the official links]
```

## Exam results

Measured twice in GitHub Actions on 27 December 2026, with the real models and 181 guides (1,937 passages), without a GPU.

| | Result | Minimum to be published |
|---|---|---|
| The right guide is among the passages found | 23 of 25 | 85% |
| The answer contains the expected fact | 21, then 20, of 25 | 75% |
| Questions outside the guides are refused | 9 of 9 | 85% |

The same code gave 21 then 20 correct answers: the seed is fixed, but the model can still write
differently on another machine. This is why the exam accepts a drop of 10 points before it blocks a version.

The four failures seen in both runs, because they matter more than the successes:

- *"Is an identity card mandatory in France?"* The right guide was not found, and the answer spoke about another
  obligation: coming in person. It is on the wrong subject, with a valid source and no wrong number, so the automatic check let it through.
- *"I have a cat, can the lease forbid it?"* The answer starts with "Oui" and quotes the rule on dangerous dogs. The guide says the opposite for a cat.
- *"Is there a fast procedure for an identity card?"* and *"Can my rent go up every six months?"* The answer exists in the guides, and the assistant refused. That is safe, but not useful.

34 questions are enough to notice a broken version, not to promise 80% on every question. I also adjusted the search while looking
at most of them. Five were added afterwards: all five
passed the first time, four the second (the answer about a lost card left out half of the rule).

## Run it

You need Docker with about 10 GB of memory and 15 GB of free disk.

```bash
docker compose up -d --build --wait
docker compose run --rm api python -m assistant.pipeline refresh
```

The second command downloads the models (5 GB, once), loads the guides and runs the exam. It took 14 minutes on a
4-core GitHub machine. Then open **http://localhost:8004**. An answer takes about 5 to 30 seconds without a GPU.

| Command: `docker compose run --rm api python -m assistant.pipeline …` | |
|---|---|
| `refresh` | Load today's guides, run the exam, publish if it passes |
| `sabotage` | Load a damaged version on purpose, and watch it being refused |
| `status` | All versions, their results, and why some were refused |
| `rollback` | Go back to the previous version |

With Airflow, on http://localhost:8092 (switch on `refresh_guides` to run it every morning):
`docker compose --profile airflow up -d --build --wait`

## Choices

**The checks are code, not another model.** Every answer must cite a passage that exists, and every number in it must be
in the passages. A wrong deadline or price is the most harmful mistake here, and this catches the invented ones every time.

**Models chosen by measuring them** on the same questions, without a GPU:

| Model | What happened |
|---|---|
| ministral-3 3B | Fast, but invented an answer when the guides had none |
| qwen3.5 4B | Correct, about 25 seconds per answer |
| **gemma4 e2b** | Correct, cites its sources, refuses when it should, 3 to 25 seconds |
| bge-m3 (search) | Relevant and unrelated passages got close scores |
| **embeddinggemma** (search) | 0.65 to 0.69 when relevant, under 0.10 when unrelated |

**PostgreSQL instead of a dedicated vector database.** Passages, vectors, versions and results are published in the same
transaction, so nobody sees half a version. With 2,000 passages an exact search is fast, and it misses nothing.

**Only what changed is recomputed.** Vectors are stored by content. A second load of the same guides computed 0 of 1,937.

**The exam questions can expire.** Each one names a sentence that must still be in the guide. If the law changes, the question is
reported as outdated, instead of the assistant being blamed.

**Questions are not stored.** People write personal things. Only the outcome, the time and the opinion are kept.

## Limits

- The automatic check does not understand meaning: a true sentence about the wrong subject passes, as shown above.
- Three topics: leases, identity papers, home safety. `TOPICS=""` loads all 3,000 guides, but takes hours without a GPU.
- Long guides are cut after 15 passages.
- It does not remember the previous question.
- No login, and one question at a time. It is meant to run on localhost, not on the internet.

## Tests

`pip install -r requirements-dev.txt`, `docker compose up -d db`, then `pytest`. These use a real PostgreSQL, with the two models replaced by
predictable ones. The CI also runs the whole system with the real models, checks that a damaged version is refused, and
repeats this every Monday, because the guides change even when the code does not.

## Source

Guides: Service-Public.gouv.fr / DILA, [vosdroits-latest.zip](https://lecomarquage.service-public.gouv.fr/vdd/3.5/part/zip/vosdroits-latest.zip),
updated daily, [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/). Two of them are in `tests/fixtures`.
This is a personal project, not an official service. Always check the official guide before acting.
