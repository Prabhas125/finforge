# FinForge / Lendwell hackathon presentation

**AI-Powered Blockchain-Based Smart Lending and Financial Trust Platform**  
Team: [Team name] · Speakers: [Names and actual responsibilities]

Start with **Section 19** for the timed script. Rehearse the full click-by-click demo in **Section 6**. Use **Sections 16–17** for judge practice. Text in quotation marks is ready to speak. Replace bracketed details before presenting.

## 1. Opening presentation

> Good morning, respected judges. We’re [team name], and I’m [name]. With me are [names]. Our project is Lendwell, a prototype for the AI-Powered Blockchain-Based Smart Lending and Financial Trust Platform challenge.
>
> Think of a student or a small business owner applying for a loan. They need clear terms and a way to track what happens after applying. The lender needs a consistent way to review the application and a reliable record of the decision.
>
> We built one workflow that connects both sides. A borrower applies with a signed demo identity. A trained model explains its risk indication. The lender makes a decision, and the borrower can track the offer, the simulated payments, and the agreement. Flask and MySQL connect the workflow, and a signed ledger and encrypted storage give us evidence we can verify live.

## 2. Problem understanding

> Imagine a small shop owner requesting a loan. Their identity proof, income details, and repayment terms may be in different forms or messages. The lender has to bring those pieces together. If the borrower later disputes a rate or payment, both sides need to see the same terms and the order in which decisions were made.

Borrowers need clear terms, status, and evidence of what they accepted. Lenders need verified account access, consistent assessment inputs, and a way to record reasons. Administrators and auditors need to reconstruct events. A trained model gives a consistent risk indication for matching inputs. A signed ledger can expose changes to the history. Contract rules reject invalid transitions before a simulated transfer is recorded. Content addressing helps detect changes to stored documents.

## 3. Proposed solution

1. A new borrower selects a fictional profile from the registry, enters an ID, and completes OTP verification. The app issues a generated demo password and signs the profile. Existing accounts use their assigned password and an OTP at each login. An administrator approves a newly registered lender before it can sign in.
2. The borrower provides the loan category, amount, tenure, sample income, and employment. The backend supplies obligations, repayment history, and other synthetic bank inputs and routes submissions to approved lenders in that category.
3. The NumPy model returns a category, class probabilities, four influential factors, and a model version. The submitted application retains the report. The lender uses it alongside the synthetic financial snapshot.
4. A routed lender offers terms or declines with a reason. The borrower may accept an offer. Acceptance selects one lender and closes competing offers. If all routed lenders have decided and no offer remains open, the request closes as rejected.
5. Only the selected lender can disburse an accepted loan. The borrower can repay an active loan up to its outstanding balance. These operations record simulated transfers, receipts, notifications, and signed events.
6. The supporting document and generated agreement are encrypted and stored by CID. Authorized roles can open them. The dashboard shows the application status, repayments, timeline, documents, and notices. A verifier can check signed history and, with an admin export and a trusted public key, verify the chain offline.

> The benefit is traceability. The model report the lender reviewed, the offer the borrower accepted, and the later repayment are tied to the same application number.

## 4. Technologies used

| Technology | What it does and why we use it here |
|---|---|
| Python | Runs the backend, validation, model, contract checks, and cryptographic integration in one language. |
| Flask | Serves the UI and JSON API. Routes call the lending service and request hooks enforce authentication, write checks, and storage boundaries. |
| HTML | Defines the page, modal, and form structure used for role dashboards and the public calculator. |
| CSS | Controls the shared visual design and responsive behavior so the same workflow works on a smaller display. |
| JavaScript | Handles form events, calls same-origin APIs, and renders returned data. The browser remembers the English or Telugu preference locally. |
| MySQL and MySQL Connector/Python | Stores users, requests, sessions, documents, and events in the existing `finforge` database. Connector/Python binds parameters and commits related row changes in an InnoDB transaction. |
| NumPy | Standardizes feature vectors, calculates gradients during training, and evaluates trained weights with matrix operations in Flask. |
| ML model | Multinomial logistic regression learns to distinguish three synthetic categories. It provides a reproducible indication and explains the direction and strength of influential features. |
| Digital identity and Ed25519 | A local authority signs claims containing the account ID, role, and SHA-256 hash of the canonical profile. The backend validates the signature against its trusted key and checks the claims against the account. |
| Hash-linked ledger | Each event contains the previous hash. The backend recomputes its SHA-256 hash and verifies an Ed25519 signature, so changes and broken links can be detected. |
| Smart contract simulation | Python rules restrict lender decisions, acceptance, release, and repayment to allowed actors and states. The rules execute inside the loan request workflow. |
| AES-GCM and content-addressed storage | Encrypts bytes before computing a CIDv1 and sends copies to three loopback HTTP nodes. Retrieval checks the content hash and authenticated encryption before exposing plaintext. |
| Cookie sessions and email OTP | A correct password starts an OTP challenge. After successful verification, the browser receives an opaque session cookie, and the server keeps a token hash with an expiry. |
| CSRF protection | Authenticated writes must include the session’s CSRF value. Write requests also require JSON, the application header, and a same-origin check when the Origin header is supplied. |
| REST-style JSON APIs | Provide the browser with concrete operations such as preview, apply, offer, repay, retrieve document, and verify ledger. Some routes are action endpoints that use POST. |

## 5. Complete system architecture

```mermaid
flowchart TD
  UI["Browser · HTML, CSS, JavaScript"] -->|"Same-origin JSON + cookie"| API["Flask routes and request checks"]
  API --> Auth["Password, email OTP, session, signed identity"]
  Auth -->|"OTP only"| SMTP["Brevo SMTP or local demo inbox"]
  API --> Book["Lending service"]
  Book --> ML["NumPy model + fictional bank registry"]
  Book --> Rules["Python contract rules"]
  Book --> Chain["SHA-256 / Ed25519 ledger"]
  Book --> Vault["AES-GCM vault and CID gateway"]
  Vault --> Nodes["Three local HTTP storage nodes"]
  Book --> SQL["MySQL finforge · accounts, loans, offers, transfers, notices"]
  Chain --> SQL
  Vault -->|"CID metadata"| SQL
  Chain --> Head["Signed head file"]
```

1. A click triggers a same-origin API call. Flask loads a consistent database view and resolves the account from the cookie.
2. Authentication checks the session and signed identity. Write checks enforce request format, the CSRF token, ledger integrity, and route-specific roles.
3. The lending service validates input. Preview joins the sample bank data with the application fields and runs the trained model in the same Python process.
4. Submission, decisions, and transfers update the application state and append signed events. Document bytes go to the vault and MySQL gets the CID and access metadata.
5. MySQL commits the changes with a revision guard. When blocks are appended, the app updates the signed head file after commit. The browser refreshes its role-filtered dashboard from the API.

> If you follow one application number through this diagram, you can trace the request, the model report, the lender decision, the accepted terms, and the simulated receipt.

## 6. Live prototype demonstration

**Preflight.** Use the updated app at [localhost:5051](http://127.0.0.1:5051/) if launched as in the last run. The old bundled copy has previously served port 5050. From the root project, run `$env:PORT='5051'; python app.py` if the updated instance is down and that port is free. Confirm **Explore demo** lists `admin`, `user`, and `lender` and the dashboard identifies MySQL. Keep the existing signed head, keys, and replica folders with the database. Start with **one app process**. Run `python check_setup.py` for a database and SMTP authentication check. An SMTP login check does not verify inbox delivery.

Use separate browser profiles for borrower, lender, and admin. Tabs in the same profile share the session cookie. Sign in off-screen beforehand with account IDs `user`, `lender`, and `admin` and their assigned demo passwords. Have authorized access to the configured mailboxes. Avoid projecting passwords, OTPs, email inboxes, or private settings. For a fresh registration demonstration, prepare a new ID with its own authorized OTP route, or rehearse in a separate local-OTP demo environment. The live demo can meet the identity requirement by signing in with existing accounts. Brevo sender authentication was confirmed during setup, while delivery to the live inboxes still needs rehearsal.

| Step | Click and enter | Expected result | Say this and point to the evidence |
|---|---|---|---|
| **1. Identity and roles** | From **Explore demo**, choose `user`, enter the assigned password, and verify the OTP off-screen. Open **Profile → Ed25519 identity credential**. Switch briefly to the prepared `lender` window. | Borrower profile shows **Signature valid**. Lender has a different workspace. Optional fresh path uses **Register → Borrower**, an unused fictional profile, and a prepared ID. | “The password and code prove access to this demo account. The signed credential lets the server check that the profile and role match the claims it issued. Approval and access are checked on the backend.” **Evidence:** signature, claims, and separate role menus. |
| **2. Application** | Borrower → **New application**. Select **Personal**, enter **₹4,50,000**, **24 months**, **₹65,000** income, and **Demo Studio** employment. Keep the demo IFSC. Download then attach the provided synthetic sample as a supporting document. Click **Preview risk** before submitting. | Form accepts the demo inputs. Repayment history and obligations come from the fictional bank profile on the server. | “The borrower enters request details. The backend supplies sample financial history so the borrower cannot overwrite it in the form.” **Evidence:** Profile repayment history and form. |
| **3. Model** | Expand the risk explanation. Optionally change amount to **₹9,00,000**, preview again, then restore **₹4,50,000** and **Submit application**. Note the application ID. | Preview shows Low, Intermediate, and High probabilities and influential factors. Submission shows the retained report and timeline. The category may remain the same as probabilities shift. | “These values come from the model running on the inputs you see. On a fresh demo profile, the credit score and payment burden help explain the initial result. The report is decision support for the lender.” **Evidence:** preview versus saved report, version, and risk event. |
| **4. Lender decision** | Lender → refresh → **Applications** → open the same ID. Review the sample financial inputs. Click **Approve & offer**, use **9.00%**, **Reviewed demo profile** as reason, and **Monthly instalments** as terms. Borrower refreshes. | An offer appears with the reason, rate, and estimated cost. To show a decline, use a separate request so this loan can continue. | “Only the routed lender can see and decide on this request. Approval creates an offer. I can point to the reason and the terms before the borrower accepts.” **Evidence:** corresponding lender and borrower views. |
| **5. Ledger** | On the loan, expand **Loan timeline**. Then open **Ledger → Verify chain → Test tampering**. | Stored chain verifies. Modified in-memory copy fails. Expand an event to show `hash`, `previous`, `height`, and `signature`. | “Application, assessment, and offer events are linked. In this test we change an event in a temporary copy. Its recomputed hash fails the check.” **Evidence:** valid result followed by detected tampering. |
| **6. Contract** | Before acceptance, lender → **Test an invalid contract action → Run invalid action**. Then borrower → **Accept** the offer. Refresh lender → **Disburse** → confirm. Refresh borrower → **Make a repayment** and pay the displayed due amount. | Invalid release reports a revert with no transfer. After acceptance the selected lender can simulate release, and repayment reduces the balance. Paying the full remaining balance changes the loan to **Completed**. | “The backend enforces the state and the actor. Here’s the refused release. After acceptance, the selected lender can release the funds in the simulation. This repayment changes the outstanding balance.” **Evidence:** failed event, valid transfer, and updated schedule. |
| **7. Storage** | Open the submitted **Supporting document**, then open **Loan agreement** under the funded loan’s **Documents**. Show the CID and click **Download text** if needed. | The earlier attachment and generated agreement retrieve with matching CIDs. The modal reports the storage nodes that returned valid content. | “We uploaded a sample supporting document during submission. The app generated the agreement at disbursement. Both went through the same encryption and CID workflow, and you can see the bytes were retrieved from the local test nodes.” **Evidence:** CID, verified content, and storage node count. |
| **8. Final dashboard** | Borrower → **Applications**, **Transactions**, and **Notifications**. If time permits, admin → **Accounts** or **Products**. | Show the accepted or active state, payment and remaining balance, notices, and role-specific admin controls. | “This is the same application ID from the start. We can follow the signed identity, model result, lender decision, agreement, and simulated repayment. Notices and the timeline give the borrower a record of the process.” **Evidence:** one end-to-end trail. |

**Rehearsal shortcuts.** Save a fresh **Review** application for the live offer. Keep a separate **Active** loan ready for the repayment and document demo if time is tight. Say when you switch IDs. Keep a screenshot or recording of a successful rehearsal, an anonymized signed export, and the model sample input/output. These are fallback evidence and should be identified as prepared material.

## 7. Five mandatory technologies and evaluation evidence

The official guide’s minimum evidence is on page 2. Its rubric gives **15 marks each** to ledger, AI/ML, and the working prototype, and **10 marks each** to identity, contracts, and storage. Give each component visible evidence.

| Component | Working implementation and evidence | Scope to state aloud |
|---|---|---|
| Digital identity | Canonical profile hash inside an Ed25519-signed credential. Server verifies signature, trusted key, subject, role, and profile hash. Password plus one-use OTP gates the session. Show **Profile** and the two role dashboards. | The identity is synthetic. The platform issues credentials through its local authority. OTP proves control of a configured inbox. |
| Tamper-evident records | Canonical blocks link hashes, carry signatures, and commit to the latest loan state. Show a stored event, valid verification, and the modified-copy test. | A local single-authority ledger. Access to the signing key and history would weaken the trust boundary. Keep the public key and a signed export independently when demonstrating offline verification. |
| Smart contracts | Role and state guards apply to decisions, selected-lender release, and balance changes. Demonstrate a failed release and a valid repayment on the same workflow. | Rules execute in Python. The state changes and simulated receipts are real application records. The funds are fictional. |
| AI/ML | Synthetic dataset, genuine logistic regression training, stored weights, and live inference. Show the figures in the model panel and connect one factor to the inputs. | Report class probabilities describe synthetic labels. Validation does not predict real repayment behavior or establish fairness. |
| Document storage | AES-GCM encryption, CIDv1 addressing, and three separate local HTTP endpoints. Show attachment upload, stored CID, and retrieval. | An equivalent local test setup. Nodes share one host and one process, so independent failure domains and public IPFS are future work. |

## 8. AI/ML technical explanation

**Data.** `risk.py` generates **9,000 reproducible synthetic rows** using NumPy seed **704**. No real customers, external datasets, or bank API supply the training data. The generator uses a noisy formula to create fictional labels based on repayment pressure, obligations, late payments, credit score, balance, category, and term. Source data is saved in `model/sample.csv`.

**Inputs and preprocessing.** Nine source fields include category, amount, months, income, existing loan count, balance, demo credit score, late-payment count, and monthly obligations. The pipeline log-transforms skewed fields, one-hot encodes six categories, and derives payment-to-income and balance coverage. Training means and standard deviations are reused at inference. Profile names, addresses, and other identity fields do not enter the model.

**Training and test.** Multinomial logistic regression starts with zero weights and uses **1,100** regularized gradient steps on **7,200** rows. Softmax scores three classes, and the highest probability chooses **Low**, **Intermediate**, or **High**. The saved artifact matches **1,477 of 1,800 held-out synthetic labels (82.06%)**. The holdout is from the same generator. This is evidence the training pipeline works on the fictional task, with no real-world predictive or fairness claims.

**Worked example.** The seeded fictional profile starts with a demo credit score of **834**, balance **₹2,10,000**, and no external loans, obligations, or late payments. For the **₹4,50,000 / 24 months / ₹65,000** Personal request, the saved and reproduced example gives **Low**, with **99.85% Low**, **0.15% Intermediate**, and **0.00% High** after rounding. The credit score is its strongest displayed factor, followed by payment-to-income, late payments, and existing loans. A larger amount of **₹9,00,000** with everything else held fixed gave **96.64% Low** in the same isolated model check. Active or accepted loans in the live database can change the app’s inputs, so read the actual output rather than reciting a guaranteed percentage.

> The model adds weighted feature values to get its class scores. Our explanation compares the high-risk and low-risk scores. A negative contribution pushes the comparison toward low risk. That explains what influenced this prediction. It does not establish that the factor causes default.

**Run it.** Starting `python app.py` loads `model/weights.json`. There is no separate AI server. The borrower preview calls `POST /api/preview`. Running `python risk.py` regenerates the dataset, weights, and sample predictions, so use the shipped artifact during the live demo.

## 9. Database and backend explanation

| Data | Actual MySQL tables |
|---|---|
| Accounts and access | `users`, `sessions`, `challenges`, `attempts` |
| Loan workflow | `products`, `loans`, `routes`, `offers`, `transfers` |
| Evidence and user updates | `blocks`, `documents`, `notices` |
| Compatibility and revision | `application_state` holds the revision and a mirrored snapshot. The app loads records from the relational tables’ per-row `app_data` representations. |

The adapter preserves imported keys such as `kuser` alongside the application ID `user`. The additive migration checked existing row identities, added missing workflow fields and indexes, and widened challenge IDs for the SHA-256 token hashes. Passwords remain Werkzeug scrypt hashes. Documents store a CID and access metadata in SQL, with ciphertext in the replicas. Ordinary activity notices remain in the dashboard and local SMTP sink. Brevo handles OTP delivery.

The app uses a consistent read snapshot and a MySQL transaction with a revision row lock. Bound parameters are used for values and table names come from the adapter’s fixed mapping. Protected POSTs pass through JSON, origin and CSRF checks before the lending rules run. Invalid inputs get a useful error, missing sessions get 401, forbidden operations get 403, conflicts get 409, and unavailable storage can get 503. The loan service rolls back failed contract changes, then records a separate signed failure where applicable. The signed head is updated after the MySQL commit.

| Actual endpoint | Example input | Response or behavior |
|---|---|---|
| `GET /api/samples` and `POST /api/register` | Select an available fictional profile and send it with its sample ID, account ID, and role. | Registration returns an OTP challenge with status 202. OTP completion returns the new demo credentials once. |
| `POST /api/login` and `POST /api/otp/verify` | `{"id":"user","password":"<demo password>"}`, then `{"challenge":"<returned token>","code":"<email code>"}`. | Login returns 202 with the challenge and timers. Successful OTP verification returns the role and CSRF token and sets the `lw` cookie. |
| `GET /api/dashboard` and `POST /api/logout` | Existing browser cookie. Logout also needs the CSRF value. | Role-scoped dashboard or session revocation. |
| `POST /api/preview` | `{"category":"Personal","amount":450000,"months":24,"income":65000}`. | Risk report with label, probabilities, factors, inputs, and model version. |
| `POST /api/apply` | Preview fields plus `"employment":"Demo Studio"` and `"ifsc":"DEMO0000001"`. An optional `attachment` contains synthetic text. | 201 with a new `loan` ID and its saved `risk` report. |
| `POST /api/loans/1/offer` | `{"bps":900,"reason":"Reviewed demo profile","terms":"Monthly instalments"}`. | An approved offer at 9.00% if the caller is a routed lender and review is open. Related actions include `decline`, `accept`, `reject`, `disburse`, and `repay`. |
| `POST /api/loans/1/repay` | `{"amount":5000,"expectedPaid":0}`. | Records a simulated payment only if state and balance allow it. Invalid contract execution returns 409 with `reverted:true`. |
| `POST /api/documents/1` | `{}` with the session and CSRF token. | For an authorized caller, returns `text`, `cid`, and verified `replicas`. The document ID is mapped to its CID internally. |
| `POST /api/verify` and `POST /api/export` | `{}` for verification or `{"tamper":true}` to test a copy. Admin session for export. | Verification returns integrity status. Export returns ordered blocks, signed head, and public key. |
| `POST /api/admin` and `POST /api/seen` | Admin action example `{"category":"Gold","status":"Paused"}`. Mark notices read with `{}`. | Admin updates permitted accounts or product availability. Each signed-in user can mark their own notices read. |

Use the actual demo’s loan and document IDs instead of the example number `1`. POST requests send `Content-Type: application/json` and `X-Lendwell: demo`. Authenticated writes also send `X-CSRF`.

## 10. Development process

Use this sequence to tell the development story. Treat the official guide’s 24-hour timetable as a recommendation and fill in what your team actually did.

1. Translate the judging guide into one borrower-to-repayment journey with evidence for each mandatory technology.
2. Design the roles, loan states, storage references, and shared application ID. Decide what evidence needs signing.
3. Build the browser forms, dashboards, and JSON routes. Keep the electronic loan actions in the Flask service instead of the browser.
4. Connect the model, signed identity, ledger, contract rules, and document vault into that service.
5. Adapt storage to the existing `finforge` MySQL tables. Preserve user IDs, hashes, blocks, and document references. Configure approved OTP recipient routes.
6. Exercise permissions, duplicate or early disbursement, overpayment, ledger verification, and replica recovery. Rehearse with separate role windows and fix integration issues before presenting.

> We kept the user journey as the integration test. We could point to a visible result from each component on the same application, instead of showing five unrelated screens.

## 11. Key features and innovation

- **Most important feature:** The loan timeline connects decisions, terms, and repayments to the same signed history.
- **Most technically challenging feature:** Preserving the signed ledger and existing records while translating between MySQL’s table structure and the app’s canonical record format.
- **Most distinctive feature:** An explainable risk result is attached to a lender’s decision workflow with signed events, conditional releases, and content-addressed documents.
- **Greatest borrower benefit:** The borrower can compare available offers, see total estimated repayment, accept one, and track the balance. The current seed has one approved Personal lender. A second approved lender for the same category is needed to show live comparison.

A basic digital form captures a request. Lendwell also lets a judge trace what happened from the signed identity through an authorized decision and down to a verified document and simulated receipt.

## 12. Challenges and solutions

| Problem | Why it happened | Fix and result |
|---|---|---|
| Existing accounts and audit evidence had to survive the storage change. | The original backend and relational import used different row layouts. | Inspected the real tables, compared protected fields and keys against the previous snapshot, and used additive migrations. The relational reader loaded the existing roster and verified the chain. |
| OTP requests could reach password verification and still fail. | The original challenge key column allowed 50 characters. The app derives a 64-character hash, with a storage key prefix. | Widened the column. Follow-up login and OTP verification succeeded through the relational adapter with the local inbox. |
| A verified login was followed by an unauthorized dashboard. | The stored session key and the key prefix expected by the app did not match. | Normalized session mapping. The admin dashboard returned 200 after OTP verification. |
| Unchanged ledger rows triggered a storage conflict. | Optional fields could be represented as null or omitted in the old snapshot format. | Normalized the representations before comparing old blocks. Original signed evidence stayed intact. |
| Regression tests expected old accounts. | The demo roster changed to three seeded roles. | Updated test fixtures and created extra lenders inside isolated tests for offer competition. The 16-test run later passed. |
| The test browser reached an old app copy. | Port 5050 was already serving the older bundled version. | Started the workspace app on 5051. Check the three IDs and language control before presenting. |

The tests use an isolated offline store, a simulated Firebase HTTP endpoint, and SMTP doubles where appropriate. Live MySQL startup and admin OTP with the local sink were verified during integration. The later full live MySQL loan exercise was interrupted, and final live Brevo delivery and browser verification were not completed in the recorded work. Rehearse the full sequence on the target instance before judging and use only evidence actually produced.

## 13. Team contribution

| Speaker | Fill in verified responsibilities | Suggested handoff |
|---|---|---|
| [Member 1] | [Frontend, form validation, dashboard, and demo operation] | “Now [name] will show how the same request reaches the lender.” |
| [Member 2] | [Flask, identity, MySQL mapping, or OTP integration] | “That application is now stored. [Name] will explain the model report.” |
| [Member 3] | [Dataset, model training, evaluation, or explanation UI] | “The model informs the decision. [Name] will show what happens after approval.” |
| [Member 4] | [Ledger, contract, vault, or testing] | “These are the records we can verify at the end of the workflow.” |

**Answer for “What exactly did you do?”**  
> I owned [specific feature]. In [real file or screen], I changed [specific behavior] because [problem]. I checked it by [test or demo]. I worked with [teammate] to connect it to [their area].

Use the template only after agreeing on actual responsibilities. Each speaker should be able to name one file, one decision, and one result they can demonstrate.

## 14. Project impact

Borrowers get clearer terms, a shared record of what they accepted, and a visible outstanding balance. Lenders get a consistent set of synthetic inputs and an explanation they can review before making a decision. Administrators can manage account status and product availability, and auditors can inspect verified history. A future validated version could support student lending, microenterprise credit, or institutional workflow audits. The current prototype uses fictional profiles and simulated transfers. No measured speed, adoption, or real default-rate improvement was established.

## 15. Future enhancements

- Validate and calibrate models with appropriately governed representative data, monitor performance and fairness, and improve explanations for human reviewers.
- Add independent credential issuance, revocation, and key custody. Explore selectively disclosed credentials.
- Deploy audited contracts to a test network, and define recovery, monitoring, and migration procedures.
- Connect to a private IPFS test cluster with independent hosts, encrypted content, and documented pinning and recovery.
- Scale the backend with narrower SQL reads, durable notification jobs, a coordinated signing/checkpoint process, and measured load tests.
- Add evidence-backed fraud indicators and lender analytics after defining the allowed inputs and validation criteria.

## 16. Thirty likely judge questions

### 1. Who is the platform for, and what problem does it solve?

**Detailed.** A small borrower may have to submit information, receive terms, and track payments through different channels. The lender needs usable evidence and the administrator needs a history. We use one application ID to connect the assessment, decision, terms, and payments.

**15–20 seconds.** “We designed it for borrowers who need to see where an application stands and lenders who need a clear record of their decision. In the demo, one application number takes you from the risk assessment all the way to the repayment receipt.”

### 2. What do you offer beyond an online loan form?

**Detailed.** The platform incorporates offer reasons, estimated total costs, conditional release, and repayments. Each stage produces evidence the same borrower can revisit. A second routed lender can provide a competing offer if one is approved for that category.

**15–20 seconds.** “The form is only the beginning. The borrower can review terms, accept an offer, and track repayment. When a judge asks what happened at any stage, we can open that application’s timeline and verify the records behind it.”

### 3. How does a browser action reach the database?

**Detailed.** JavaScript sends a JSON request to Flask. Request hooks load the authenticated account and validate protected writes. The service runs the business rules and the storage adapter uses bound SQL parameters to commit changes. The dashboard then reads a role-filtered projection.

**15–20 seconds.** “A button click calls a Flask route. Flask checks the user and the submitted fields, and the Python service runs the workflow. The adapter saves the related changes to MySQL, then the dashboard reloads the data visible to that role.”

### 4. Why did you choose Flask?

**Detailed.** Its request hooks and JSON routes gave us a compact way to keep the frontend, authentication, contract, and model in one local app. We could call NumPy in process and use a Flask test client to exercise routes without browser automation.

**15–20 seconds.** “Flask gives us the request hooks and API routes we need with a small backend. The trained NumPy model runs in the same Python process, which simplified the hackathon setup and lets us test the whole request path.”

### 5. Why use the existing MySQL tables?

**Detailed.** The database was already populated with approved accounts and signed evidence. Preserving their IDs and hashes kept those relationships intact. We inspected the schema, added compatibility fields where needed, and verified records before backfilling the app’s per-row representation.

**15–20 seconds.** “MySQL already held the user and audit records we needed. We mapped the application to those tables and applied additive changes for missing fields. The existing IDs, password hashes, blocks, and document references stayed in place.”

### 6. Does MySQL store everything in a single JSON row?

**Detailed.** The live adapter loads records from the existing domain tables with one `app_data` representation per row. It also writes corresponding SQL fields. The compatibility table holds a revision and a mirrored snapshot. Some data is duplicated as an integration trade-off.

**15–20 seconds.** “Users, loans, offers, documents, and blocks use their existing MySQL tables. The app reads the structured compatibility data on each row. A separate table coordinates revisions and mirrors the snapshot so the existing transaction model still works.”

### 7. How do you keep a loan change and its ledger event together?

**Detailed.** The request builds a change set. MySQL locks the revision row and commits the domain rows and ledger append in one transaction. The signed head is a separate file updated afterward, so a crash in that gap can require a consistent restore.

**15–20 seconds.** “The loan updates and audit blocks commit in the same MySQL transaction. A revision check prevents a stale view from overwriting newer data. The signed head file is updated afterward, and startup checks that it agrees with the database.”

### 8. What happens when a borrower registers?

**Detailed.** The server validates the selected profile against a fictional registry and starts a short-lived OTP challenge. Successful completion creates the account, saves a scrypt hash of the generated demo password, and adds the credential and registration evidence.

**15–20 seconds.** “Registration starts with a fictional profile and email verification. Once the code is verified, the server creates the account and signs a commitment to the profile. The generated demo password is shown once, and the database stores its hash.”

### 9. What does the digital identity actually verify?

**Detailed.** The issuer signs claims that bind the account ID and role to a hash of the canonical profile. The backend compares the proof’s public key to the local trusted key and checks the current profile. It demonstrates integrity and issuer authenticity for a demo identity.

**15–20 seconds.** “The proof tells us that our demo issuer signed this account ID, role, and profile hash. If someone changes the profile, the hash will differ. The check is against our fictional registry and local signing authority.”

### 10. What is the difference between the password, the OTP, and the session?

**Detailed.** The password hash verifies the assigned credential. An OTP verifies access to the configured inbox and is bound to a purpose and challenge. The successful second step issues an opaque cookie, whose hash and expiry let the backend recognize later requests.

**15–20 seconds.** “The password starts login, and the one-time code confirms access to the configured inbox. After that, the cookie lets the browser continue the session. The backend keeps a hash and expiry for that session rather than storing the raw cookie token.”

### 11. Can someone change the role in the browser?

**Detailed.** Browser controls are convenience only. The server gets the account from the session and verifies its signed role, activation, and approval. Lender decisions also require a route to the loan. Admin operations check the server-side role separately.

**15–20 seconds.** “The browser can hide or show buttons, but it cannot grant access. Flask reads the role from the authenticated account, verifies its signed proof, and checks whether that lender is assigned to the loan before accepting a decision.”

### 12. How do you protect API writes and SQL queries?

**Detailed.** Writes must be JSON and carry the expected app header. The backend checks supplied origin and requires the session’s CSRF token for authenticated writes. Request values are validated and bound through Connector/Python. SQL identifiers are fixed adapter mapping values.

**15–20 seconds.** “Protected writes need a valid session and matching CSRF token. The service also checks types, amounts, state, and ownership. At the SQL layer, request values are passed as parameters, so they are handled as data.”

### 13. Where did the model data come from?

**Detailed.** `risk.py` generates 9,000 synthetic examples with a fixed random seed. Labels come from a noisy fictional relationship that includes factors such as payment burden and late payments. The generator and data file can both be inspected.

**15–20 seconds.** “We generated 9,000 fictional loan records with a reproducible seed. The generator assigns noisy demo risk labels from financial factors. That gives us a repeatable way to train and test the model without using real customer records.”

### 14. Why logistic regression and how did you train it?

**Detailed.** A three-class linear model is small enough to train and explain. NumPy computes standardized features and gradient updates against the training labels. Softmax turns the final class scores into probabilities. The deployed app loads saved weights at startup.

**15–20 seconds.** “We chose multinomial logistic regression because we need three categories and an explanation we can trace. NumPy trains the weights on labeled examples. During the demo, the app loads those weights and calculates a prediction for the request.”

### 15. What does the reported accuracy mean?

**Detailed.** The saved model matched 1,477 of 1,800 held-out labels, about 82.06%. Training used 7,200 separate rows from the same synthetic generator. The result measures agreement with fictional labels and does not establish calibration, fairness, or accuracy on real borrowers.

**15–20 seconds.** “The saved model matched 1,477 out of 1,800 held-out synthetic labels, or about 82 percent. That result tells us how it performed on the generated task. We would need representative real-world data and independent validation for lending use.”

### 16. Why did the sample application get Low risk?

**Detailed.** In the documented sample the borrower has no external obligations or late payments, a synthetic score of 834, and a payment-to-income proxy of about 29% before interest. The largest model contribution favors Low. Active platform loans can change the live example.

**15–20 seconds.** “In the saved example, the borrower has a high demo credit score, no existing obligations, and no late payments. The explanation ranks these factors by how they shift high versus low risk. I’d use the inputs on this screen to explain the live result.”

### 17. Can a borrower or lender override the score?

**Detailed.** The borrower can change application inputs like amount and income. The backend obtains bank history and existing commitments and recomputes the report at submission. A lender records a decision and a reason. It does not edit the saved model output.

**15–20 seconds.** “The borrower can change the request and preview a new result, but the server supplies the demo bank history and recomputes the report on submission. The lender can disagree with the indication and make a reasoned decision.”

### 18. What exactly goes into a block?

**Detailed.** A block has a height, predecessor hash, timestamp, actor, optional loan ID, event, and canonical payload. The app hashes that record and signs the hash. For loan events the payload includes a commitment to the related business records.

**15–20 seconds.** “A block records who acted, when, and what happened, plus the previous hash. We hash that content and sign the result. Loan events also include a hash commitment to the associated application state.”

### 19. Why use a hash and a signature?

**Detailed.** A hash changes when the content changes. Someone who can edit a row could also compute another hash. The signature shows whether the trusted private key signed that hash. Linking blocks and checking the signed head supports detection of reordering or truncation.

**15–20 seconds.** “The hash helps us detect changed bytes, and the signature helps us check who authorized that hash. The previous hash connects the record to its neighbors. We also verify the signed head, which helps detect a shortened chain.”

### 20. What does “Test tampering” change?

**Detailed.** It alters the event field of one block in an in-memory copy. The verifier recomputes the hash and reports a mismatch at that height. Running normal verification again checks the original records.

**15–20 seconds.** “The test changes one event in a temporary copy and runs the same verifier. You can see the block where it fails. When we verify the normal chain again, its original history still passes the check.”

### 21. Who signs and verifies your blockchain?

**Detailed.** A local Ed25519 authority signs events. Authorized users can run whole-chain verification and view permitted records. An administrator can export signed history for an observer, who uses a separately trusted public key. There is no independent validator network or dedicated auditor login.

**15–20 seconds.** “Our app has one signing authority. Signed-in users can run verification and see the history they’re allowed to view. An admin can export the signed chain so an auditor can verify it with a public key they already trust.”

### 22. What makes disbursement valid?

**Detailed.** The loan must be Accepted and the chosen offer must be the one selected by the borrower. The caller must be the selected lender and approved. Release changes the state to Active and records the agreement, simulated transfer, and receipt. A second release fails.

**15–20 seconds.** “An offer alone does not release funds. The borrower must accept it, and the selected lender must be the one calling disbursement. The state changes to Active after release, which blocks a second disbursement.”

### 23. What happens on an excessive repayment or stale balance?

**Detailed.** The loan must be Active, the payer must be the owner, and the amount must fit the remaining balance. The browser sends its last observed paid total to detect a stale screen. A rejected contract execution records a failure without a transfer.

**15–20 seconds.** “We check that the borrower owns an active loan and that the payment fits the remaining balance. If the amount is too large or the balance has changed, the operation fails. There is no successful transfer to reconcile.”

### 24. Is the storage actually IPFS?

**Detailed.** The app uses three separately addressed local HTTP nodes and CIDv1 with a raw codec and SHA-256 multihash. This demonstrates the content addressing, replication, and retrieval expected of an equivalent test environment. The nodes share the laptop and Flask process.

**15–20 seconds.** “We implemented the equivalent test environment allowed by the guide. Three local HTTP nodes store the encrypted blocks by CID. We can show storage and retrieval now. A private IPFS cluster on separate hosts is a future deployment step.”

### 25. How do you store and retrieve an agreement?

**Detailed.** Disbursement generates the agreement. The vault encrypts it with AES-GCM and a fresh nonce, computes the CID from ciphertext, and requires writes to two nodes. Opening the record checks authorization, verifies the returned ciphertext matches the CID, and decrypts it. One valid replica can satisfy a read.

**15–20 seconds.** “The agreement is encrypted before we compute its CID. MySQL stores the CID and access metadata. When an authorized person opens it, the server checks the bytes against the CID and verifies the encryption before displaying the agreement.”

### 26. What happens if a copy is corrupted or the key is lost?

**Detailed.** The vault rejects replicas whose hash no longer matches the requested CID and can recover from another valid replica. An isolated regression test changed one copy and recovered from two others. Loss of the AES key prevents decryption and requires recovery from protected backups.

**15–20 seconds.** “A corrupted replica fails the CID check, so we can read another valid copy. The test suite demonstrates this by recovering from two healthy nodes. The encryption key is separate and must be backed up securely for recovery.”

### 27. What happens if MySQL or email is unavailable?

**Detailed.** An unreachable database makes storage unavailable rather than silently switching to another data set. A failed SMTP send prevents OTP issuance through that request. An authenticated relay does not guarantee delivery. The local OTP transport is a deliberate setting for a separate rehearsal.

**15–20 seconds.** “An unavailable database prevents the request from completing. An SMTP send failure stops that login attempt. If inbox delivery is unreliable during evaluation, we use an already authenticated role window or a clearly labeled local rehearsal.”

### 28. How does this implementation scale?

**Detailed.** Each request loads a snapshot and write checks may verify the full chain. Local peers share one process, and state transitions serialize through a revision. Production would require better targeted reads, durable jobs, independent storage, coordinated signing, observability, and load testing.

**15–20 seconds.** “This is a single-process prototype with snapshot reads and serialized changes. For larger volumes, we would narrow database reads, make notification work durable, move storage to independent hosts, and measure throughput before making performance claims.”

### 29. What did you test?

**Detailed.** The recorded 16-test run covered isolated loan and role workflows, the model, local email, mock relay routing, ledger checks, and replica recovery. The live integration reached MySQL-backed startup and admin login with a local OTP. A full live MySQL loan rehearsal and Brevo inbox delivery still need to be confirmed.

**15–20 seconds.** “Our automated tests cover valid and invalid loan operations, permissions, ledger tampering, and document recovery. We also verified MySQL startup and admin login with the local inbox. We report live email and full-flow rehearsal separately from automated results.”

### 30. What was your contribution?

**Detailed.** Name the exact module, your change, why it mattered, and how you checked it. A database contributor might explain the challenge key mismatch, the migration, and the login result. Use that example only if it matches your work.

**15–20 seconds.** “I owned [actual component]. I worked on [specific change] so that [specific user or system behavior]. I checked it using [real test or demo], and I coordinated with [name] to connect it to [their component].”

## 17. Difficult follow-up questions

| Judge challenge | Answer aloud |
|---|---|
| Why blockchain when MySQL already stores everything? | “MySQL holds the records. The signed chain lets us verify the order and integrity of those records against a trusted key and signed head. They solve different parts of the same audit problem.” |
| Why use AI here? Could rules do the same thing? | “Rules are right for loan permissions and transitions. The model learns how to combine several inputs for a demo risk indication. Our labels come from a synthetic generator, so real lending benefit remains a question for validation.” |
| How do you prove the outputs are not random? | “The browser calls real inference with fixed weights. Hold inputs constant and the result repeats. Change the amount and rerun it. You can also inspect the training code and the saved held-out scores.” |
| What if someone changes an old block or a loan amount in MySQL? | “An altered block in the ledger representation fails the hash, link, or signature check. Changing a committed loan record causes a state-hash mismatch. The app loads `app_data` as its record representation, so a manual edit to only a mirrored SQL display column is a different case and may not change the signed input.” |
| Can an admin instantly disburse a rejected loan? | “The workflow restricts release to the selected approved lender when the loan is Accepted. An admin can manage accounts and products. They do not inherit lending or disbursement rights.” |
| What if repayment exceeds the outstanding amount? | “The backend rejects the operation and rolls back the attempted change. For an authorized caller who reaches the contract check, a signed failure event remains visible in the timeline.” |
| Can another lender guess the URL and open the file? | “The route resolves the session on the server and checks the loan routing and document-specific permissions. Guessing a document ID or learning its CID does not authorize access to plaintext.” |
| Where are the documents physically stored? | “The encrypted replicas are in three runtime peer directories, served by separate loopback endpoints. MySQL stores the CID and ownership metadata. A judge can click Open and see which nodes returned valid content.” |
| Is there a real blockchain network or deployed contract? | “We use the guide’s accepted local alternatives. Our signed ledger computes and verifies real hashes and signatures. Python enforces the contract rules, and financial transfers are simulated.” |
| What if someone steals all your keys? | “The local keys are our trust boundary. If a party controls the signing key, database, and signed head, the local verifier alone cannot distinguish a rebuilt history. A separately held export and trusted public key give an independent comparison point.” |
| How will it scale? | “Today it reads snapshots and runs on one host. The next step would be indexed targeted reads, a coordinated ledger writer, independent document storage, and measured load tests.” |
| What if the database goes offline? | “The API reports storage unavailable. It does not move new transactions into a different state store. Recovery requires the matching signed head and runtime keys as well as the data.” |
| Why should a lender trust your system? | “A lender can trace a decision back to its inputs and retained risk report, see the signed sequence, and verify the relevant agreement. A real deployment would also need independent key custody, validated data, and an audited operating process.” |
| What is unfinished? | “Separate auditor accounts, an independent validator network, public or private IPFS infrastructure, and real-money integrations are outside this prototype’s current scope. We can show offline export verification, the local test storage nodes, and simulated lifecycle actions today.” |

## 18. Final closing speech · 30–45 seconds

> A borrower should be able to see what they applied for, why a decision was made, and what they still owe. Lendwell connects those steps in one application. A signed identity controls access, a trained model explains the risk indication, and contract rules control simulated disbursement and repayment. The signed ledger and encrypted document storage let us verify the evidence behind the dashboard. Today we demonstrated that workflow with fictional data and simulated funds. Thank you for your time. We’re happy to open any part of the application or explain the code behind it.

## 19. Five-minute presentation

Use one operator and hand off the speaking role. Sign in beforehand. Keep a practiced **Review** or **Accepted** loan and a separate **Active** loan ready. A complete live application and OTP sequence can exceed five minutes, so use the extended walkthrough in Section 6 if judges allow. In the timed version, replay the full sequence only if each step is ready. If you switch to a prepared application, tell the judges which step was prepared.

| Time | Operator | Speaker’s script |
|---|---|---|
| **0:00–0:30** | Start at the home page. | “Good morning. We’re [team name]. Our project is Lendwell, a prototype for the Smart Lending and Financial Trust Platform challenge. We built a single workflow for a borrower to apply, review an offer, and track simulated repayments with evidence that can be verified.” |
| **0:30–1:00** | Show a sample request or calculator. | “Consider a small shop owner. They need to know the total cost and where the decision stands. The lender needs consistent information, and an auditor needs to know which terms were accepted. When those details are spread across forms and messages, disputes are harder to resolve.” |
| **1:00–1:45** | Show the borrower profile and signed credential, then the form. | “We start with a fictional registry and verify an OTP at sign-in. This signed credential binds the profile and role to the account. The borrower submits one request. Approved lenders in that category can inspect the risk and offer terms. The borrower chooses an offer, and only the selected lender can simulate disbursement.” |
| **1:45–2:30** | Show the architecture diagram. | “The browser calls Flask, which verifies the session and checks the requested action. MySQL stores the application, the decisions, and the ledger events. NumPy runs the trained model. Python enforces the loan rules. The ledger signs events and links their hashes. Supporting documents are encrypted and stored by CID on three local test nodes.” |
| **2:30–3:05** | Preview the filled form. Submit or open the prepared application and point to its ID. | “For this Personal loan, we’re asking for ₹4.5 lakh over 24 months, with ₹65,000 sample monthly income. The bank history comes from the fictional profile. Here’s the model result and the factors behind it. The submitted report is stored with the application.” |
| **3:05–3:45** | Open the same loan as lender. Show an invalid release before acceptance, then the reason and offer. With a prepared accepted/active case, disclose the staging. | “This lender was assigned to the request. A release before acceptance fails and leaves a signed failure event. The lender provides a reason and a rate. Once the borrower accepts, the selected lender can release funds in the simulation.” |
| **3:45–4:30** | Show a valid release or prepared disbursement, make one repayment, open the agreement, then verify and run tamper test. | “This repayment reduces the outstanding amount. The agreement opens with a stored CID and verified replica response. In the ledger we can verify the stored history, then deliberately change a copy and see the integrity check fail.” |
| **4:30–5:00** | Show the final application or dashboard. | “All this evidence belongs to the same lending workflow. The model was trained on synthetic data, our ledger and storage run locally, and every transfer is simulated. What we can show today is how a borrower, lender, and verifier can follow the same request from application to repayment. Thank you.” |

## 20. Last-minute judge preparation

**Ten facts everyone should remember**

1. The browser application is Lendwell. The workspace and MySQL database are FinForge and `finforge`.
2. The official guide accepts a signed local ledger and an equivalent decentralized-storage test setup.
3. Current demo roles are `user` (borrower), `lender` (Personal lender), and `admin`.
4. OTP delivery uses configured recipient routes. The signed profiles stay fictional.
5. The backend provides mock repayment history and obligations.
6. The ML model uses synthetic data and outputs Low, Intermediate, or High with feature contributions.
7. The lender offers terms. The borrower accepts, then the selected lender may disburse.
8. A loan must be Active before repayment, and the amount cannot exceed the outstanding balance.
9. The CID identifies encrypted bytes. An authorized API retrieves and decrypts the document.
10. Tamper testing changes a temporary copy. The app can verify the original history again afterward.

**Five concepts to explain clearly:** signing versus hashing, session versus OTP, class probability versus default probability, offer acceptance versus disbursement, and content identifier versus access permission.

**Five mistakes to avoid**

1. Calling the ledger a public blockchain or the contract deployed.
2. Calling the local CID store live IPFS.
3. Claiming predictive accuracy on real borrowers or promising a particular live model outcome.
4. Trying to compare two real-time offers on the single-lender seed or using the old port and IDs.
5. Showing credentials, inboxes, or real financial documents to judges.

**If you don’t know an answer:** “I can explain what our implementation does. We haven’t measured [specific claim] yet. Our next test would be [one concrete check].”

**If the demo fails:** state what failed. Check port and profile first. If delivery fails, use the already signed-in session. If the next live action can’t proceed, show the prepared run, say it was recorded earlier, and open the related code or test result. If chain verification fails, leave existing records intact and explain what the integrity check detected. Avoid switching databases or rerunning migrations on stage.

**If a feature is unfinished:** describe what the judge can see now and the missing piece. Example: “We can verify an admin export offline with a trusted public key. We have not added a separate auditor account.”

**Who speaks:** [Member 1] opens and operates the screens. [Member 2] explains identity and data flow. [Member 3] explains the live model prediction. [Member 4] covers the contract, document, ledger, and close. Adjust the split to reflect actual contributions.

### Sources and evidence to keep open

- [Official Common Problem Statement & Evaluator Guide](<C:/Users/PRABHAS/Downloads/Problem Statement.pdf>), especially page 2 for minimum evidence, page 3 for marks, and page 4 for safety and deliverables.
- [Flask routes and middleware](app.py), [lending service](service.py), [contract checks](contract.py), and [role-filtered views](views.py).
- [MySQL adapter](mysql_store.py), [additive migration](migrate_finforge_tables.py), [ledger signer and verifier](ledger.py), and [offline verifier](audit.py).
- [Training and inference](risk.py), [model metadata](model/weights.json), and [saved predictions](model/predictions.json).
- [Document vault](network.py), [OTP](otp.py), [frontend actions](web/app.js), and [automated workflow](test_workflow.py).
