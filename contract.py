"""Deterministic rules for the local lending contract. Currency is whole demo INR."""
from datetime import date
from calendar import monthrange


class Reverted(Exception):
    pass


def require(ok,message):
    if not ok:
        raise Reverted(message)


def quote(amount,months,bps):
    r = bps/120000
    emi = amount*r/(1-(1+r)**(-months))
    return round(emi*months)


def schedule(loan):
    if not loan['funded']:
        return {}
    start = date.fromisoformat(loan['funded'][:10])
    total,months,paid = loan['total'],loan['months'],loan['paid']
    count = min(months,paid*months//total)
    month = start.month+count
    y,m = start.year+month//12,month%12+1
    due = date(y,m,min(start.day,monthrange(y,m)[1]))
    return dict(instalments=count,outstanding=total-paid,
                nextDate=due.isoformat() if paid<total else None,
                due=min(total,(total*(count+1)+months-1)//months)-paid)


def review(loan,prior):
    require(loan['state']=='Review','Review has closed.')
    require(not prior,'You have already decided on this request.')


def choose(loan,offer):
    require(loan['state']=='Review' and offer['state']=='Offered','This offer is no longer available.')


def release(loan,offer,actor):
    require(loan['state']=='Accepted','Disbursement requires an accepted, unfunded loan.')
    require(offer and offer['id']==loan['chosen'] and offer['state']=='Accepted' and
            offer['lender']==actor,'Only the selected lender may release funds.')


def repay(loan,amount):
    require(loan['state']=='Active','Repayment requires a disbursed, active loan.')
    require(0<amount<=loan['total']-loan['paid'],'Payment exceeds the outstanding amount or is zero.')
    return 'Completed' if loan['paid']+amount==loan['total'] else 'Active'
