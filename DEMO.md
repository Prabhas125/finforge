# Lendwell | Five-minute presentation

Prepare a normal borrower window and a separate lender browser profile. Keep the local admin credential available off-screen. Use the same application number throughout. Refresh each window after a role change.

## QR proof demonstration

In **New application**, download both example PDFs for the same borrower. They show the same QR and reference. Select the altered example first. The signature check fails and submission is disabled until the file is replaced or removed. Select the original signed example to show **Demo QR verified**. Submit, reopen the proof under **Documents**, and show the verification event in the loan timeline.

The local demo authority uses Ed25519 to sign a SHA-256 digest of the PDF before inserting its custom signature comment. The server checks the seal before reading the QR, then checks the borrower ID and profile type against the QR binding. It repeats verification on submission and retrieval. The ledger records the sealed file hash and storage CID. Re-saving or scanning the PDF can invalidate the signature. This demonstration authenticates locally issued examples only. It cannot verify third-party records or prove actual employment or income.

Run `python run_safe_tests.py test_document_qr` to repeat the isolated verification tests.

## 0:00–0:40 · The borrower’s question

“How much will this loan actually cost, and who can show me what happened if I dispute it? Lendwell connects the offer, the accepted terms and the payment history in one verifiable record.”

Show the home page and calculator. Open Profile and expand the Ed25519 credential. The demo authority signs a commitment to a fictional profile. The bank reference retrieves sample balances, obligations and repayment history. No real identity check occurs.

## 0:40–1:35 · Explain a prediction

Register the first available fictional applicant in a fresh installation, or use a prepared one. Request ₹4,50,000 for 24 months on ₹65,000 monthly income. Preview the probabilities, then increase the amount to see how the repayment burden can shift them. Restore the amount and submit.

“The model learned three synthetic classes from 7,200 records. On 1,800 held-out examples, 1,477 classifications matched the labels. We show the inputs and the strongest influences. The model provides context for the lender. It never approves a loan.”

## 1:35–2:35 · Test the contract and compare offers

Open the same application as personal1. Run the invalid action before approval. Show the recorded failure and absence of a transfer. Review the reason and submit an 8.10% offer. Use personal2 to propose 8.20%. Refresh the borrower window.

“The proposals have the same term and principal, so the borrower can compare total repayment directly. Accepting one closes the competing offer.”

## 2:35–3:30 · Follow a simulated payment

Accept the first offer. Return to personal1 and disburse. In the borrower view, open the agreement, show the CID and healthy storage nodes, and submit the next payment. Open Transactions and the repayment receipt.

“Each transfer has a unique test reference. Replaying a disbursement or paying more than the remaining balance is rejected. Repaying the exact outstanding balance completes the contract.”

## 3:30–4:35 · Verify the evidence

Open admin Accounts and show the pending lender approval. Open the document vault and then the ledger. Filter failed executions, verify the current chain and test a modified copy.

“Each signed block points to the previous hash. We also compare the latest committed loan snapshot with the database. The signed export lets an observer verify the chain offline with a trusted public key.”

## 4:35–5:00 · State the boundary

“The prototype demonstrates five working components on one laptop. Identity issuance and ledger signing share a local authority. The three encrypted storage nodes share one machine. The model only learned a fictional population. We would need independent key custody, separate infrastructure and properly validated data before evaluating a real deployment.”

## Questions judges may ask

- **What protects the documents?** AES-GCM protects content. A CID identifies the encrypted bytes. Role checks determine who can retrieve plaintext. The storage test corrupts one replica and recovers from the other two.
- **What does a probability mean?** It describes model confidence in a synthetic class. It cannot be interpreted as the chance a person will default.
- **What if every lender declines?** The request closes when no lender is still deciding and no open proposal remains. Each decision has its own reason.
- **Who can verify?** Each signed-in role can run global verification and inspect its permitted timeline. An administrator can give an authorized observer a signed export for offline checking.
