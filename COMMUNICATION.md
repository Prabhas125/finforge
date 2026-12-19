# Lendwell communication and universal enrollment

## Start and upgrade

Keep the existing MySQL installation, runtime keys and SMTP settings. Stop the old server and run `python migrate_messaging.py` from the project directory, or start the updated application; it performs the idempotent additive migration when the new tables are missing. Run `Start-Lendwell.cmd` and open the printed local URL. New installations need the existing requirements plus PyMuPDF for PDF generation. `messaging_schema.sql` is the SQL migration; `migrate_messaging.py` also widens the existing unique email column to accommodate up to 254 characters. The migration does not replace existing users, loans, documents or signed ledger blocks.

## Registration and sign-in

Select Individual or Business/Bank, choose borrower, lender or both (banks only lend), enter a unique lowercase user ID, an email address you control, fictional name/phone and a unique demo password. The identity and bank references are optional. If left blank, the server derives a unique fictional identity and financial account; the account is stored and signed only after successful OTP verification. Existing unused registry numbers may still be linked. Real identity and bank information must never be entered.

The public registration/login/verification/resend endpoints require JSON and same-origin request headers, but not a session. The OTP is generated with Python `secrets`; only a purpose-bound HMAC signature of the code and encrypted pending fields is saved. Validity is five minutes, with five attempts, a 60-second resend wait, per-ID and HMAC-keyed email/IP request limits; registration and verification have additional IP limits. Duplicate email and ID validation is repeated at verification. The existing salted Werkzeug password hashing and two-stage login remain in place. Public registration cannot create administrators. Pending lenders/banks/dual-role borrowers remain unavailable until approved by the administrator.

New profiles use the verified registration email for later login OTPs. `OTP_TO_*` is no longer consulted during new registration and is only a compatibility setting for older seeded demo accounts. Local mode is a fictional verification test; it writes `.eml` files to the installation's private test inbox, not the external relay. Do not switch an offline rehearsal database into live email mode as though its mailbox claims were externally verified.

## Messaging workflow

Open **Messages** in any approved, activated account's dashboard. Click **New**, search the eligible account directory, select an account, and send text. The server checks both participants, creates a canonical one-to-one conversation, inserts the message, audit event and notification outbox row in a single transaction. Only two distinct participant IDs can form a conversation. Existing conversations are returned rather than duplicated. A client request token makes retrying the same send idempotent. Messages are immutable; only receipt fields change. The browser polls every five seconds, marks delivered only after retrieving the message, and marks read when the selected thread is visible. Previous pages of 50 can be requested and merged into the displayed history. Online presence is not inferred from a logged-in session.

The existing signed lending ledger and encrypted document vault are unchanged. Chat records and their append-only audit are stored in separate relational tables, not in the public-facing loan ledger. There is no deletion or message editing UI. Retention is indefinite by default; SQL backups and an authorized production retention process are an operator responsibility. This is not end-to-end encrypted chat: it is private by server authorization; a database operator can access the database. Deploy only on a trusted local machine for the hackathon.

## Tables

| Table | Purpose |
| --- | --- |
| `conversations` | Sorted, unique pair of user IDs; creation/update timestamps and status. |
| `messages` | Immutable content, sender and recipient FKs, conversation FK, unique request token, sent/delivered/read timestamps. |
| `chat_notifications` | Unique outbox row per stored message, recipient, durable delivery state and timestamps. |
| `chat_audit` | Append-only creation, sending, read/delivery, download and email events; conversation FK. |

Tables use InnoDB transactions, foreign keys, appropriate indexes, and the existing `app_data` fidelity convention. The existing revision lock coordinates chat writes with lending writes. Chat content is not duplicated into the legacy `application_state` mirror. Offline and Firebase snapshot modes use the same logical tables; MySQL is the primary relational deployment. The existing snapshot adapter reads materialized rows, so this design is intended for a single-machine prototype rather than heavy concurrent messaging traffic.

## API reference

All `/api/messages/*` endpoints require a valid session, an approved/activated account and signed identity verification. POSTs require `X-Lendwell: demo`, `Content-Type: application/json`, and the current `X-CSRF` token. No endpoints accept a client-provided sender or receiver for an existing conversation.

| Method and path | Function |
| --- | --- |
| GET `/api/messages/summary` | Unread count for the current user. |
| GET `/api/messages/people?q=` | Search eligible participants (name or ID; no emails/financial data). |
| GET `/api/messages/conversations?q=` | Current user's conversations with previews and unread counts. |
| POST `/api/messages/conversations` | `{user_id}`; create or return canonical pair. |
| GET `/api/messages/conversations/{id}?before=` | Last 50 records or older page by exclusive message ID. |
| POST `/api/messages/conversations/{id}/send` | `{content,nonce}`; 1–2,000 characters, nonce 16–64 URL-safe characters. |
| POST `/api/messages/conversations/{id}/receipt` | `{ids,read}`; only recipient can acknowledge its messages. |
| POST `/api/messages/conversations/{id}/transcript` | `{format}`; PDF/TXT/CSV full conversation, or authorized admin `{format,reason}`. |
| GET `/api/messages/admin?q=&page=` | Administrator-only aggregated metrics, metadata and audit (no message content). |

`GET /api/dashboard` also exposes `unreadMessages`. All chat message rendering escapes HTML; CSV formula-like cells are prefixed with an apostrophe for safe spreadsheet opening. Downloading is an authenticated POST so the audit event commits before the response is delivered. All records preserve UTC timestamps with microseconds; UI shows local time and notification emails show seconds in IST.

## SMTP delivery

The existing `runtime/mail.env` or environment variables supply `OTP_TRANSPORT=brevo`, `BREVO_SMTP_LOGIN`, `BREVO_SMTP_KEY` (or `BREVO_SMTP_PASSWORD`), and `BREVO_SENDER` (or `BREVO_SENDER_EMAIL`). Optional host/port settings default to `smtp-relay.brevo.com:587`, with trusted TLS. `Check-Email.cmd` tests SMTP authentication without sending anything. Do not publish credentials. Use a verified sender and confirm acceptance/delivery using Brevo's transactional log.

Each successful message creates exactly one durable notification. A background worker commits a `sending` claim before calling SMTP, outside the database lock; the message is never rolled back if SMTP fails. Status is `queued`, `sending`, `delivered` (SMTP accepted, or local test inbox accepted), `failed`, `skipped`, or `uncertain`. Synthetic fixture addresses or legacy unverified external inboxes are skipped in Brevo mode. The notification contains sender ID/type, recipient ID and IST timestamp, never message content. The worker does not send on polling. SMTP does not offer exactly-once delivery after an ambiguous timeout/crash; interrupted claims are never automatically resent, avoiding duplicate alerts. SMTP acceptance is not proof that a recipient read or received the email in their inbox. Loan lifecycle notices still stay in the local test inbox.

## Administrator policy

**Communication monitoring** shows participant IDs/types, timestamps, total messages/conversations, daily counts, SMTP status and the latest metadata audit records. It does not show private message bodies. By default, even an administrator cannot download a conversation they did not participate in. An operator may explicitly set `CHAT_ADMIN_TRANSCRIPTS=1` in server-side configuration and restart, only for an authorized institutional review. The administrator must choose `complaint`, `security_review` or `authorized_retention`; each third-party transcript download is audited with the actor, reason, format and conversation. The app does not enable this option by default. Ordinary participants may export their own conversations without this setting. No global private-message export exists.

## Tests

### Five-account demonstration roster

The local operator can run `python demo_roster.py` to assign five distinct authorized test inboxes in this order: borrower (`user`), individual lender (`lender`), administrator (`admin`), dual-role business (`business`), bank lender (`bank`). It preserves existing passwords, loans and signed history. The credential sheet is private at `runtime/<database mode>/demo_logins.json`; never commit or publish it. Restart the server after configuration. The first three accounts retain their existing credentials, and their legacy email contacts are bound to the verified inbox only after successful Brevo OTP sign-in, with an appended signed contact-verification event and updated encrypted identity document. Old sessions not bound to the assigned inbox require another sign-in. Business and bank are invitations, not pre-verified accounts: sign in with the assigned password, verify the registration OTP, have the administrator approve the pending account under Accounts, then sign in with login OTP. All other valid email addresses remain eligible for normal public enrollment. Use only authorized test inboxes, and rotate any default demonstration credentials before deployment.

`python run_safe_tests.py` runs the isolated full regression suite with non-loopback Python socket connections denied. `python test_messaging_inprocess.py` exercises the Flask enrollment and chat APIs, HMAC challenge handling, all participant types, persistence, receipt tracking, paging, export, privacy and failure handling without opening any sockets (the mail and replica services are test doubles). `test_messaging.py` can also run against the normal temporary local services. Use `python test_messaging_mysql.py` to create an isolated scratch schema and exercise the real MySQL messaging adapter before removing only that scratch schema. Use `python test_lending_mysql.py` for the existing lending scratch-schema integration suite. Never run provider tests against real inboxes without authorization.
