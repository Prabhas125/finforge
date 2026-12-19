<div align="center">

<a href="https://github.com/Prabhas125/finforge">
  <img src="web/mark.svg" width="92" alt="Lendwell logo" />
</a>

# Lendwell

**AI-powered lending with verifiable trust.**

A secure digital lending prototype combining machine learning, cryptography and intelligent financial workflows.

[![GitHub](https://img.shields.io/badge/GitHub-Prabhas125%2Ffinforge-181717?logo=github&logoColor=white)](https://github.com/Prabhas125/finforge)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![MySQL](https://img.shields.io/badge/MySQL-Database-4479A1?logo=mysql&logoColor=white)](https://www.mysql.com/)
[![ML](https://img.shields.io/badge/ML-Random%20Forest-F7931E?logo=scikitlearn&logoColor=white)](LENDING_AI.md)
[![Security](https://img.shields.io/badge/Security-Ed25519%20%7C%20AES--GCM-194E3D)](#security-and-trust)

[![Hackathon](https://img.shields.io/badge/FinChain%20Forge-2K26-194E3D)](#about)
[![Prototype](https://img.shields.io/badge/Status-Hackathon%20prototype-D69C50)](#scope-and-limitations)
[![Gemini](https://img.shields.io/badge/Google-Gemini-4285F4?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![OpenCV](https://img.shields.io/badge/OpenCV-QR%20Verification-5C3EE8?logo=opencv&logoColor=white)](#document-verification)

[**Overview**](#overview) · [**Quick start**](#quick-start) · [**Architecture**](#architecture) · [**Machine learning**](#machine-learning) · [**Demo**](#evaluation-demo) · [**Security**](#security-and-trust)

</div>

---

## 🛠️ Built with

<p align="center">
  <img src="https://skillicons.dev/icons?i=python,flask,mysql,html,css,js,opencv,firebase,git,github&perline=10" alt="Python, Flask, MySQL, HTML, CSS, JavaScript, OpenCV, Firebase, Git and GitHub" />
</p>

<p align="center">
  <a href="https://scikit-learn.org/"><img src="https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white" alt="scikit-learn" /></a>
  <a href="https://numpy.org/"><img src="https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white" alt="NumPy" /></a>
  <a href="https://ai.google.dev/"><img src="https://img.shields.io/badge/Gemini%20API-4285F4?logo=googlegemini&logoColor=white" alt="Gemini API" /></a>
  <a href="https://www.brevo.com/"><img src="https://img.shields.io/badge/Brevo-SMTP-0B996E" alt="Brevo SMTP" /></a>
  <a href="https://cryptography.io/"><img src="https://img.shields.io/badge/Cryptography-Ed25519%20%7C%20SHA--256-194E3D" alt="Cryptography" /></a>
</p>

---

## Overview

**Lendwell** brings individual borrowers, businesses, lenders and administrative oversight into a single lending workflow. It combines financial assessment, lender matching, offer comparison, simulated payments and document verification with cryptographically signed evidence.

| Feature | What it does |
| --- | --- |
| 🧠 AI risk assessment | Estimates synthetic borrower, business, lender and transaction risk with four Random Forest models. |
| 🤝 Intelligent matching | Filters eligible lenders by simulated capital, preferences, loan amount and term, then ranks them by suitability. |
| 📄 QR document verification | Checks the local demo issuer's signature, the file hash and borrower-specific QR code. |
| 🔗 Signed ledger | Records lending events in a hash-linked, Ed25519-signed audit trail. |
| 🔒 Encrypted vault | Stores AES-GCM-encrypted documents in three local content-addressed replicas. |
| 💸 Contract rules | Validates offers, acceptance, disbursement and repayments; rejects invalid or repeated actions. |
| 💬 AI assistant and messaging | Provides optional Gemini explanations and private participant messaging. |
| 🛡️ Authentication | Supports email OTP, session authorization, and administrative approval of lenders. |

> **Demo environment only.** All financial data and money movements are synthetic. Never enter real identity, banking or loan documents.

---

## Architecture

```mermaid
flowchart TD
    B["Borrower / Business"] --> UI["Lendwell web interface"]
    L["Lender / Bank"] --> UI
    A["Administrator"] --> UI
    UI --> API["Flask API"]
    API --> AUTH["OTP + role-based authorization"]
    API --> ML["ML risk assessment and matching"]
    API --> QR["PDF signature + QR verification"]
    API --> TX["Loan contract rules"]
    API --> CHAT["Optional Gemini assistant"]
    AUTH --> DB[("MySQL / local offline store")]
    ML --> DB
    TX --> DB
    QR --> VAULT["AES-GCM encrypted document vault"]
    TX --> LEDGER["Ed25519 signed local ledger"]
    VAULT --> LEDGER
    VAULT --> REPLICAS["Three local storage replicas"]
    LEDGER --> DB
```

### Loan lifecycle

```mermaid
flowchart LR
    AP["Apply"] --> R["Assess risk"]
    R --> M["Match lenders"]
    M --> O["Compare offers"]
    O --> AC["Accept"]
    AC --> D["Simulate disbursement"]
    D --> P["Repay"]
    P --> C["Complete"]
```

---

## Machine learning

Four independent Random Forest classifiers use reproducible synthetic financial data. The current web assessment uses the models in [lending_ai.py](lending_ai.py).

| Model | Input features | Held-out accuracy | ROC AUC |
| --- | ---: | ---: | ---: |
| Individual borrower | 14 | 72.00% | 0.7951 |
| Business borrower | 12 | 69.52% | 0.7653 |
| Lender reliability | 13 | 75.71% | 0.7114 |
| Transaction suitability | 17 | 83.33% | 0.8877 |

Each model uses 4,200 synthetic records, split into 3,150 training and 1,050 test records, with 64 trees and fixed random seeds.

<details>
<summary><strong>Original Multinomial Logistic Regression experiment</strong></summary>

[risk.py](risk.py) also implements a NumPy-based Multinomial Logistic Regression model with softmax, gradient descent and L2 regularization. It achieved 82.06% accuracy on 1,800 synthetic holdout examples from a 9,000-record dataset. This is a separate legacy experiment; the current web assessments use Random Forest.

</details>

Run the model evaluation and borrower/API consistency verification:

```bash
python lending_ai.py
python verify_borrower_model.py
```

The verification script also exports the reproducible borrower dataset into the ignored `output/` directory. These metrics describe the simulated task only; real-world validity and fairness have not been established.

---

## Quick start

### 1. Clone the repository

```bash
git clone https://github.com/Prabhas125/finforge.git
cd finforge
```

### 2. Run on Windows

Double-click **Start-Lendwell.cmd**. The launcher checks dependencies and offers storage configuration on first use.

Or use PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe configure.py
.\.venv\Scripts\python.exe app.py
```

Choose **3 — Offline rehearsal** in the setup menu for a standalone demo without a database server or external API keys.

<details>
<summary><strong>Linux / macOS manual setup</strong></summary>

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python configure.py
.venv/bin/python app.py
```

Python 3.13 on Windows is the tested environment. Other systems may require compatible native wheels.

</details>

### 3. Open Lendwell

[![Open Lendwell](https://img.shields.io/badge/Open%20Lendwell-127.0.0.1%3A5051-194E3D?style=for-the-badge)](http://127.0.0.1:5051/)

Leave the server terminal open during the demo. Use the displayed URL if your port differs. For offline OTPs, run `python inbox.py` in a second terminal and select the address displayed during sign-in.

---

## Configuration

Start locally without any external keys. Configure MySQL, Brevo SMTP or Gemini only when needed.

| Configuration | Purpose | Private location |
| --- | --- | --- |
| `DATABASE_MODE` | `offline`, `mysql` or optional Firebase | `runtime/settings.env` |
| `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD` | MySQL connection | `runtime/settings.env` |
| `FIREBASE_DATABASE_URL`, `GOOGLE_APPLICATION_CREDENTIALS` | Optional Firebase migration/source | `runtime/settings.env` |
| `BREVO_SMTP_LOGIN`, `BREVO_SMTP_KEY`, `BREVO_SENDER` | External OTP and notification email | `runtime/mail.env` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional AI assistant | `runtime/chat.env` or `.env` |
| `PORT` | Local HTTP port (default 5051) | `.env` |

Use [settings.example.env](settings.example.env) and [.env.example](.env.example) as empty configuration templates. Firebase requires your own explicit database URL. It no longer defaults to a specific project.

<details>
<summary><strong>Configure optional integrations</strong></summary>

```bash
python configure.py
python configure.py --email
python configure.py --gemini
```

Enter your own secrets at the hidden prompts. Restart the server after changing configuration. The seeded demo accounts use public test passwords and require OTP. Read the locally generated account files under the selected runtime directory; never publish those files. Keep the prototype on loopback.

</details>

---

## Document verification

```mermaid
flowchart TD
    U["Upload original demo PDF"] --> S{"Trusted issuer signature valid?"}
    S -- No --> X["Reject / remove upload"]
    S -- Yes --> Q{"QR and borrower match?"}
    Q -- No --> X
    Q -- Yes --> V["Demo QR verified"]
    V --> RE["Recheck on submission"]
    RE --> E["Encrypted storage + signed evidence"]
```

On the borrower application form, download a **signed PDF** and an **altered example**. They contain the same QR code, but only the original has a valid signature. Reupload the valid file to submit it and reopen it from Documents to demonstrate evidence verification.

This authenticates Lendwell-issued synthetic PDFs only. External documents require trusted issuer integration.

---

## Security and trust

- **Ed25519 and SHA-256:** authenticate local issuer signatures and detect changes to signed evidence.
- **AES-GCM:** protects document contents before content addressing and replication.
- **OTP and access control:** enforce account authentication and authorized role-specific actions.
- **Contract state validation:** rejects invalid disbursements and overpayments.
- **Secret management:** external credentials, private keys, OTP messages, database files, and runtime artifacts stay outside Git. Keep your own Firebase service account file outside the repository.
- **No public exposure:** use the local loopback server. The local authority and replicas share a machine, and neither public-chain consensus nor production-grade key custody is implemented.

---

## Evaluation demo

1. Sign in as a borrower and open **New application**.
2. Preview risk and inspect repayment probability and influencing features.
3. Demonstrate the altered and original QR PDFs. Submit a verified demo proof.
4. Sign in as a lender in a private browser window, compare the assessment and send an offer.
5. Accept the offer as the borrower, then simulate disbursement and repayment.
6. Open the encrypted document evidence and run ledger verification and the tamper demonstration.

[![Demo guide](https://img.shields.io/badge/Read-Five--minute%20demo-194E3D?style=for-the-badge)](DEMO.md)
[![Technical docs](https://img.shields.io/badge/Read-Technical%20architecture-4479A1?style=for-the-badge)](TECHNICAL.md)

---

## Testing

Run isolated tests using fictional data and loopback-only networking:

```bash
python run_safe_tests.py
python run_safe_tests.py test_document_qr
```

To reproduce the original logistic regression experiment, run `python risk.py`. To verify an exported audit trail with a separately trusted public key, run `python audit.py path/to/lendwell-audit.json PUBLIC_KEY_HEX`.

---

## Repository guide

| Path | Responsibility |
| --- | --- |
| `app.py`, `service.py`, `finance.py` | Flask API, loans and financial workflow |
| `lending_ai.py`, `risk.py`, `model/` | ML models, legacy training data and parameters |
| `document_qr.py` | Signed PDF creation and verification |
| `ledger.py`, `contract.py`, `network.py` | Signed history, contract rules and encrypted replicas |
| `database.py`, `mysql_store.py` | Storage adapters |
| `otp.py`, `messaging.py`, `assistant_chat.py` | OTP, private messages and Gemini support |
| `web/` | HTML, CSS and JavaScript interface |
| `test_*.py` | Automated regression tests |

Additional documentation: [ML and lending](LENDING_AI.md) · [Communication and OTP](COMMUNICATION.md) · [Technical architecture](TECHNICAL.md).

---

## Scope and limitations

Lendwell is a single-machine hackathon prototype. It uses synthetic financial data, a locally signed ledger and IPFS-style encrypted storage replicas. It does not operate a public blockchain, public IPFS network, or real banking system. The demo QR proof cannot authenticate real government IDs, bank statements or employer documents.

## About

Developed for **FinChain Forge 2K26 — A National Level 24-Hour Hackathon**.

**AI-driven lending. Verifiable evidence. Transparent workflows.**

<div align="center">

<a href="https://github.com/Prabhas125/finforge"><img src="https://img.shields.io/badge/View%20project-GitHub-181717?style=for-the-badge&logo=github&logoColor=white" alt="View the project on GitHub" /></a>

</div>
