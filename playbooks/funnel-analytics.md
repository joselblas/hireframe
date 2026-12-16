# Funnel analytics

Goal: use the tracker to decide where effort pays off, instead of guessing.

## When to run

- After about 20 submitted applications, then every one to two weeks.
- Whenever the person asks "is this working?" or wants to change strategy.

## How

```
python3 scripts/funnel.py tracker.csv
```

The script prints a markdown report. Read it, then write a short interpretation in `reports/funnel-YYYY-MM-DD.md`.

## What it reports

- Counts by stage using cumulative historical milestones: found, gated out, applied (sent), inbound opportunities (when present), responded, interview or offer, and offer.
- **Current state vs historical milestones:** Operational views use current `status`/`outcome`/`date_outcome`. Funnel analytics use cumulative milestones (`reached_response`, `date_responded`, `reached_interview`, `date_interview`, `reached_offer`, `date_offer`; `1` or empty, optional `YYYY-MM-DD` dates where empty means unknown). Once an application reaches a response, interview, or offer, subsequent `rejected`, `withdrawn`, `closed`, or `no-response` updates do not erase that milestone.
- **Inbound vs sent:** Inbound recruiter/company opportunities without a submitted application count in responses/interviews/offers without inflating Applications sent.
- **Compatibility:** Older `tracker.csv` files without milestone columns remain supported.
- Gate failures by reason (geo, language, onsite, closed). This tells you where the source of listings is weak.
- Response rate and median days to outcome (using `date_responded` when available, else `date_outcome`), by source.
- Outcomes by fit score band, to test whether the score predicts anything.
- Applications with no outcome after 14 and 30 days (candidates for a follow-up).

## How to read it

- Be careful with small numbers. Under about 30 applications in a bucket, treat differences as hints, not findings. Say so in the report.
- "No response" and "automatic rejection in under a day" are different signals. The second suggests a filter, not a person.
- If gate failures are high for one source, stop using that source or add a filter. Do not keep paying the cost.
- If score band does not predict outcomes, say so. It may mean the rubric is wrong, or the sample is too small. Do not defend the rubric.
- If response is low everywhere, look at the CV and the targeting before blaming the channel. Compare a few tailored CVs against the postings they were for.
- If response stays near zero after 50 or more applications, change the pool and the channel before the price. Check where the interviews you did get came from (often a recruiter or a contact, not a form).
- Before suggesting a lower salary, check public pay data for the country and role. Name the range and the source.

## After the report

Run the two loops in `reminders.md`: propose small, evidenced edits to the person's notes, profile or playbooks (they say yes or no to each), and a new search map if `career-context.md` changed. If the week was rough, offer a perspective moment (`perspective.md`), asking first.

## Report format

1. Headline: one sentence.
2. Three findings, each with the number behind it and how sure we are.
3. One change to try next, and how we will know if it worked.
4. What we did not measure.

Do not turn weak signals into advice. Honest uncertainty is part of the report.
