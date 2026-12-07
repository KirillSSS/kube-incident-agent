# Resource accounting

The [attempt table](data/provider-attempts.csv) records actual diagnostic request estimates, caps, provider-reported usage, status and response time. The [diagnostic table](data/diagnostics.csv) rolls up reported subtotals and identifies attempts with missing input or output. A response without reported usage and an uncertain delivery retain the full local reservation. Reasoning and cache subtotals remain components of the provider-reported counters. Recovery and operator handling time are separate from diagnostic and planning processing.

The prospective local reserves are USD 0.645 per Sol diagnostic slot, USD 0.2224 per Qwen diagnostic slot and USD 0.022 per Planner slot. The full Groq design reserves USD 5.7824 for diagnostics plus USD 0.352 for Planner slots. The USD 6.1344 maximum exposure exceeds the USD 5 local allowance. OpenAI's USD 21.93 maximum exposure exceeds the USD 9.83 local allowance. Admit matched pairs incrementally against conservative held and reconciled utilization. Independently verified billing and effective account-level quota were unavailable from metadata. [OpenAI Standard pricing](https://developers.openai.com/api/docs/pricing) · [Groq supported models and pricing](https://console.groq.com/docs/models)

## Day 1.14 receipt reconciliation

OpenAI reported 10,757 input and 2,179 completion tokens, for 12,936 input-plus-completion tokens. Of the input, 4,674 were cache reads and 6,074 were identified as cache writes. A display that also added that write subtotal would yield 19,010. This is a numerical hypothesis for dashboard reconciliation. A published definition or an independently reconciled billing record would be needed to confirm it. The receipt counts and subtotal relationships are preserved. For Day 1.14, the combined estimates were USD 0.043131 under 30-minute cache writes and USD 0.058316 under 12-hour writes. [Day 1.14 accounting](../../T05_2_VERIFICATION.md#day-114-integrated-live-acceptance)

Quality-adjusted efficiency depends on independent semantic ratings. For any partial dataset, report known usage and retained reservations alongside counts with unreconciled usage.

## Measured core consumption

The 16 formal Sol core slots consumed 59 confirmed posts, 252,714 reported input tokens and 38,562 completion tokens. Median per-request estimate-to-reported-input ratios were 2.26 for B1 and 2.46 for C1. The input estimator is the budgeting signal. Reported tokens are the consumption measure. The review should account for early correction exhaustion when comparing total resources. [Attempt receipts](data/provider-attempts.csv) · [Technical results](TECHNICAL_RESULTS.md)

The eight core Planner responses report 42,713 input and 10,706 completion tokens, including 7,278 reasoning tokens. Median provider duration was 3.55 seconds. Uncached list-price estimate is USD 0.076994. The two Qwen High development HTTP 400 bodies omitted usage, so the two development reservations totaling USD 0.4448 remain held for local accounting. The separately approved Planner ran successfully and its consumption is accounted separately. [Recommendation ledger](data/recommendations.csv) · [Expenditure data](data/expenditure.csv)

## Dashboard reconciliation on December 7

| Scope | Requests | Input | Completion | Total |
| --- | ---: | ---: | ---: | ---: |
| Day 1.15 Sol development receipts | 10 | 51,467 | 8,367 | 59,834 |
| Day 1.15 Sol formal receipts | 118 | 504,361 | 77,247 | 581,608 |
| Day 1.15 Sol total | 128 | 555,828 | 85,614 | 641,442 |
| Historical Day 1.14 Sol receipts | 3 | 10,757 | 2,179 | 12,936 |
| Day 1.15 plus Day 1.14 | 131 | 566,585 | 87,793 | 654,378 |
| Owner-observed OpenAI Analytics selected date | 131 | 566,585 | 87,793 | 654,378 |

The identical aggregate and the 311,220 / 566,585 = 54.93% cached-input ratio are consistent with those historical receipts being present in the selected-date Analytics scope. Conditional 30-minute list pricing across those receipts gives USD 1.547268, consistent with the displayed USD 1.55 after rounding. This reconciles arithmetic while leaving the dashboard's billing and cache metric definitions unverified. Exact per-request provider acceptance and journal timestamps are retained in private custody. The Home view uses a trailing 24-hour window and displays 147 requests, 612,205 tokens, 53.1% cache hit rate and USD 1.70 cumulative project expenditure. Its request count is 16 higher and its token count 42,173 lower than Analytics. A common request roster, timestamp attribution and metric definitions were unavailable. No adjustment to the receipts was made.

Day 1.15 OpenAI conservative accounting is USD 3.635280. Conditional estimates for the task are USD 1.509808 and USD 2.132053 under 30-minute and 12-hour cache-write pricing. The original task ceiling leaves USD 6.194720 locally. The owner-observed USD 8.30 credit is an independent current constraint. No Sol assignments remained at resumption, so there were zero further OpenAI POSTs.

Groq's visible peak of eight HTTP 200 responses and approximately 42.7K input and 10.7K completion match the scale and count of Planner R1's 42,713 and 10,706 receipt tokens. Earlier HTTP 400 observations are consistent with the two Qwen High development errors; dashboard attribution remains unverified. The seven R3 Planner responses separately report 34,022 input, 9,283 completion and 6,455 reasoning, for USD 0.064350 estimated. Together Planner used 15 confirmed POSTs and USD 0.141344 estimated. Qwen High development has four responses with reported usage and two with unknown usage. Retaining both full diagnostic reservations gives combined Groq conservative accounting of approximately USD 0.58615. No financial or quota interruption occurred.
