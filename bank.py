"""Fictional profile registry. Only identifiers on this list can be enrolled."""
import random

NAMES = ['Aarav Rao','Meera Iyer','Sana Ali','Arjun Das','Anika Roy','Dev Patel',
         'Mira Nair','Kiran Shah','Asha Rao','Nikhil Sen','Riya Bose','Veer Jain']
JOBS = ['Designer','Teacher','Engineer','Shop owner','Consultant','Analyst']
BANKS = [(834,210000,0,0,0),(704,60000,2,2,12000),(523,8000,4,6,24000),
         (768,115000,1,1,5200),(658,31000,2,3,10300),(805,125000,1,0,7900)]


def identity(n):
    return dict(name=NAMES[n%len(NAMES)],email=f'profile{n}@example.test',
                mobile=f'DEMO-555-{n:04}',dob=f'{1985+n%18}-{1+n%12:02}-12',
                address=f'{n} Sample Street, Demo City',identity=f'ID-DEMO-{n:04}',
                occupation=JOBS[n%len(JOBS)],bank=f'BANK-DEMO-{n:04}')


def lookup(ref):
    n = int(ref.split('-')[-1])
    credit,balance,count,late,obligations = BANKS[n%len(BANKS)]
    rng = random.Random(n)
    history = ['Late']*late+['On time']*(12-late)
    rng.shuffle(history)
    loans = [dict(name=['Vehicle','Personal','Gold','Education'][i],
                  balance=rng.randrange(20000,150000),emi=obligations//count) for i in range(count)]
    return dict(existing=count,credit=credit,balance=balance,late=late,obligations=obligations,
                history=history,loans=loans,transactions=[
                    dict(description='Demo salary',amount=65000),
                    dict(description='Household expenses',amount=-19800),
                    dict(description='Transport',amount=-2300),
                    dict(description='Loan instalments',amount=-obligations)],
                balances=[round(balance*v) for v in (.82,1.06,.94,1.2,.87,1.11)])
