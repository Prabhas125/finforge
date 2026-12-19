"""Lendwell borrower model verification: actual API vs direct Random Forest inference."""
import argparse
import csv
import json
import tempfile
from pathlib import Path

import numpy as np
from lending_ai import FEATURES, samples, trained
from contract import quote

ROOT = Path(__file__).resolve().parent
BANK_FIELDS = ('average_balance current_balance income expenses existing_debt emi previous_loans '
               'repaid_loans missed on_time turnover revenue operating_expenses liabilities equity cash_flow').split()


def export_and_metrics(kind):
    x, y = samples(kind)
    path = ROOT / 'output' / f'{kind}_training_dataset.csv'
    path.parent.mkdir(exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(FEATURES[kind] + ['favorable_outcome'])
        writer.writerows([*row, int(label)] for row, label in zip(x, y))
    model, _, metrics = trained(kind)
    print(f'\n{kind.upper()} MODEL: {model.__class__.__name__} | {model.n_estimators} trees')
    print(f'Synthetic records: {len(y)} | Train: {metrics["train"]} | Test: {metrics["test"]}')
    print(f'Holdout accuracy: {metrics["accuracy"]:.2%} | ROC AUC: {metrics["roc_auc"]:.4f}')
    print(f'Dataset CSV: {path}')


def direct_prediction(snapshot):
    bank = dict(snapshot['bank'])
    report = snapshot['report']
    amount, months = int(report['inputs']['amount']), int(report['inputs']['months'])
    for loan in snapshot['loans']:
        if loan['state'] in ('Accepted', 'Active'):
            bank['emi'] += round(loan['total'] / loan['months'])
            bank['existing_debt'] += loan['amount']
        elif loan['state'] == 'Completed':
            bank['previous_loans'] += 1
            bank['repaid_loans'] += 1
    history = bank['on_time'] / max(1, bank['on_time'] + bank['missed'])
    if snapshot['kind'] == 'Business':
        kind = 'business'
        profit = bank['revenue'] - bank['operating_expenses']
        liabilities = bank['liabilities'] + bank['existing_debt']
        values = dict(bank, profit=profit, margin=profit / bank['revenue'], liabilities=liabilities,
                      debt_equity=liabilities / bank['equity'] if bank['equity'] else np.nan,
                      on_time_rate=history, amount=amount, months=months)
        surplus = min(bank['cash_flow'], profit / 12) - bank['emi']
    else:
        kind = 'borrower'
        surplus = bank['income'] - bank['expenses'] - bank['emi']
        values = dict(bank, savings=surplus, on_time_rate=history,
                      dti=bank['emi'] / bank['income'], amount=amount, months=months)
    vector = np.array([[values.get(name, np.nan) for name in FEATURES[kind]]], dtype=float)
    model, _, _ = trained(kind)
    raw = float(model.predict_proba(vector)[0, 1])
    probability = round(raw, 4)
    capacity = max(0, int(surplus * .45 * probability))
    maximum = min(20000000, int(capacity / (quote(100000, months, 1200) / months / 100000)))
    expected = dict(credit_score=round(raw * 1000), risk='Low' if raw >= .72 else 'Medium' if raw >= .45 else 'High',
                    repayment_probability=probability, default_probability=round(1 - probability, 4),
                    repayment_capacity=capacity, recommended_maximum=maximum, version=f'{kind}-rf-v1')
    return kind, vector[0], expected


def compare(snapshot):
    kind, vector, expected = direct_prediction(snapshot)
    report = snapshot['report']
    print(f'\nCASE: {report["inputs"]["category"]} | INR {report["inputs"]["amount"]:,} | {report["inputs"]["months"]} months')
    print('Actual model inputs reconstructed from bank profile and loan history:')
    print('  ' + ', '.join(f'{key}={value:.6g}' for key, value in zip(FEATURES[kind], vector)))
    print(f'\n{"Field":25} {"Website API":>18} {"Python model":>18}  Result')
    print('-' * 75)
    all_pass = True
    for key, local in expected.items():
        web = report.get(key)
        match = local == web
        all_pass &= match
        def fmt(value):
            return f'{value:.2%}' if key.endswith('_probability') and isinstance(value, (int, float)) else str(value)
        print(f'{key:25} {fmt(web):>18} {fmt(local):>18}  {"PASS" if match else "FAIL"}')
    print('RESULT:', 'ALL VALUES MATCH' if all_pass else 'MISMATCH - investigate version, data or preprocessing')
    return all_pass


def snapshot(client, category, amount, months):
    profile = client.c.get('/api/finance/profile')
    if profile.status_code != 200:
        raise RuntimeError(f'Finance API returned HTTP {profile.status_code}')
    profile = profile.json
    dashboard = client.dashboard()
    report = client.post('preview', category=category, amount=amount, months=months)
    return dict(kind=profile['kind'], bank={k: profile['bank'][k] for k in BANK_FIELDS},
                loans=[{k: loan[k] for k in ('state', 'amount', 'months', 'total')}
                       for loan in dashboard['loans'] if loan['owner'] == dashboard['me']['id']], report=report)


def isolated_demo():
    from app import create_app
    from test_workflow import Client
    # Real Flask endpoints and OTP login, but entirely separate disposable demo data.
    with tempfile.TemporaryDirectory(prefix='lendwell-model-proof-') as directory:
        app = create_app(Path(directory), {'DATABASE_MODE': 'offline'})
        try:
            client = Client(app).login('user')
            cases = [snapshot(client, 'Personal', 120000, 18), snapshot(client, 'Personal', 1500000, 6)]
            export_and_metrics('borrower')
            return all([compare(case) for case in cases])
        finally:
            ext = app.extensions
            ext['stop'].set()
            ext['wake'].set()
            ext['worker'].join(5)
            for server in [*ext['vault'].peers, ext['mail'].server]:
                if server:
                    server.shutdown()
                    server.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Compare a snapshot copied from your logged-in website')
    args = parser.parse_args()
    if args.live:
        print('Paste the one-line borrower snapshot copied from the browser console, then press Enter:')
        data = json.loads(input().strip())
        export_and_metrics('business' if data['kind'] == 'Business' else 'borrower')
        passed = compare(data)
    else:
        print('ISOLATED WEBSITE API TEST - no changes to your live website database.')
        passed = isolated_demo()
    print('\nVerification checks consistency, not real-world predictive validity. Training data is synthetic.')
    raise SystemExit(0 if passed else 1)


if __name__ == '__main__':
    main()
