# Lendwell

A local smart lending demonstration for FinChain Forge. One application goes to the relevant lenders. A borrower can compare the total cost of each offer and choose one. The administrator can inspect signed events, contract failures, documents and simulated transfers.

**Use fictional data only.** All names, identities, bank profiles, interest calculations, messages and cash movements are simulated. The risk model has no real lending use. Never enter a personal password or upload an actual financial or identity document.

## Start in Windows

1. Extract the whole ZIP into a writable folder. Python 3.13 with the python command on PATH is the tested environment.
2. Double-click **Start-Lendwell.cmd**. If the Python dependencies are missing, it creates a local virtual environment and installs them from requirements.txt. That step needs an internet connection. Once installed, the demo works offline.
3. The browser opens [Lendwell](http://127.0.0.1:5050). Wait for the first set of fictional profiles and encrypted records to be created. Leave the terminal open. Stop with Ctrl+C.
4. Select **Explore demo** or **Register**. Registering issues a one-time display of a generated password. Save it before closing the dialog.

## Manual setup

From the extracted folder in PowerShell, run the following commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On Linux or macOS, use python3 to create the environment and .venv/bin/python for the next two commands. Open http://127.0.0.1:5050 manually. If that port is busy, set the PORT environment variable to an unused port. Run a single server process per project folder.

## Test credentials

| Role | User ID | Demo password |
|---|---|---|
| Borrower with active loan and two education offers | borrower | Demo!Lend26 |
| Additional fictional borrowers | demo1, demo2, demo3, demo4 | Demo!Lend26 |
| Home lenders | home1, home2 | Demo!Lend26 |
| Personal lenders | personal1, personal2 | Demo!Lend26 |
| Vehicle lenders | vehicle1, vehicle2 | Demo!Lend26 |
| Education lenders | education1, education2 | Demo!Lend26 |
| Business lenders | business1, business2 | Demo!Lend26 |
| Gold lenders | gold1, gold2 | Demo!Lend26 |
| Pending Gold lender | elmfinance | Demo!Lend26 |
| Administrator | admin | Generated locally on first launch in runtime/admin.txt |

The local administrator has no public registration route. Keep runtime/admin.txt private and remove it after securely noting the demo credential. To rotate the credential and invalidate all existing administrator sessions, stop the server and run **python rotate_admin.py** with the same interpreter. The new local credential is written to runtime/admin.txt.

## Quick demonstration

Use **borrower** in a normal browser and **personal1** in a separate browser profile or private window. Tabs within one profile share login cookies. Use the refresh icon after the other person acts.

1. Register a borrower with a fictional profile, or use the seeded borrower. Open **Profile** to inspect the signed identity and mock repayment history.
2. Choose **New application**, select Personal and preview the risk. Choose **Download sample** to get an allowed synthetic attachment, then select it in the file picker. Submit and note the application number.
3. In the lender workspace open that number. Review the application, risk, documents and history. Before approval, use **Test an invalid contract action** below the timeline heading. Inspect the rejection. Choose **Approve & offer**, enter a rate and reason, then send. Repeat with personal2 for comparison. Lenders can also decline with a reason.
4. Return to the borrower. Refresh, compare the two offers and accept one. All competing offers close. Only the chosen lender can disburse.
5. Refresh as the selected lender and simulate disbursement. Return to the borrower, open the agreement and make one repayment. Enter the remaining balance to close the loan. Repayments have no real value.
6. Sign in as admin. Review **Accounts**, approve elmfinance, inspect **Documents**, then use **Ledger** to verify the chain, test tampering on a copy, filter contract failures and export signed records.

See **DEMO.md** for a five-minute presentation and **TECHNICAL.md** for architecture, permissions, API, ML, storage and contract details.

## Reproduce the evidence

From the project directory with dependencies installed, run the commands below. The included trained model makes retraining optional.

```text
python test_workflow.py
python risk.py
```

The test suite creates a separate temporary installation. It checks eight groups of behavior, including a damaged storage replica, invalid transfers, authorization and a modified database record. **evidence/tests.txt** records the run. **evidence/browser.txt** summarizes the separate Chrome walkthrough. The included example CIDs and hashes belong to the temporary run. Fresh keys, timestamps and random encryption nonces produce different values in each installation.

In **Profile**, expand the signed credential and copy the 64-character publicKey from a trusted session. In the admin **Ledger**, export the JSON. Supply the file path and independently obtained key to the offline verifier.

```text
python audit.py path/to/lendwell-audit.json PUBLIC_KEY_HEX
```

The export contains demo activity across all users. Keep it local. An altered event, missing block, broken link, different public key or invalid signed head fails verification.

## Operational limits

- This single-machine prototype uses a local signing authority, a hash-linked ledger, Python contract rules and three local content-addressed HTTP nodes. It does not run a public chain, an EVM, a public IPFS network or independent consensus.
- SMTP goes only to a loopback test receiver. Registration, login and lifecycle messages are saved in runtime/mailbox as .eml files. The notification inbox shows delivery status. To use an existing local non-relaying test receiver such as Mailpit, set LOCAL_SMTP_PORT before startup. Leave it unset for tests. No external email credentials are required.
- The generated admin password file, signing key, encryption key, database, signed head, messages and replicas live under runtime. Do not publish this directory. To create a fresh demonstration, extract the original ZIP into another folder. Keep a consistent backup of the entire stopped runtime if persistence matters.
- Use the local loopback URL only. The development server, session storage and key files are designed for a trusted laptop. A person controlling that laptop and the signing key can replace local history. A signed export held separately can provide a comparison point.
- Profile choices come from a fictional registry. Attachments accept only short synthetic .txt or .csv text starting with DEMO:. The data checks cannot guarantee arbitrary typed text contains no personal information. Use the built-in examples.
- The seeded inbox may take a few seconds to drain. Reminders are generated when a loan is funded and when a payment changes the remaining balance. There is no calendar scheduler. Dashboard refreshes on navigation, actions or manual refresh.
- Rates and schedules are illustrative. Model scores describe synthetic classes. Real-world fairness, representativeness, calibration and default prediction have not been established.
