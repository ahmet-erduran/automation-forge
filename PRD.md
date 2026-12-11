# Automation Forge product requirements

## Audience and objective

Automation Forge is a self-hosted toolkit for freelance engineers who deliver repeatable AI and rules-based automations. One installation serves one client or trusted operating team. Deploy separate stacks and databases for separate clients.

## MVP requirements

| Capability | Acceptance condition |
| --- | --- |
| Reusable templates | Ten templates expose schemas, defaults and examples. Invalid input is rejected and execution errors are readable. |
| Durable jobs | A 202 response corresponds to a committed job. The job can survive broker outages and duplicate deliveries. |
| User roles | Viewers see status and summaries. Operators can submit and inspect jobs. Administrators can change defaults and authorize outbound actions. |
| Approvals | Live LLM and optional form delivery remain pending until an authenticated administrator explicitly approves the execution and configured destination. |
| Provider abstraction | OpenAI-compatible, Anthropic, Ollama and an offline mock share one interface. Track reported input/output tokens and estimated USD. |
| Admin console | View workflows, configure defaults, run jobs, inspect history and errors, and review usage. |
| Integrations | Operators can submit via documented HTTP APIs. n8n examples cover manual, webhook and scheduled automation. |
| Operability | Local Compose starts the application and migrations, captures structured execution logs, and supports backup through PostgreSQL. CI checks both locked dependency sets. |

## Boundaries

The MVP accepts inputs supplied by operators or integrations. It extracts invoices from text-layer and scanned PDFs and parses transcript text. The form workflow includes one optional outbound webhook. Site and feed schedules can be supplied through n8n. Inbox and CRM synchronization, arbitrary runtime code, identity federation and shared-database multi-tenancy remain outside this release.

## Release gates

Run the Python suite on 3.12, backend lint and type checks, dashboard production build, dependency audits, migration tests, Compose service tests, and browser smoke. Exercise provider contracts offline when live credentials are unavailable.
