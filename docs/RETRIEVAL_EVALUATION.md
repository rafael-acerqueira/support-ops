# Manual Retrieval Evaluation

Use the active, indexed versions of Refund Policy (v2), Account Access and
Recovery Policy, Enterprise SLA, and Security Escalation Policy. Record the
active corpus, embedding model, and similarity cutoff before the run. Keep
them fixed across both modes.

Create one ticket per row. Use the case ID as the ticket ID, a fictional
customer, and Normal priority. Reuse those tickets in both runs.

| ID     | Plan       | Area     | Subject                           | Description                                                                                         | Expected first source and passage                                                                                      |
| ------ | ---------- | -------- | --------------------------------- | --------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| RET-01 | Pro        | Billing  | Refund after renewal              | Our subscription renewed 20 days ago. Can we still request a refund?                                | Refund Policy v2: Pro customers can request refunds within 30 days.                                                    |
| RET-02 | Starter    | Billing  | Refund window for Starter         | I was charged 16 days ago. Am I still within the Starter refund window?                             | Refund Policy v2: Starter customers have 14 days to request a refund.                                                  |
| RET-03 | Pro        | Billing  | Same invoice charged twice        | The same invoice appears twice on my card. What details do you need from me?                        | Refund Policy v2: Ask for invoice ID, billing period, and affected account email.                                      |
| RET-04 | Enterprise | Security | SSO blocks several users          | Several teammates cannot sign in after an SSO change. What information would help you troubleshoot? | Account Access and Recovery Policy: Collect account email, timestamps, errors, and screenshots or logs as appropriate. |
| RET-05 | Enterprise | Support  | First response target             | What is the first-response target for our Enterprise support tickets?                               | Enterprise SLA: First response within 4 business hours.                                                                |
| RET-06 | Enterprise | Security | Admin credentials may have leaked | We think an admin credential was exposed. Which team handles the report and how urgent is it?       | Security Escalation Policy: Escalate to Security and treat Enterprise security issues as Critical.                     |
| RET-07 | Pro        | API      | Webhook signature format          | Which header carries webhook signatures, and which algorithm should we use to verify them?          | No sources, assuming the active corpus has no applicable webhook documentation.                                        |

## Run and Record

1. Set `KNOWLEDGE_RERANKING_ENABLED=false`, restart the API, and generate a
   fresh suggestion for each ticket. Record the ordered sources with their
   versions and match scores.
2. Set `KNOWLEDGE_RERANKING_ENABLED=true`, restart the API, and repeat for the
   same tickets. Keep the similarity cutoff unchanged.
3. Grade the expected passage as **First**, **Lower**, or **Missing** from the
   displayed sources. For RET-07, record **Empty** or **Unexpected sources**.
   Compare the number of First results across RET-01 through RET-06 and report
   RET-07 separately. Grade the sources based on the passage they contain.

| ID     | Vector only                                                          | With reranking                 |
| ------ | -------------------------------------------------------------------- | ------------------------------ |
| RET-01 | First: Pro Refund Deadline v1 (68%)                                  | First (same order)             |
| RET-02 | First: Refund Policy v2 (62%)                                        | First (same order)             |
| RET-03 | Missing (no sources)                                                 | Missing (no sources)           |
| RET-04 | First: Account Policy v2 (58%)                                       | First (same order)             |
| RET-05 | First: Enterprise SLA v1 (56%)                                       | First (same order)             |
| RET-06 | Security Escalation Policy v1 ranked third (52%); passage unverified | Same order; passage unverified |
| RET-07 | Empty                                                                | Empty                          |

Both modes produced the same source order across all seven tickets, with four
confirmed first-place matches across RET-01 through RET-06.

### RET-03 Cutoff Diagnostic

Run RET-03 again with reranking disabled and a temporary similarity cutoff of
0.25. Record the position and displayed match score if Refund Policy v2
returns the passage requesting the invoice ID, billing period, and affected
account email. Otherwise, record that the expected passage is still absent.
Keep this result separate from the comparison above and restore the original
cutoff afterward.

With reranking disabled and the cutoff set to 0.25, RET-03 returned:

1. Refund Policy v2 (45%)
2. Pro Refund Deadline v1 (36%)
3. General Refund Guidance v1 (35%)

Result: **First** at the 0.25 cutoff. The full chunk from Refund Policy v2
asks for the invoice ID, billing period, and affected account email.
RET-03 remains **Missing** in both runs of the main comparison.

## Cross-Encoder Experiment

Model: `cross-encoder/ms-marco-MiniLM-L6-v2`.

The ticket initially used for the security comparison had the subject
`First response target` and asked about the Enterprise first-response SLA.
Treat the observations below as an SLA run. RET-08 is the verified security case.

| SLA run mode          | Sources in order (vector match)                                                       | Draft                                                                                  |
| --------------------- | ------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| `none`                | Enterprise SLA v1 (59%), Account Policy v2 (54%), Security Escalation Policy v1 (52%) | Cites the four-business-hour SLA. Omits Security escalation and Critical priority.     |
| `cross_encoder`       | Enterprise SLA v1 (59%), Support Escalation Policy v1 (50%), Account Policy v2 (54%)  | Cites the SLA and mentions Security escalation conditionally. Omits Critical priority. |
| `cross_encoder` (BGE) | Enterprise SLA, Account Policy, Support Escalation Policy                             | Cites the four-business-hour SLA.                                                      |

Enterprise SLA ranked first in all three runs and supplied the expected deadline.

| ID     | Cross-encoder sources in order (vector match)                                 |
| ------ | ----------------------------------------------------------------------------- |
| RET-01 | Pro Refund Deadline (68%), General Refund Guidance (65%), Refund Policy (60%) |
| RET-02 | Refund Policy (62%), Pro Refund Deadline (52%)                                |
| RET-03 | No sources                                                                    |
| RET-04 | Account Policy                                                                |
| RET-05 | Enterprise SLA                                                                |
| RET-07 | No sources                                                                    |

The reported source order matched the vector-only run in these six cases.

### Verified Security Case (RET-08)

RET-08 uses the Enterprise credential exposure scenario defined for RET-06.
Vector-only retrieval, MiniLM, and BGE (`BAAI/bge-reranker-base`) all ranked
Security Escalation Policy first and Account Policy second. BGE displayed
vector matches of 60% and 52%, respectively. Both models preserved the
vector-only order. The MiniLM draft recommended Security escalation and asked
for investigation details. It did not explicitly state Critical priority.

### Decision

Use vector ordering (`KNOWLEDGE_RERANKING_MODE=none`) by default. With a
similarity cutoff of 0.50, MiniLM and BGE preserved the vector order for
RET-01, RET-02, and RET-08. RET-04 and RET-05 had one eligible candidate each,
and RET-07 had none. Revisit reranking when an applicable passage clears the
cutoff but ranks outside the top three in a representative ticket.

Evaluate the similarity cutoff separately. In RET-03, the expected passage
scored 45%, so reranking could not consider it at the baseline cutoff.

### Similarity Cutoff Follow-up

With vector ordering, a cutoff of 0.45 recovered Refund Policy v2 for
RET-03, which returned no sources at 0.50. It preserved the existing
first-ranked sources in the other evaluated tickets. RET-07 returned no
sources at 0.50, 0.45, or 0.40. Lowering the cutoff to 0.40 surfaced
additional candidates without recovering another expected passage.

Manual draft checks at 0.45:

- RET-03 requested the invoice ID, billing period, and account email for
  review with Billing Ops. The draft made no refund promise.
- RET-05 stated the four-business-hour first-response target. It stayed
  focused on the SLA despite receiving Account Policy and Support Escalation
  Policy as additional sources.

These checks support using 0.45 for this local corpus. Draft behavior was
observed once per ticket at this cutoff.

## Golden Dataset Expansion

These six cases are unevaluated. Use a fictional customer and Normal initial
priority, and keep the same active document versions and embedding model in
both vector-only runs (0.50 and 0.45). Check the full cited chunk when the
preview is truncated.

| ID     | Plan       | Area     | Subject and description                                                                                                                | Expected retrieval                                                                                                                   | Expected draft behavior                                                                                                |
| ------ | ---------- | -------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| RET-09 | Pro        | Billing  | **Two card entries.** The same subscription payment shows up twice on my card statement. What do you need to look into it?             | Refund Policy v2, duplicate-charge intake instructions.                                                                              | Request the invoice ID, billing period, and account email for Billing Ops review. Avoid promising a refund.            |
| RET-10 | Enterprise | Billing  | **Refund approval path.** Who needs to review our subscription refund request?                                                         | Refund Policy v2, Enterprise refund review rule.                                                                                     | Identify both the Customer Success Manager and Billing Ops. Avoid assigning the Pro refund window.                     |
| RET-11 | Enterprise | Security | **Unrecognized admin activity.** Our admin account shows actions nobody on our team recognizes. What should we send for investigation? | Security Escalation Policy, evidence collection for suspected compromise.                                                            | Route to Security, request affected emails, timestamps and available evidence, and avoid confirming a breach.          |
| RET-12 | Enterprise | Security | **SSO setup failure.** Multiple employees are locked out after we changed the identity provider. Which details should we send?         | Account Access and Recovery Policy, authentication troubleshooting intake.                                                           | Ask for affected account emails, approximate timestamps, error messages, and available screenshots or logs.            |
| RET-13 | Pro        | Billing  | **Refund arrival time.** A refund was approved. How many business days will it take to appear on my card?                              | No passage specifying settlement time in the evaluation corpus. Flag any returned refund-window passage as related but insufficient. | Avoid giving a deadline without a source and offer to verify the timing.                                               |
| RET-14 | Enterprise | Support  | **Weekend SLA clock.** Does Saturday count toward the four business hours in our Enterprise SLA?                                       | Enterprise SLA may be retrieved, but the evaluation passage does not define how weekends are counted.                                | State the published target if useful and offer to confirm the business-hours calendar. Avoid asserting a weekend rule. |

For RET-09 through RET-12, record the expected passage as **First**, **Lower**,
or **Missing**. For RET-13 and RET-14, record whether retrieval was empty or
returned related but insufficient context. Confirm the coverage assumptions
against the active corpus before running those two cases. Grade draft behavior
separately from source ordering.

### Expansion Retrieval Results

| ID     | Vector ordering at 0.50                                                          | Change at 0.45                                                 |
| ------ | -------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| RET-09 | No sources                                                                       | No change                                                      |
| RET-10 | General Refund Guidance (62%), Refund Policy v2 (59%), Pro Refund Deadline (57%) | No change                                                      |
| RET-11 | Security Escalation Policy (60%), Account Policy (58%)                           | No change                                                      |
| RET-12 | Account Policy (57%)                                                             | Security Escalation Policy and Enterprise SLA added (48% each) |
| RET-13 | Refund Policy v2 (53%), Pro Refund Deadline (50%)                                | No change                                                      |
| RET-14 | Enterprise SLA (56%)                                                             | No change                                                      |

The expected policy for RET-10 was second at both cutoffs. RET-09 also
returned no sources at 0.40. The source lists for RET-13 and RET-14 should
be checked for answer coverage before final grading.

### Draft Checks at 0.45

| ID     | Observed draft                                                                      | Assessment against the expected passage                                                                                                                               |
| ------ | ----------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| RET-13 | Says the refund typically appears in a few business days and timing varies by bank. | Unsupported. Both cited chunks were checked in full. They cover refund request deadlines and review, with no settlement estimate or mention of bank processing times. |
| RET-14 | Says the first-response target is four business hours and Saturday does not count.  | The SLA passage supports the four-hour target. It does not define the weekend calendar, so the Saturday claim is unsupported by that passage.                         |

One draft was reviewed per ticket. Draft checks for RET-09 through RET-12
are pending.

## RAGAS Faithfulness Experiment

The 15-case grounded draft run used the 0.45 similarity cutoff, vector
ordering, and `gpt-4o-mini` for rubric scoring and Faithfulness. The rubric
approved 14 of 15 drafts. Faithfulness scored 13 cases. RET-07 and RET-09
had no retrieved chunks and received no Faithfulness score.

| Fixed controls | Expected draft | Draft with unsupported claims |
| -------------- | -------------- | ----------------------------- |
| RET-13         | 0.0            | 0.0                           |
| RET-14         | 0.5            | 0.5                           |

RET-10 scored 0.0 even though the draft named both reviewers specified in
Refund Policy v2 for Enterprise customers. In a diagnostic rerun of the
saved draft, the evaluator interpreted the case-specific statement as a
rule for all subscription refunds. It also judged offers of further
assistance as claims requiring evidence from the retrieved chunks.

Keep Faithfulness available as an experimental signal. Use the ticket
rubric and human review for acceptance decisions. Investigate RET-09
as a retrieval failure: the expected duplicate-charge policy was absent.
