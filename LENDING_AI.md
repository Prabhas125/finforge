# Financial profiles, risk models and Gemini assistant

This upgrade uses synthetic profiles and simulated funds. Financial figures are self-reported or seeded demo examples. Scores and probabilities describe the synthetic training task. They cannot establish real creditworthiness, verified bank ownership, or the likelihood of a real default.

## Start the app

Run in PowerShell from the project folder using the same Python environment as the existing installation.

```powershell
python -m pip install -r requirements.txt
python lending_ai.py
python migrate_bank_accounts.py
python configure.py --gemini
$env:PORT='5051'
python app.py
```

Flask serves the frontend at [http://127.0.0.1:5051](http://127.0.0.1:5051/). There is no separate JS build or ML server. Stop any running copy before migrating. The account migration converts the existing finance schema in place and preserves signed accounts. For a database that predates the finance upgrade, run `python migrate_lending_ai.py` first. Migration can be rerun with the app stopped.

`python lending_ai.py` trains all four forests and prints held-out results. The app independently trains the same reproducible forests lazily on first use and caches them in memory for its lifetime. The first inference can take longer than subsequent calls. Keep existing signing keys, replica folders and the signed head alongside the database. MySQL settings and Brevo settings are separate from Gemini.

The official [Google Gen AI Python SDK](https://aistudio.google.com/docs/text-generation) is installed by the requirements file, or separately with `python -m pip install "google-genai>=1.50,<3"`. Configure a rotated API key through the hidden prompt or set `GEMINI_API_KEY` in the server environment. `.env.example` contains an empty key template. `GEMINI_MODEL` can override the default [Gemini Flash-Lite model](https://aistudio.google.com/docs/models). Restart Flask after changing configuration. An absent or rejected key affects only chat.

## Database changes

| Table | Purpose |
|---|---|
| `bank_accounts` | The central bank account details table. The primary key is `account_number`. It stores the assigned `bank_id`, account type, personal and business financial figures, and lender capital and history. Financial fields are typed SQL columns. Savings, profit and available lending capacity are computed from those fields as needed. |
| `lender_profiles` | Offer preferences only, including amount and term ranges and preferred interest rate. |
| `assessments` | History of model outputs for standalone assessments, applications and offers. Signed reference events bind the report digest, user, type and loan reference. |

The unique foreign key `users.account_number → bank_accounts.account_number` permits at most one registered user per synthetic account. `users.bank_id` comes from that account row. The registration handler looks up the account again when verifying OTP, then links it within the existing MySQL transaction. Both models follow this server-side link. The bank record is read-only to users. The signed credentials, historical assessments and ciphertext replicas are retained. A dual account uses the borrower role plus a signed lending capability and needs admin approval. Bank profiles can lend. An offer captures the assessments available at decision time, and acceptance rechecks available capital.

## Models

Each independent scikit-learn random forest uses its own reproducible synthetic generator and a stratified 75/25 split. The forests learn binary synthetic outcomes from noisy labels. Probabilities and category thresholds are demonstrations, with no external calibration or fairness validation. Explanations compare a single input with its applicable training median while holding the others fixed. Differences are in percentage points and are not causal effects. Missing non-applicable inputs remain missing.

| Model | Main inputs | Outputs | Held-out accuracy | ROC AUC |
|---|---|---|---:|---:|
| Individual borrower | Balance, income, expenses, existing debt and EMI, savings, debt-to-income, repayment history, principal and term | 0–1000 credit score, risk, repayment and default probabilities, factors, demo repayment capacity and maximum | 72.00% | 0.7951 |
| Business borrower | Turnover, revenue, expenses, profit and margin, liabilities, debt-to-equity when available, cash flow, repayment history, principal and term | Business score and risk, probabilities, factors, capacity and maximum | 69.52% | 0.7653 |
| Lender | Type, available capital, applicable income/balance, obligations, lending history, active portfolio and stability | Trust score, risk, reliability, capacity, factors | 75.71% | 0.7114 |
| Transaction | Borrower and lender outputs, capital already committed, principal, interest, term, estimated EMI and preference gap | Transaction risk score, category, suitability, factors and explanatory checks | 83.33% | 0.8877 |

Each metric uses **1,050 held-out examples** from its own synthetic distribution, after training on 3,150. The recommended maximum and capacity are a documented illustrative policy built from modeled probability and reported surplus. The matching service eliminates candidates without enough simulated funds or outside their amount and tenure limits before ordering the remaining choices by model score. Legacy lenders retain their original product category routing. New lender profiles can participate in supported combinations across products, subject to preferred term and financial limits.

## APIs and interface

Use the existing session cookie, JSON, `X-Lendwell: demo` and the dashboard’s `X-CSRF` for authenticated POSTs.

| API | Use |
|---|---|
| `GET /api/bank-id?account_number=ACCT-DEMO-1001` | Returns the system-assigned bank ID only. |
| `POST /api/register`, `POST /api/otp/verify` | Send synthetic identity/contact details, a chosen demo password, role and email. An existing unlinked `account_number` is optional. The server generates or links the financial profile only after OTP verification. |
| `GET /api/finance/profile` | Read the current account’s own finance and lending records and recent assessment history. |
| `POST /api/finance/lender` | Save only the current lender's offer preferences. Bank figures are registry data and cannot be changed by participants. |
| `POST /api/assessments/borrower`, `/business`, `/lender` | Save an applicable assessment. Borrower and business use the same form fields as preview. |
| `POST /api/matches` | Rank eligible lenders from amount, tenure, category and preferred rate. |
| `POST /api/assessments/transaction` | Reassess a permitted offer using `{"loan":1,"offer":1}` with actual IDs. |
| `POST /api/apply`, `/api/loans/<id>/<action>` | Existing application, offer, acceptance, disbursement and repayment flow, with dynamic risk and funds checks. |
| `POST /api/documents/<id>`, `POST /api/verify` | Retrieve and verify encrypted CID content or verify the signed ledger. |
| `POST /api/chatbot/message` | Send `{"message":"What is my credit score?"}`. Returns `success`, Gemini `reply`, `source`, and illustrative `emi` data when calculated. Optional structured `emi` takes integer `principal`, `annual_bps`, `months`. |
| `POST /api/chatbot/clear` | Clear the current authenticated session’s chat memory. Logout clears it as well. |

Open **Financial workspace** from the dashboard. The existing **New application** dialog includes preview, saved assessments and lender matching. Offer details show lender and transaction assessments. The floating **AI assistant** appears after sign-in. Gemini receives a limited synthetic summary for that session and the redacted question. It cannot call database or loan operations. Chat memory is bounded and kept in process. Use the chat for demo questions only. Pattern redaction cannot identify all private content typed into free text.

## Demo rehearsal

1. Use the existing borrower and lender demo logins in separate browser profiles. For the individual-to-individual path choose **Personal**, ₹120,000 and 18 months. Preview, save an assessment and find lenders. Submit.
2. As the assigned lender, attempt early disbursement to show a failed contract event. Make an offer. As the borrower, inspect the lender and transaction assessments and accept. Release as the lender, then repay as the borrower. Try a second release or an overpayment to demonstrate rejection.
3. Open the generated agreement and inspect the CID and valid replicas. The existing encrypted content-addressed gateway is a local IPFS-style test environment.
4. For B2B, register two **Business** profiles using unique user IDs and email addresses that you control. No prior email route is required. Leave demo account and identity references blank to have them assigned, or use unused synthetic references. The admin approves the lending participant. In the **Business** request, select **Download signed PDF** and attach that borrower’s demo statement. Follow the same offer, acceptance, disbursement and repayment sequence. Use **Messages** to exchange private communications and export the transcript.
5. Use **Verify chain**, **Test tampering**, and normal verification again. Ask the assistant about the current account's score, then ask why. For EMI try “Calculate EMI if I borrow ₹100000 at 12% for 12 months.” The backend computes ₹8,884.88 monthly before sending the result for explanation.

```powershell
python -m unittest -v test_lending_upgrade test_workflow test_integrations
python test_lending_mysql.py
node --check web/finance.js
node --check web/chat.js
```

The regression scenarios exercise the real Flask APIs, trained models, signed ledger and encrypted vault in an isolated offline database. The opt-in MySQL test clones the configured database's table definitions into a temporary empty schema, runs the individual and B2B flows and removes the scratch schema. It requires permission to create and remove that test schema. The Gemini test double covers authorized context, follow-ups, missing access and provider error handling. The separate live Gemini smoke check uses only a generic test question.
