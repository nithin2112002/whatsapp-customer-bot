# WhatsApp Customer Support Chatbot

AI-powered WhatsApp assistant for small businesses (gyms, real-estate agents, study-abroad consultants, retailers).
**Python · FastAPI · Twilio WhatsApp API · Azure OpenAI · MySQL**

- **Automated FAQ resolution**: near-exact FAQ questions are answered straight from MySQL (no LLM cost); everything else goes to Azure OpenAI with the most relevant FAQs in the prompt.
- **Personalised recommendations**: the model calls a `recommend_products` tool that searches the business's catalog (plans, properties, programmes, products) with category and budget filters, so it never invents items or prices.
- **Structured lead capture**: the model calls `update_lead` as the customer shares details; each business defines which fields are required. When complete, the lead becomes `qualified` and is pushed to your CRM.
- **CRM sync**: signed webhook (Zoho / Zapier / n8n / your API) or HubSpot contacts, with retries, idempotency keys and a manual re-sync endpoint.
- **Human handoff**: complaints/refunds/"talk to a person" pause the bot for that customer and alert staff.
- **Multi-tenant**: each business has its own WhatsApp number, persona, FAQs, catalog and lead requirements.
- **A website for everyone**: landing page with a live demo, self-service signup, and a dashboard where each business owner edits their bot, connects their own Twilio WhatsApp number, tests it in the browser, and manages leads and chats.

## How a message flows

```
Customer ──WhatsApp──▶ Twilio ──POST /webhook/whatsapp──▶ FastAPI
                                    │ 1. verify X-Twilio-Signature, return empty TwiML immediately
                                    ▼ 2. background task
        business = lookup by "To" number  →  dedupe on MessageSid  →  load last N messages
        near-exact FAQ?  ── yes ─▶ reply from MySQL
                         └─ no ──▶ Azure OpenAI + tools (recommend_products / update_lead / request_human_handoff)
                                    ▼
        save messages  →  send reply via Twilio REST  →  if lead qualified: push to CRM, record result
```

Replies go out through the Twilio REST API (not in the webhook response) because Twilio only waits ~15 s and an LLM + CRM round trip can exceed that.

## The website (served by the same app)

| URL | What |
|---|---|
| `/` | Landing page with a **live demo** of the four sample businesses |
| `/app` | Dashboard: sign up / log in, create businesses |
| `/docs` | API docs (Swagger) |

Business owners can, without touching code:
1. **Sign up** and create a business (gym, real estate, study abroad, retail, other).
2. **Profile**: describe the business, greeting, which lead details are required, staff alert number, CRM webhook.
3. **FAQs / Catalog**: add questions, plans, properties, products and prices.
4. **Test your bot** in the browser (nothing is sent via WhatsApp or to the CRM, and test chats never create real leads).
5. **WhatsApp**: paste their own Twilio Account SID, Auth Token and WhatsApp number, then set the shown webhook URL in Twilio. The token is verified with Twilio and stored encrypted.
6. **Leads / Chats**: update lead status, retry failed CRM pushes, export CSV, read conversations, hand a chat back to the bot.

How tenants stay separate and safe:
- Every `/api/me/...` route is scoped to the signed-in account; other tenants' ids return 404.
- A tenant's business only receives WhatsApp traffic that is **signed with its own Twilio token**, so nobody can claim another number and capture its messages.
- Passwords use scrypt; login tokens are HMAC-signed and expire after 7 days; signup/login and the public demo are rate-limited per IP.
- Strict Content-Security-Policy; the UI never uses `innerHTML`, so customer messages can't inject script. CSV export neutralises spreadsheet formulas.

**Required for production:** set `SECRET_KEY` (`python -c "import secrets; print(secrets.token_urlsafe(48))"`). Without it a random key is generated at each start, so everyone is logged out and stored Twilio tokens become unreadable after a restart. Run behind HTTPS (e.g. Azure App Service, Render, Fly.io, or Nginx/Caddy in front of uvicorn).
Set `SIGNUP_ENABLED=false` to close registration, or `DEMO_ENABLED=false` to hide the live demo.

**Upgrading an existing database:** missing columns are added automatically at startup. Because `businesses.whatsapp_number` is now nullable, a dev database created by the first version should simply be deleted (`del bot.db`) and re-seeded.

## Quick start

```bash
cp .env.example .env            # fill in Azure OpenAI + Twilio values
pip install -r requirements.txt

# MySQL: either `docker compose up db -d`, or run deploy/schema.sql on your server.
# (Tables are also auto-created on startup when AUTO_CREATE_TABLES=true.)

python -m app.seed              # loads 4 sample businesses (they power the website's live demo)
uvicorn app.main:app --reload   # website at http://localhost:8000
```

### Try it locally without Twilio

```bash
# .env: DRY_RUN=true  VALIDATE_TWILIO_SIGNATURE=false  DEFAULT_BUSINESS_SLUG=ironcore-fitness
curl -X POST localhost:8000/webhook/whatsapp \
  -d From=whatsapp:+919876543210 -d To=whatsapp:+14155238886 \
  -d "Body=Hi, I want to lose weight, what plan should I take?" -d MessageSid=SM1
# the reply is printed in the server log as "[dry-run] ..."
```

### Connect Twilio WhatsApp

1. Twilio Console → Messaging → Try it out → *Send a WhatsApp message* (sandbox), or register a WhatsApp sender for production.
2. Expose your server (`ngrok http 8000`) and put that URL in `.env` as `PUBLIC_BASE_URL`. Signature validation compares against this exact URL.
3. Set the sandbox / sender **"When a message comes in"** webhook to `https://<your-host>/webhook/whatsapp` (HTTP POST).
4. Set `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`. Keep `VALIDATE_TWILIO_SIGNATURE=true` in production.
5. Point each business at its number: `python -m app.seed --number ironcore-fitness=whatsapp:+14155238886`.
   The sandbox has a single number, so unmatched numbers fall back to `DEFAULT_BUSINESS_SLUG`.

### Docker

```bash
docker compose up --build        # MySQL 8 + API on :8000
docker compose exec api python -m app.seed
```

## Adding your own business

Edit `app/seed_data.py` (or insert rows into `businesses`, `faqs`, `products`). Per business you control:

| Field | Purpose |
|---|---|
| `whatsapp_number` | Which inbound number maps to this business |
| `persona` | Facts the bot may use (hours, location, policies, offers) |
| `greeting` | Opening line for first-time customers |
| `required_lead_fields` | Subset of `name, email, interest, budget, timeline, location, notes` needed to mark a lead *qualified* |
| `lead_hints` | Per-field wording, e.g. `interest: "target country and course"` |
| `crm_webhook_url` | Optional per-business CRM webhook (overrides the global CRM setting) |
| `staff_whatsapp` | Number alerted on human handoff (WhatsApp only delivers if that person messaged the number in the last 24 h) |

FAQ `keywords` improve matching (synonyms the customer might use). Product `price`, `category` and `tags` drive recommendations.

## CRM integration

`CRM_PROVIDER=webhook` posts JSON like:

```json
{"event":"lead.updated","lead_id":12,"status":"qualified","source":"whatsapp",
 "business":{"slug":"skyline-realty","name":"Skyline Realty","category":"real_estate"},
 "contact":{"name":"Asha Rao","phone":"+919876543210","email":null},
 "details":{"interest":"3BHK buy","budget":"1.5 cr","timeline":"2 months","location":"Gachibowli","notes":null}}
```

Headers: `X-Signature: sha256=<HMAC of raw body with CRM_WEBHOOK_SECRET>` and `Idempotency-Key: lead-<id>-<status>`.
`CRM_PROVIDER=hubspot` creates/updates a contact (token needs `crm.objects.contacts.write`).
Failures never lose a lead: it stays in MySQL with `crm_status=failed` and the error; retry with `POST /api/leads/{id}/sync`.

## Admin API (`X-API-Key: $ADMIN_API_KEY`)

| Endpoint | |
|---|---|
| `GET /api/leads?status=&business=&limit=&offset=` | Leads, newest first |
| `GET/PATCH /api/leads/{id}` | View; set `status` (`collecting/qualified/contacted/won/lost`) |
| `POST /api/leads/{id}/sync` | Retry CRM push |
| `GET /api/handoffs` | Customers waiting for a human |
| `POST /api/customers/{id}/resume` | Give the chat back to the bot (customers can also send `/bot`) |
| `GET /api/stats`, `GET /health` | Counts, liveness |

## Tests

```bash
pytest -q                    # Python
node tests/web_smoke.js      # website JS (fake DOM + mock API, no browser needed)
```

Pure-logic tests (text, retrieval, lead rules, prompt, CRM, auth, encryption, rate limiter, Azure client adaptation) run anywhere.
`test_conversation_flow.py` (SQLite + scripted fake LLM), `test_webhook.py` and `test_account_api.py` (signup, tenant isolation, Twilio connect, demo, CSV) run once the full `requirements.txt` is installed and are skipped otherwise.

## Notes & limits

- Text only: images/voice notes get a polite "please type" reply.
- WhatsApp's 24-hour window: the bot only replies to customers who just wrote, which is always within the window. Proactive follow-ups need approved Twilio templates (not included).
- Azure: `AZURE_OPENAI_DEPLOYMENT` is your deployment name. Reasoning-style deployments that reject `max_tokens` / `temperature` are handled automatically.
- No per-customer rate limiting yet. Put the webhook behind your gateway's limits if the number is public.
- Customer messages are treated as untrusted in the prompt, but review `app/services/prompts.py` rules for your own policies (discounts, refunds).
