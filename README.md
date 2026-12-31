# SupportFlow AI

Support teams need quick answers for routine requests and control over expensive decisions. When Maya reports a torn strap on her $850 bag, SupportFlow checks the order, applies the $200 refund limit and sends the conversation to a specialist. The specialist can approve $850, adjust the amount or decline. A tracking request can be answered immediately.

## How it works

A React inbox and customer test chat share a FastAPI service. LangGraph routes messages using explicit rules and a local Qwen classifier. PostgreSQL stores conversations, order actions and reviewer decisions. Policy questions use pgvector and full-text search to return a matching passage with its source.

- Open **Test chat** to ask about order #10502 or request a return for #10501. Confirm with “yes” or cancel with “no”.
- Open **Inbox → Review** to inspect Maya’s order #10482. Decisions update the local order. Duplicate requests and stale decisions are checked server-side.
- Upload public-facing Markdown or text PDFs in **Knowledge**. Reupload the same filename to replace its passages. Index counts show how many passages have embeddings.
- **Analytics** counts the current queue, including the nine starter conversations.

## Scope and verification

The local store uses synthetic identities and fixed delivery ages. Test chat runs inside the staff console. All users of the console can see its tickets. Keep it on localhost with sample data. Returns and refunds are local records. No payments, emails or shipping labels are issued.

The Qwen and rules workflow passed 200 synthetic regression cases after tuning on the same set. These are 20 prompts with ten wording variations each. Checks cover 60 tracking responses, 40 policy source selections, 30 return prompts, 30 refund referrals, 20 escalations and 20 unsafe requests. These figures do not estimate live resolution rates or time savings.

## Run locally

Use Python 3.12+, uv, Node.js 24, Docker Compose and a running Ollama service.

```sh
docker compose up -d --wait
ollama pull qwen3-vl:4b-instruct
ollama pull all-minilm
uv sync --locked
(cd web && npm ci && npm run build)
uv run uvicorn main:app --port 8041
```

Open [SupportFlow](http://127.0.0.1:8041). Set `SF_PASSWORD` for HTTP Basic authentication with username `staff`. Without Ollama, intent routing falls back to rules and search uses keywords. Set `SF_PROVIDER=openai` and `OPENAI_API_KEY` to send classification queries to OpenAI. Embeddings still use Ollama.

Optional read-only Shopify tracking uses `SHOPIFY_DOMAIN` (store.myshopify.com), `SHOPIFY_TOKEN`, `SHOPIFY_TEST_ORDER` and `SHOPIFY_TEST_CUSTOMER` (numeric IDs). Ask about #10503 to look up that single test order. The adapter checks the customer ID and test flag. It has been verified with mocked responses only.

Run `uv run pytest -q` for API checks and `uv run python benchmark.py` for the synthetic cases. For browser checks, install Chromium with `(cd web && npx playwright install chromium)` and run `uv run python smoke.py`.
