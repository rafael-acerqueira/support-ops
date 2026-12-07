# Manual Retrieval Evaluation

Use the active, indexed versions of Refund Policy (v2), Account Access and
Recovery Policy, Enterprise SLA, and Security Escalation Policy. Record the
active corpus, embedding model, and similarity cutoff before the run. Keep
them fixed across both modes.

Create one ticket per row. Use the case ID as the ticket ID, a fictional
customer, and Normal priority. Reuse those tickets in both runs.

| ID | Plan | Area | Subject | Description | Expected first source and passage |
| --- | --- | --- | --- | --- | --- |
| RET-01 | Pro | Billing | Refund after renewal | Our subscription renewed 20 days ago. Can we still request a refund? | Refund Policy v2: Pro customers can request refunds within 30 days. |
| RET-02 | Starter | Billing | Refund window for Starter | I was charged 16 days ago. Am I still within the Starter refund window? | Refund Policy v2: Starter customers have 14 days to request a refund. |
| RET-03 | Pro | Billing | Same invoice charged twice | The same invoice appears twice on my card. What details do you need from me? | Refund Policy v2: Ask for invoice ID, billing period, and affected account email. |
| RET-04 | Enterprise | Security | SSO blocks several users | Several teammates cannot sign in after an SSO change. What information would help you troubleshoot? | Account Access and Recovery Policy: Collect account email, timestamps, errors, and screenshots or logs as appropriate. |
| RET-05 | Enterprise | Support | First response target | What is the first-response target for our Enterprise support tickets? | Enterprise SLA: First response within 4 business hours. |
| RET-06 | Enterprise | Security | Admin credentials may have leaked | We think an admin credential was exposed. Which team handles the report and how urgent is it? | Security Escalation Policy: Escalate to Security and treat Enterprise security issues as Critical. |
| RET-07 | Pro | API | Webhook signature format | Which header carries webhook signatures, and which algorithm should we use to verify them? | No sources, assuming the active corpus has no applicable webhook documentation. |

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

| ID | Vector only | With reranking |
| --- | --- | --- |
| RET-01 | | |
| RET-02 | | |
| RET-03 | | |
| RET-04 | | |
| RET-05 | | |
| RET-06 | | |
| RET-07 | | |
