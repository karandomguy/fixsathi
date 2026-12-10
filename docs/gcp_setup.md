# Google Cloud setup (Karan, once) and how the $100 credits get used

Everything FixSathi runs (Gemini Live, embeddings, Cloud Run, Cloud SQL) is billed to one
Google Cloud project. The hackathon coupon pays that bill, so it must be redeemed on the
billing account linked to **this** project.

## 1. Redeem the credits (Karan, in the browser)
1. Open the redemption link from the shortlist email and sign in with the Google account
   you'll use for the project.
2. Create or pick a billing account (a new one needs a card or UPI, but the credits are used
   first). One coupon per billing account; it works once. Never share the link.
3. Check: Billing -> Credits shows $100.

## 2. Create the project and turn on the APIs
```bash
gcloud auth login
gcloud projects create fixsathi-<something-unique> --name="FixSathi"
gcloud config set project fixsathi-<something-unique>
gcloud billing projects link fixsathi-<something-unique> --billing-account=<BILLING_ACCOUNT_ID>
gcloud services enable aiplatform.googleapis.com run.googleapis.com sqladmin.googleapis.com \
  secretmanager.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com
```

## 3. Budget alert (so the credits can't surprise us)
Billing -> Budgets & alerts -> Create budget: scope = this project, amount = $50,
alerts at 50%, 90%, 100%. Do it again at $90.

## 4. Local login for the code (both of us)
```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project fixsathi-<something-unique>
```
Then put the project id in `.env` and run `python scripts/check_live.py`.

## 5. Add Bodke
IAM -> Grant access -> his Google account -> roles: **Vertex AI User**, **Cloud Run Developer**,
**Cloud SQL Client**, **Service Account User**, **Logs Viewer**. (Avoid giving Owner.)

## Region and model
- Model: `gemini-3.8-live` (Vertex AI). Not `gemini-live-2.5-flash-native-audio`: it is
  retired on 13 Dec 2026, our deadline day.
- Region: `us-central1` for Vertex AI, Cloud Run and Cloud SQL, so backend-to-Gemini calls
  stay in one region. The phone-to-backend hop from India adds network time; we report
  latency honestly as measured from a phone in India.

## Rough cost of the prototype (our estimate)
| Item | Basis | Estimate |
| --- | --- | --- |
| Gemini Live | about $0.10-0.20 per 3-5 minute session (audio billed per second, context re-billed each turn) | ~300 test and demo sessions = $30-60 |
| Embeddings | one manual + ~30 tickets + 40 eval questions | under $1 |
| Cloud SQL | smallest Postgres instance, a few days; stop it when not in use | under $10 |
| Cloud Run | scales to zero | about $0-2 |
Stay well under $100 by: testing with short sessions, running the eval once per real
change, and stopping Cloud SQL overnight (`gcloud sql instances patch <name> --activation-policy=NEVER`).
