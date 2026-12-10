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
