# Sample Input & Output

> Captured from a real run of the deployed stack (Ollama on GPU, `llama3.2` text +
> `llava` vision). Outputs are generated live, so exact wording varies between runs;
> the structure, grounding, confidence scoring and guardrails are deterministic.

## A) Discover the agents (A2A)

```bash
curl -s localhost:8000/agents
```
```json
{
  "research":   {"name":"Research Agent",   "url":"http://research-agent:8001","skills":["research"],  "streaming":true},
  "critic":     {"name":"Critic Agent",     "url":"http://critic-agent:8002","skills":["critic"],      "streaming":true},
  "summariser": {"name":"Summariser Agent", "url":"http://summariser-agent:8003","skills":["summarise"],"streaming":true},
  "multimodal": {"name":"Multimodal Agent", "url":"http://multimodal-agent:8004","skills":["vision"],   "streaming":true}
}
```

## B) Text research (real output)

```bash
curl -s localhost:8000/research \
  -H "content-type: application/json" \
  -d '{"query":"What are the main drivers of telecom customer churn?"}'
```

The orchestrator decomposed the query into 5 sub-questions (billing cycle, social
media, network quality, demographics, support experience), researched them
concurrently, and the critic approved with **confidence 0.6**.

**Guardrail in action — a hallucination was caught.** The critic flagged this
fabricated statistic as an unsupported claim and excluded it from the final answer:

> "Customers in the 40–50 age group exhibit the highest churn rate (7.9%), followed
> by those aged 30–40 (5.4%)." → flagged: no supporting source.

Final output (abridged):

> **Executive Summary** — Churn is driven by network quality issues, social-media-
> influenced satisfaction, billing cycle, and demographics. Network quality (dropped
> calls, slow data) is a primary driver; billing-cycle frequency shows no direct
> correlation; demographic evidence is limited.
>
> **Key Findings** — network quality = primary driver · social media affects
> satisfaction→churn · billing cycle not directly correlated · demographics weakly
> correlated · strong support experience is protective.
>
> **Confidence & Caveats** — Confidence 0.6; limited evidence on billing-cycle and
> per-age-group figures.
>
> `_Confidence: 0.6 | Verdict: approved | Open issues: 2_`

## C) Multimodal research with a chart (real output)

```bash
python scripts/make_sample_chart.py
curl -s localhost:8000/research/upload \
  -F "query=Explain the NPS trend and its churn implications" \
  -F "file=@data/samples/nps_chart.png"
```

The chart is routed to the `llava` vision agent; its reading populates
`visual_insights` and feeds the summariser. Critic approved at **confidence 0.6** and
again flagged an unsupported NPS↔churn claim.

`visual_insights` (excerpt, verbatim from `llava`):

> "...The graph shows ... 'NPS Score' ... starts at 30% and fluctuates ... reaches its
> highest point around mid-February, just above 50% ... The churn rate begins at 29
> and shows a general downward trend ... two red dots on the NPS line ..."

> **Note on vision accuracy:** the source chart is a *single* NPS line by quarter
> (Q1-24→Q1-25, 34→19). The 7B `llava` model partially misread it (invented a second
> "churn" line, month-level dates and markers). This is a known limitation of small
> local vision models on a 6 GB GPU — the multimodal path functions correctly and the
> insight flows end-to-end; for higher chart-reading fidelity use a larger vision
> model or a simpler input. The critic layer is what keeps such misreads from being
> presented as fact.

## D) Observability

With the `observability` profile running and Langfuse keys set, each call above
appears in Langfuse (`http://localhost:3000`) as one end-to-end trace spanning
gateway → research → multimodal → critic → summariser, with per-agent token counts
and latency.
