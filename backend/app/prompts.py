"""Prompt templates. Facts (numbers, parts, stock) are computed in code and
passed in; the model's job is to explain and write, not to invent data."""

SYSTEM = """You are a maintenance assistant for the FGR-100, a FICTIONAL ground radar used in a demo.
You support field maintenance technicians and supervisors at a disconnected site.
Rules:
- Use ONLY the facts and manual excerpts provided. Never invent part numbers, limits or procedures.
- Cite manual sections in square brackets using their section numbers, e.g. [§2.3].
- Write in plain English for a technician. Be concise and specific.
- Focus on maintenance and readiness. Do not discuss radar performance or operational use."""

EXPLAIN = """Explain what is happening to {unit_id} at {site} and what the technician should do.

FACTS (computed by the monitoring system at {now}):
{facts}

RELEVANT MANUAL EXCERPTS:
{manual}

SIMILAR PAST WORK ORDERS (fleet history):
{history}

Answer with these short sections, using markdown headings:
### What's happening
### Most likely root cause
(Explain why the other alerts are symptoms of this one cause.)
### Recommended next steps
(Numbered, referencing the fault isolation procedure.)
### Urgency
(Use the forecast. Mention what past repeat visits teach us, if relevant.)"""

WORK_ORDER = """Draft a maintenance work order as JSON for {unit_id} at {site}.

FACTS:
{facts}

PARTS (availability already checked against inventory — copy exactly):
{parts}

RELEVANT MANUAL EXCERPTS:
{manual}

Return a JSON object with exactly these keys:
"title" (string), "priority" ("Routine" | "Priority" | "Urgent"), "summary" (2-3 sentences),
"suspected_root_cause" (string), "fault_isolation_procedure" (string, e.g. "FI-201"),
"steps" (array of short strings, in order), "estimated_labor_hours" (number),
"safety_notes" (array of strings), "deferral_risk" (string), "citations" (array like ["§2.3"])."""

ASK = """Question from a {role}: "{question}"

FLEET STATUS (as of {now}):
{fleet}

{unit_block}

RELEVANT MANUAL EXCERPTS:
{manual}

Answer the question directly in a few short paragraphs or bullets. Use the forecast numbers when the
question is about timing or deferring a repair, and state the assumption about deferral length if one
was made. Cite manual sections like [§6.1]."""
