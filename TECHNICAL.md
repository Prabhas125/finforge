# Implementation reference

## Architecture

```mermaid
flowchart TD
  UI["HTML, CSS and JavaScript"] --> API["Flask API and role checks"]
  API --> Book["Lending service"]
  Book --> Bank["Fictional bank registry"]
  Book --> ML["NumPy inference"]
  Book --> Contract["Python contract rules"]
  Contract --> Book
  Book --> SQL["SQLite transaction"]
  Book --> Ledger["Ed25519 block signer"]
  Ledger --> SQL
  Ledger --> Head["Signed head file"]
  Book --> Vault["Encrypted CID gateway"]
  Vault --> A["HTTP node 1"]
  Vault --> B["HTTP node 2"]
  Vault --> C["HTTP node 3"]
  SQL --> Worker["Notification worker"]
  Worker --> SMTP["Local test inbox"]
  API -. OTP and message alerts .-> Brevo["Brevo SMTP over STARTTLS"]
```

The browser uses same-origin JSON and cookie sessions. app.py handles the HTTP and transaction boundaries. service.py orchestrates lending, views.py filters output by role, bank.py provides synthetic fixtures and seed.py provisions the demo accounts. The Python model runs inside the application process. No remote inference API or client-side risk logic is required.

## Identity and permissions

A new borrower chooses an unclaimed fictional registry record. The server matches the complete profile against the fixture. Each credential includes subject, role, issuer, UTC issue time and the SHA-256 hash of canonical profile JSON. The issuer signs those claims with Ed25519. The platform checks the signature, public key, subject, role and profile hash at login and on authenticated requests. Lender verification and administrator approval are separate checks.

| Capability | Borrower | Lender | Admin |
|---|---|---|---|
| Apply and preview | Own account | No | No |
| Review and send proposal | No | Approved, routed lender only | Monitor |
| Choose offer or repay | Loan owner | No | Monitor |
| Disburse | No | Accepted lender only | Monitor |
| Read financial reports | Own | Routed applications | All |
| Read registration proof | Own | Own | All |
| Open offers, receipts and agreements | Own | Participating lender for that document | All |
| Verify ledger | Yes | Yes | Yes |
| Export full signed history | No | No | Yes |
| Approve lenders, suspend users, pause products | No | No | Yes |

Lenders see their own decisions and the routed financial documents. A competing lender cannot open another lender’s rate document, agreement or payment receipt. Active commitments block disruptive account suspension. Product pauses affect future submissions.

Passwords use Werkzeug password hashes. New accounts receive random demo passwords. Only token hashes are retained server-side. Sessions expire after two hours and use HttpOnly, SameSite Strict cookies with Secure enabled under HTTPS. The app checks trusted hosts, JSON content, same-origin requests, a custom header and a session CSRF token. Login failures are rate-limited. SQL uses parameter binding for user values. A restrictive content security policy, frame denial, escaped display values and size limits reduce browser exposure. The session and issuer keys require local filesystem protection.

## Database

The exact DDL, indexes, constraints and append-only triggers live in schema.sql.

| Table | Key and purpose |
|---|---|
| users | id, password hash, role, status, category, fictional profile and signed proof |
| sessions, attempts | Hashed session token, user ID, expiry, CSRF value and separate throttling buckets |
| products | Unique category and enabled flag |
| loans | Loan ID, owner, category, application fields, risk JSON, state, chosen offer, total, funded time and paid amount |
| routes | Composite loan and lender key, set once at submission |
| offers | Unique loan and lender pair, annual basis points, terms, reason and state |
| transfers | Loan ID, transfer type, integer amount, UTC time and unique simulated reference |
| documents | Document ID, owner, optional loan, optional restricted lender, name, CID and time |
| blocks | Height, previous hash, timestamp, actor, loan, event, payload, hash and signature |
| notices | Recipient, message, time, read state and SMTP status |

Mutations use a MySQL InnoDB compare-and-swap update on a revisioned application snapshot. This preserves the existing snapshot transaction model and detects stale concurrent writes. Failed contract operations roll back business changes and commit a separate signed failure event. Uploaded ciphertext can remain unreferenced if a transaction rolls back. The independent head file is updated after the database commit. A crash in this interval can cause a mismatch. Stop and restore a consistent backup if that occurs. The implementation intentionally fails closed on mismatched writes. A single server process is required.

## HTTP API

Use the /api prefix. For every POST send JSON with X-Lendwell set to demo. After login retain the lw cookie and send the returned csrf value as X-CSRF. The browser includes these automatically. Errors return an error string. Typical status codes are 400 for input, 401 for a missing session, 403 for permission, 409 for conflict, 429 for rate limits and 503 for unavailable content.

| Method and path | Input and output |
|---|---|
| GET /samples | Available numeric sample IDs and fictional profiles |
| POST /register | id, role, sample and exact profile for borrower, or name and category for lender. Optional synthetic attachment string. Returns status and generated password once |
| POST /login | id and password. Returns role, CSRF token and session cookie |
| POST /logout | Empty object. Revokes the session |
| GET /dashboard | Current account, visible loans and offers, bank, model, products, users for admin, notices, documents, blocks and verification result |
| POST /preview | category, amount, months and income as in the example. Returns a risk report without a loan |
| POST /apply | Preview fields plus employment, ifsc and optional attachment. Returns loan ID and frozen report |
| POST /loans/ID/offer | bps as integer from 1 through 3600, reason and terms |
| POST /loans/ID/decline | reason |
| POST /loans/ID/accept or /reject | Numeric offer ID in offer |
| POST /loans/ID/disburse | Empty object. testOnly true always prevents release |
| POST /loans/ID/repay | Whole rupees in amount and optional expectedPaid for stale-balance detection |
| POST /documents/ID | Returns verified text, CID and responding healthy replicas |
| POST /verify | Optional tamper boolean edits an in-memory copy. Returns ok, height and head or failure details |
| POST /export | Admin only. Returns signed head, public key and ordered blocks |
| POST /admin | id with status Approved, Rejected or Suspended. Alternatively category with status Enabled or Paused |
| POST /seen | Marks the current recipient’s messages read |

An application request can use the following JSON.

```json
{
  "category": "Personal",
  "amount": 450000,
  "months": 24,
  "income": 65000,
  "employment": "Demo Studio",
  "ifsc": "DEMO0000001",
  "attachment": "DEMO: fictional employment confirmation"
}
```

The application accepts ₹10,000 to ₹2,00,00,000 principal, 3 to 360 months and ₹5,000 to ₹10,00,000 monthly income. The server supplies bank records and any active or accepted platform obligations. An applicant cannot override these with request fields.

## Model card

risk.py generates 9,000 reproducible synthetic records with random seed 704. The file model/sample.csv includes the nine input columns and the target class. Fictional noisy labels combine payment burden, existing credit, prior delays, balance coverage, loan category and term. Labels are produced only during dataset generation. The trained weights in model/weights.json are used for inference.

The model uses log transforms for skewed monetary and duration variables, six category indicators, the credit score, loan count, late payments and two derived features. Payment burden equals (principal divided by months plus current monthly obligations) divided by income. Balance coverage is log(1 + balance divided by income). No name, date of birth, identity, location, employment description, account reference or contact value enters inference.

The first 7,200 independently generated rows fit the normalization statistics and a regularized three-class softmax regression using 1,100 gradient steps. The final 1,800 rows are reserved for evaluation. The trained model matched 1,477 labels, or 82.06%. Rows below are actual classes and columns are predicted classes.

| Actual class | Low | Intermediate | High |
|---|---:|---:|---:|
| Low | 442 | 82 | 0 |
| Intermediate | 82 | 447 | 77 |
| High | 1 | 81 | 588 |

For a ₹4,50,000 Personal request over 24 months on ₹65,000 monthly income, the following example predictions come from model/predictions.json.

| Loans | Balance | Score | Late payments | Obligations | Predicted class | Class probability |
|---:|---:|---:|---:|---:|---|---:|
| 0 | ₹2,10,000 | 834 | 0 | ₹0 | Low | 99.85% |
| 2 | ₹60,000 | 704 | 2 | ₹12,000 | Intermediate | 82.32% |
| 4 | ₹8,000 | 523 | 6 | ₹24,000 | High | 99.99% |

The four largest absolute contributions to high-versus-low log odds are displayed. For feature j, its contribution equals the standardized input times the difference between its high and low class weights. These values explain the direction of relative risk. They are neither causal effects nor a decomposition of the intermediate probability. All probabilities describe the synthetic labels only. Out-of-range cases may produce extreme confidence. No real population or independent external dataset has been evaluated.

## Contract and transaction model

```mermaid
stateDiagram-v2
    [*] --> Review
    Review --> Review: Propose, decline or reject one offer
    Review --> Rejected: No open offers or undecided lenders
    Review --> Accepted: Owner selects one open offer
    Accepted --> Active: Selected lender disburses once
    Active --> Active: Partial repayment
    Active --> Completed: Outstanding balance paid
```

An approval is a rate proposal with a reason and terms. Each lender has one decision per routed loan. The owner may accept one open offer. Contract guards enforce actor permissions and transitions. The annual percentage is stored in basis points. At monthly rate r = bps / 120000 and term n, estimated EMI equals principal × r / (1 − (1 + r) to the power −n). The total is rounded to whole rupees. Due amounts use cumulative proportional instalments with integer rounding. Advance payments reduce future scheduled amounts against a fixed total. No additional fees or recalculation for prepayment are simulated.

## Signed events and document retrieval

Blocks are numbered from one. The genesis predecessor is 64 zeroes. The block hash covers height, predecessor, timestamp, actor, optional loan, event type and canonical payload. Ed25519 signs the canonical hash string. SQLite triggers reject updates and deletions. Loan events also include a commitment to the loan, routes, offers, transfers and document references. Verification checks every signature and link, the separately signed head, latest loan commitments, registration proofs and account status. The offline verifier checks exported block history and the signed head. It cannot inspect the live database or determine whether an older authentic export is the latest.

The vault uses AES-256-GCM with a fresh 12-byte nonce per document. The raw encrypted block gets a CIDv1 with raw codec 0x55 and SHA-256 multihash, encoded in lower-case base32. Three HTTP services bind different loopback ports, use separate capability tokens and persist to separate folders. Two successful writes are required. Reads verify each responding content hash before authenticated decryption. A single valid copy suffices. These nodes share a host and process. There is no public pinning, peer discovery or automatic replica repair.

Registration proofs, applications, financial snapshots, ML reports, uploaded demo text, decisions, agreements, disbursement receipts and repayment receipts use the same gateway. The API checks visibility before contacting a node. Every successful document retrieval generates a signed event. In-app notices are committed with business changes, then an independent worker delivers them to a local test inbox. When configured, registration and login one-time codes use Brevo SMTP over STARTTLS; they are short lived, rate limited and never returned in an HTTP response. No password is sent by email.

## Project workflow and technology

The borrower registers with a fictional profile, previews a risk class, and submits one loan request. The server validates the request, routes it to lenders in that category, stores the application and signed event, and queues an in-app notice. Each approved lender reviews the same request and may decline or send a rate proposal. The borrower compares proposals and accepts one. Only that lender can simulate disbursement. The borrower then records repayments until the balance closes. At each business transition, role checks and contract rules run before the database transaction commits; the signed ledger records successful and rejected actions. Documents are encrypted before replicated local storage. Email OTP is an authentication step at registration and sign-in.

The stack is Python with Flask for the HTTP API, MySQL/InnoDB for application state, vanilla HTML/CSS/JavaScript for the browser, NumPy for the synthetic risk model, Ed25519 signatures for the audit ledger, AES-GCM for documents, and a small local content-addressed HTTP gateway for replicas. Firebase is supported only as a migration source. Brevo SMTP is optional for OTP delivery; local test mail remains the default.

Compared with a conventional single-lender loan form, this project demonstrates category-based multi-lender routing, competing offers, borrower choice, explicit role and contract checks, and a signed audit trail in one workflow. Compared with production lending platforms or blockchain systems, it is a single-machine teaching prototype: profiles and transactions are fictional, the model is trained on synthetic data, storage replicas share one host, the ledger has no public consensus, and transfers do not move money. It is not a production credit decision system.
