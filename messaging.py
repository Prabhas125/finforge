"""Private one-to-one communication on the existing authenticated snapshot store."""
import csv
import html
import io
import re
import smtplib
import time
from datetime import datetime, timedelta, timezone
from collections import Counter

from flask import g, request, send_file
from service import check, integer, Problem
from database import Conflict, Unavailable
from views import verified
import finance


CHAT_FORMATS={'txt':'text/plain; charset=utf-8','csv':'text/csv; charset=utf-8','pdf':'application/pdf'}
ADMIN_REASONS={'complaint','security_review','authorized_retention'}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def india_time(value):
    return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=5,minutes=30))).strftime('%d %B %Y, %I:%M:%S %p IST')


def account_type(user):
    return 'Bank' if finance.lender_type(user)=='Bank' else finance.kind(user)


def person(user):
    return dict(id=user['id'],name=user['name'],kind=account_type(user),role=user['role'])


def eligible(book,uid):
    user=book.user(uid)
    return user if user and user['activated'] and user['status']=='Approved' and verified(book,user) else None


def participants(row):
    return (row['one'],row['two'])


def audit(db,actor,event,conversation,**details):
    return db.add('chat_audit',actor=actor,event=event,conversation=conversation,created=stamp(),details=details)


def unread(db,uid):
    return sum(m['receiver']==uid and not m.get('read_at') for m in db.rows('messages'))


def authorize(book,cid,uid):
    row=book.db.get('conversations',cid)
    check(row and uid in participants(row),'Conversation not found.',404)
    return row


def conversation_messages(db,cid):
    return db.rows('messages',conversation=cid)


def summary(book,row,uid):
    other=row['two'] if row['one']==uid else row['one']
    messages=conversation_messages(book.db,row['id'])
    last=messages[-1] if messages else None
    return dict(id=row['id'],participant=person(book.user(other)),status=row['status'],
                can_send=bool(eligible(book,other)),updated=row['updated'],
                last=dict(content=last['content'][:120],sent=last['sent'],sender=last['sender']) if last else None,
                unread=sum(m['receiver']==uid and not m.get('read_at') for m in messages))


def csv_safe(value):
    # Spreadsheet formula injection protection, including leading whitespace.
    text=str(value if value is not None else '')
    return "'"+text if text.lstrip().startswith(('=','+','-','@','\t','\r')) or text.startswith(('\t','\r')) else text


def render_transcript(book,row,fmt):
    people=[person(book.user(u)) for u in participants(row)]
    messages=conversation_messages(book.db,row['id'])
    generated=stamp()
    labels={p['id']:p for p in people}
    heading=f'Lendwell | Conversation #{row["id"]}'
    identity=[f'Participant {i+1}: {p["name"]} ({p["id"]}) | {p["kind"]}' for i,p in enumerate(people)]
    if fmt=='csv':
        stream=io.StringIO(newline='')
        writer=csv.writer(stream)
        writer.writerow(['Application','Conversation ID','Participant 1 name','Participant 1 ID','Participant 1 type',
                         'Participant 2 name','Participant 2 ID','Participant 2 type','Generated UTC','Message ID',
                         'Sender name','Sender ID','Receiver ID','Sent UTC','Delivered UTC','Read UTC','Content'])
        prefix=['Lendwell',row['id'],people[0]['name'],people[0]['id'],people[0]['kind'],
                people[1]['name'],people[1]['id'],people[1]['kind'],generated]
        for m in messages or [None]:
            values=[] if m is None else [m['id'],labels[m['sender']]['name'],m['sender'],m['receiver'],m['sent'],
                                        m.get('delivered_at'),m.get('read_at'),m['content']]
            writer.writerow([csv_safe(v) for v in prefix+values])
        return stream.getvalue().encode('utf-8-sig')
    if fmt=='txt':
        lines=[heading,*identity,'Generated (UTC): '+generated,'','All timestamps are UTC.','']
        for m in messages:
            lines.extend([f'#{m["id"]} | {m["sent"]} | {labels[m["sender"]]["name"]} ({m["sender"]}) -> {m["receiver"]}',
                          m['content'],f'Delivered: {m.get("delivered_at") or "Not acknowledged"} | Read: {m.get("read_at") or "Unread"}',''])
        return '\n'.join(lines).encode('utf-8')
    # MuPDF lays out Unicode text, wraps long messages and paginates automatically.
    import pymupdf
    e=html.escape
    body='<h1>'+e(heading)+'</h1>'+''.join('<p class="meta">'+e(x)+'</p>' for x in identity)
    body+='<p class="meta">Generated (UTC): '+e(generated)+'</p><hr/><p class="meta">All timestamps are UTC.</p>'
    for m in messages:
        sender=labels[m['sender']]
        body+='<div class="entry"><p class="meta">'+e(f'#{m["id"]} · {m["sent"]} · {sender["name"]} ({m["sender"]}) → {m["receiver"]}')+'</p>'
        body+='<p class="content">'+e(m['content']).replace('\n','<br/>')+'</p>'
        body+='<p class="meta">'+e(f'Delivered: {m.get("delivered_at") or "Not acknowledged"} · Read: {m.get("read_at") or "Unread"}')+'</p></div>'
    stream=io.BytesIO()
    writer=pymupdf.DocumentWriter(stream)
    story=pymupdf.Story(html=body,user_css='body {font-family: sans-serif; font-size: 10pt; color: #203e34} h1 {font-size: 22pt; color:#245541} p.meta {font-size: 8.5pt; color:#51625a} .entry {border-bottom: 1px solid #d5ddd4; padding: 6px 0} p.content {white-space: pre-wrap; overflow-wrap: anywhere; color:#18231d}')
    box=pymupdf.paper_rect('a4')
    more=True
    while more:
        device=writer.begin_page(box)
        more,_=story.place(pymupdf.Rect(42,42,box.width-42,box.height-42))
        story.draw(device)
        writer.end_page()
    writer.close()
    return stream.getvalue()


def drain_notifications(store,codes,stop):
    """Claim each durable outbox row before SMTP; never resend an uncertain delivery."""
    with store.lock:
        db=store.begin()
        cutoff=datetime.now(timezone.utc)-timedelta(minutes=3)
        for row in db.rows('chat_notifications',status='sending'):
            if datetime.fromisoformat(row['updated'])<cutoff:
                message=db.get('messages',row['message'])
                row.update(status='uncertain',updated=stamp(),error='Delivery interrupted; not automatically retried')
                audit(db,'system','notification_uncertain',message['conversation'],message=message['id'])
        db.commit()
        queued=db.rows('chat_notifications',status='queued')[:12]
    for item in queued:
        if stop.is_set():
            return False
        with store.lock:
            db=store.begin()
            row=db.get('chat_notifications',item['id'])
            if not row or row['status']!='queued':
                continue
            message=db.get('messages',row['message'])
            sender=db.get('users',message['sender'])
            receiver=db.get('users',message['receiver'])
            row.update(status='sending',updated=stamp())
            db.commit()
        status,error='delivered',''
        try:
            # Synthetic seeded emails cannot receive Internet mail. Never route
            # notifications to an unrelated operator address as a fallback.
            profile=finance.profile(receiver)
            verified_mail=profile.get('email_verification_transport')=='brevo' or (not profile.get('email_verification_transport') and
                profile.get('modern') and codes.env.get('OTP_TO_'+receiver['id'].upper(),'').lower()==receiver['email'].lower())
            if codes.mode=='brevo' and (receiver['email'].endswith('.test') or not verified_mail):
                status,error='skipped','Recipient has no verified external notification inbox'
            else:
                subject='New Message on Lendwell – '+sender['id']
                body=(f'Hello,\n\nYou have received a new message on Lendwell.\n\nSender: {sender["id"]}\n'
                      f'Sender Account Type: {account_type(sender)}\nRecipient: {receiver["id"]}\n'
                      f'Message Received At: {india_time(message["sent"])}\n\n'
                      'Please log in to your Lendwell account to view and respond to the message.\n\n'
                      'Regards,\nLendwell Communication System')
                codes.send_email(receiver['email'],subject,body,f'<lendwell-message-{message["id"]}-{codes.mac(message["sent"])[:16]}@lendwell.local>')
        except (OSError,smtplib.SMTPException,Problem,ValueError):
            status,error='failed','SMTP delivery could not be confirmed'
        try:
            with store.lock:
                db=store.begin()
                row=db.get('chat_notifications',item['id'])
                if row and row['status']=='sending':
                    row.update(status=status,error=error,updated=stamp())
                    audit(db,'system','notification_'+status,message['conversation'],message=message['id'])
                    db.commit()
        except (Conflict,Unavailable):
            # A sending row is intentionally not retried; status is uncertain.
            pass
    return len(queued)==12


def install(app,env,throttle):
    @app.get('/api/messages/summary')
    def message_summary():
        return dict(unread=unread(g.db,g.user['id']))

    @app.get('/api/messages/people')
    def people():
        q=request.args.get('q','').strip().lower()[:70]
        return dict(people=[person(u) for u in g.db.rows('users') if u['id']!=g.user['id'] and
                            (not q or q in u['id'] or q in u['name'].lower()) and eligible(g.book,u['id'])][:40])

    @app.get('/api/messages/conversations')
    def conversations():
        uid=g.user['id']
        q=request.args.get('q','').strip().lower()[:70]
        rows=[summary(g.book,r,uid) for r in g.db.rows('conversations') if uid in participants(r)]
        rows=[r for r in rows if not q or q in r['participant']['id'] or q in r['participant']['name'].lower()]
        return dict(conversations=sorted(rows,key=lambda r:(r['updated'],r['id']),reverse=True),unread=unread(g.db,uid))

    @app.post('/api/messages/conversations')
    def create_conversation():
        uid,other=g.user['id'],g.data.get('user_id')
        check(isinstance(other,str) and other!=uid and eligible(g.book,other),'Eligible account not found.',404)
        one,two=sorted([uid,other])
        current=g.db.rows('conversations',one=one,two=two)
        if current:
            return summary(g.book,current[0],uid)
        throttle('conversation:'+uid,20)
        at=stamp()
        cid=g.db.add('conversations',one=one,two=two,created=at,updated=at,status='active')
        audit(g.db,uid,'conversation_created',cid)
        return summary(g.book,g.db.get('conversations',cid),uid),201

    @app.get('/api/messages/conversations/<int:cid>')
    def history(cid):
        row=authorize(g.book,cid,g.user['id'])
        before=request.args.get('before',type=int)
        check('before' not in request.args or (before is not None and before>0),'Invalid pagination cursor.')
        messages=[m for m in conversation_messages(g.db,cid) if before is None or m['id']<before]
        page=messages[-50:]
        return dict(conversation=summary(g.book,row,g.user['id']),messages=page,
                    next_before=page[0]['id'] if len(messages)>len(page) else None)

    @app.post('/api/messages/conversations/<int:cid>/send')
    def send(cid):
        uid=g.user['id']
        row=authorize(g.book,cid,uid)
        other=next(p for p in participants(row) if p!=uid)
        check(row['status']=='active' and eligible(g.book,other),'Recipient is not available.',403)
        content,nonce=g.data.get('content'),g.data.get('nonce')
        check(isinstance(content,str) and 1<=len(content)<=2000 and bool(content.strip()) and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]',content),'Enter 1–2,000 valid text characters.')
        content=content.replace('\r\n','\n').replace('\r','\n')
        check(isinstance(nonce,str) and re.fullmatch('[A-Za-z0-9_-]{16,64}',nonce),'Invalid message request token.')
        previous=g.db.rows('messages',conversation=cid,sender=uid,nonce=nonce)
        if previous:
            check(previous[0]['content']==content,'Message request token already used.',409)
            return dict(message=previous[0])
        throttle('chat-send:'+uid,60)
        at=stamp()
        mid=g.db.add('messages',conversation=cid,sender=uid,receiver=other,nonce=nonce,content=content,
                     sent=at,status='sent')
        row['updated']=at
        g.db.add('chat_notifications',message=mid,receiver=other,status='queued',created=at,updated=at)
        audit(g.db,uid,'message_sent',cid,message=mid)
        g.chat_wake=True
        return dict(message=g.db.get('messages',mid)),201

    @app.post('/api/messages/conversations/<int:cid>/receipt')
    def receipt(cid):
        uid=g.user['id']
        authorize(g.book,cid,uid)
        ids=g.data.get('ids')
        read=g.data.get('read',False)
        check(isinstance(ids,list) and len(ids)<=100 and all(type(i) is int and i>0 for i in ids) and type(read) is bool,'Invalid receipt.')
        rows=[g.db.get('messages',i) for i in set(ids)]
        check(all(m and m['conversation']==cid and m['receiver']==uid for m in rows),'Invalid message receipt.',403)
        changed=[]
        for m in rows:
            if not m.get('delivered_at'):
                m.update(delivered_at=stamp(),status='delivered');changed.append(m['id'])
            if read and not m.get('read_at'):
                m.update(read_at=stamp(),status='read');changed.append(m['id'])
        if changed:
            audit(g.db,uid,'messages_read' if read else 'messages_delivered',cid,messages=sorted(set(changed)))
        return dict(unread=unread(g.db,uid))

    @app.post('/api/messages/conversations/<int:cid>/transcript')
    def transcript(cid):
        uid=g.user['id']
        row=g.db.get('conversations',cid)
        check(row,'Conversation not found.',404)
        is_participant=uid in participants(row)
        reason=g.data.get('reason')
        if not is_participant:
            check(g.user['role']=='admin' and env.get('CHAT_ADMIN_TRANSCRIPTS')=='1' and isinstance(reason,str) and reason in ADMIN_REASONS,
                  'Conversation not found.',404)
        fmt=g.data.get('format')
        check(isinstance(fmt,str) and fmt in CHAT_FORMATS,'Choose PDF, TXT or CSV.')
        throttle('chat-export:'+uid,15)
        data=render_transcript(g.book,row,fmt)
        audit(g.db,uid,'transcript_downloaded' if is_participant else 'admin_transcript_downloaded',cid,
              format=fmt,reason=reason if not is_participant else 'participant')
        return send_file(io.BytesIO(data),mimetype=CHAT_FORMATS[fmt],as_attachment=True,
                         download_name=f'lendwell-conversation-{cid}.{fmt}',max_age=0)

    @app.get('/api/messages/admin')
    def monitor():
        check(g.user['role']=='admin','Administrator access required.',403)
        rows=g.db.rows('conversations')
        messages=g.db.rows('messages')
        q=request.args.get('q','').strip().lower()[:50]
        selected=[r for r in rows if not q or any(q in uid for uid in participants(r))]
        selected=sorted(selected,key=lambda r:r['updated'],reverse=True)
        page=max(1,request.args.get('page',1,type=int))
        activities=Counter(m['sent'][:10] for m in messages)
        counts=Counter(n['status'] for n in g.db.rows('chat_notifications'))
        return dict(total_conversations=len(rows),total_messages=len(messages),
                    active_conversations=sum(r['status']=='active' for r in rows),
                    activity=sorted(activities.items())[-14:],notifications=dict(counts),
                    admin_transcripts=env.get('CHAT_ADMIN_TRANSCRIPTS')=='1',matches=len(selected),
                    conversations=[dict(id=r['id'],participants=[person(g.book.user(u)) for u in participants(r)],
                                        updated=r['updated'],status=r['status'],messages=sum(m['conversation']==r['id'] for m in messages)) for r in selected[(page-1)*50:page*50]],
                    audit=g.db.rows('chat_audit')[-100:][::-1])
