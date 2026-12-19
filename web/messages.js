/* Private account-to-account messages. The existing AI support chat is separate. */
(() => {
  let uid=null, page=null, selected=null, timer=null, epoch=0, unreadCount=null, busy=false;
  let historyRows=[], older=null, current=null, draftToken=null, adminPage=1;
  const el=id=>document.getElementById(id);
  const time=s=>s?new Date(s).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'medium'}):'';
  const error=e=>{const box=el('message-error')||el('monitor-error');if(box)box.textContent=e.message;else toast(e.message)};
  const button=(label,attrs='',cls='outline')=>`<button type="button" class="${cls}" ${attrs}>${label}</button>`;
  const person=p=>`${esc(p.name)} <small>${esc(p.id)} · ${esc(p.kind)}</small>`;
  const badge=n=>n?`<span class="message-count">${n}</span>`:'';
  function count(n,notify=true){
    if(notify&&unreadCount!==null&&n>unreadCount&&page!=='Messages')toast('You have a new Lendwell message.');
    unreadCount=n;
    if(state)state.unreadMessages=n;
    const b=el('messages-badge');if(b){b.hidden=!n;b.textContent=n;}
  }
  async function downloadTranscript(id,fmt,reason){
    const res=await fetch(`/api/messages/conversations/${id}/transcript`,{
      method:'POST',headers:{'Content-Type':'application/json','X-Lendwell':'demo','X-CSRF':state.csrf},
      body:JSON.stringify({format:fmt,reason})
    });
    if(!res.ok){const data=await res.json();throw new Error(data.error||'Download unavailable.');}
    const url=URL.createObjectURL(await res.blob()),a=document.createElement('a');
    a.href=url;a.download=`lendwell-conversation-${id}.${fmt}`;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function mount(){
    const host=el('messages-center');if(!host)return;
    host.innerHTML=`<section class="message-shell" id="message-shell">
      <div class="message-list-panel"><div class="message-list-title"><h3>Conversations</h3>${button('+ New','id="message-new"','primary')}</div>
      <label class="message-search">Search conversations<input id="message-search" placeholder="Name or user ID" maxlength="70" autocomplete="off"></label>
      <div id="message-directory" hidden><label>Find an eligible account<input id="message-person-search" placeholder="Name or user ID" maxlength="70" autocomplete="off"></label><div id="message-people"></div></div>
      <div id="message-list" class="message-list"><p class="empty">Loading conversations…</p></div></div>
      <div class="message-thread"><div id="message-top" class="message-top"><div><h3>Private messages</h3><small>Select a conversation or start a new one.</small></div></div>
      <div id="message-error" role="alert" class="message-error"></div><div id="message-history" class="message-history" aria-live="polite"><div class="message-empty">${icon('shield',32)}<h3>Private one-to-one conversations</h3><p>Only participants can open a thread; any authorized administrative exports are audited. Do not share real credentials, identity or financial records.</p></div></div>
      <form id="message-compose" class="message-compose" hidden><label class="message-input-label" for="message-input">Message</label><textarea id="message-input" rows="2" maxlength="2000" placeholder="Write a message…" required></textarea><button class="primary" type="submit">Send ${icon('arrow',16)}</button></form></div></section>`;
    host.querySelector('#message-new').onclick=()=>{const d=el('message-directory');d.hidden=!d.hidden;if(!d.hidden){el('message-person-search').focus();directory();}};
    el('message-search').addEventListener('input',()=>list().catch(error));
    el('message-person-search').addEventListener('input',()=>directory().catch(error));
    el('message-compose').addEventListener('submit',async e=>{
      e.preventDefault();e.stopPropagation();if(!selected||!current?.can_send)return;
      const textarea=el('message-input'),content=textarea.value;if(!content.trim())return;
      const cid=selected;
      if(!draftToken||draftToken.content!==content||draftToken.cid!==cid)draftToken={content,cid,nonce:crypto.randomUUID()};
      const submit=e.currentTarget.querySelector('button');submit.disabled=true;
      try{
        await api(`messages/conversations/${cid}/send`,{content,nonce:draftToken.nonce});
        draftToken=null;
        if(selected===cid&&textarea.isConnected){textarea.value='';el('message-error').textContent='';await load(true);await list();}
      }catch(e){error(e)}finally{submit.disabled=false;}
    });
    el('message-compose').hidden=!selected;
    if(selected)el('message-shell').classList.add('message-selected');
  }
  async function directory(){
    const here=epoch,field=el('message-person-search');if(!field)return;
    const q=field.value,data=await api('messages/people?q='+encodeURIComponent(q));
    if(here!==epoch||!field.isConnected||field.value!==q)return;
    const box=el('message-people');box.innerHTML=data.people.length?data.people.map(p=>`<button type="button" class="message-person" data-user="${esc(p.id)}">${person(p)}<span>+</span></button>`).join(''):'<small>No eligible accounts found.</small>';
    box.querySelectorAll('[data-user]').forEach(b=>b.onclick=async()=>{
      b.disabled=true;try{const c=await api('messages/conversations',{user_id:b.dataset.user});if(here!==epoch)return;el('message-directory').hidden=true;await open(c.id);await list();}catch(e){error(e)}finally{b.disabled=false;}
    });
  }
  async function list(){
    const field=el('message-search'),here=epoch;if(!field)return;
    const q=field.value,data=await api('messages/conversations?q='+encodeURIComponent(q));
    if(here!==epoch||!field.isConnected||q!==field.value)return;
    count(data.unread);
    const box=el('message-list');
    box.innerHTML=data.conversations.length?data.conversations.map(c=>`<button type="button" class="message-conversation ${c.id===selected?'selected':''}" data-conversation="${c.id}"><span class="message-avatar">${esc(c.participant.name.slice(0,1))}</span><span class="message-list-body"><strong>${esc(c.participant.name)}</strong><small>${esc(c.participant.id)} · ${esc(c.participant.kind)}</small><span class="message-preview">${esc(c.last?.content||'No messages yet')}</span><small>${esc(time(c.last?.sent||c.updated))}</small></span>${badge(c.unread)}</button>`).join(''):'<p class="empty">No conversations match. Start a new one.</p>';
    box.querySelectorAll('[data-conversation]').forEach(b=>b.onclick=()=>open(Number(b.dataset.conversation)).then(list).catch(error));
  }
  async function open(id){
    selected=id;current=null;historyRows=[];older=null;draftToken=null;
    el('message-input').value='';el('message-compose').hidden=true;
    el('message-shell').classList.add('message-selected');el('message-history').innerHTML='<p class="empty">Loading messages…</p>';
    await load(true);
  }
  function header(){
    if(!current)return;
    const box=el('message-top');
    box.innerHTML=`<div class="message-peer">${button('←','id="message-back" aria-label="Back to conversations"','message-back outline')}<span class="message-avatar">${esc(current.participant.name.slice(0,1))}</span><div><h3>${esc(current.participant.name)}</h3><small>${esc(current.participant.id)} · ${esc(current.participant.kind)}</small></div></div><div class="message-downloads"><label>Download history<select id="message-format"><option value="pdf">PDF</option><option value="txt">TXT</option><option value="csv">CSV</option></select></label>${button('Download','id="message-download"','outline')}</div>`;
    el('message-back').onclick=()=>{el('message-shell').classList.remove('message-selected');};
    el('message-download').onclick=async()=>{const b=el('message-download');b.disabled=true;try{await downloadTranscript(selected,el('message-format').value);}catch(e){error(e)}finally{b.disabled=false;}};
    const form=el('message-compose');form.hidden=false;form.querySelector('button').disabled=!current.can_send;el('message-input').disabled=!current.can_send;
    if(!current.can_send)el('message-error').textContent='This account is not available for new messages.';
  }
  function render(scrollMode){
    const box=el('message-history');if(!box)return;
    const prevHeight=box.scrollHeight,prevTop=box.scrollTop,nearBottom=prevHeight-prevTop-box.clientHeight<100;
    box.innerHTML=(older?`<div class="message-older">${button('Load earlier messages','id="message-older"')}</div>`:'')+(historyRows.length?historyRows.map(m=>`<div class="message-line ${m.sender===uid?'own':''}"><div class="message-bubble"><div class="message-text">${esc(m.content)}</div><div class="message-meta">${esc(time(m.sent))}${m.sender===uid?` <span aria-label="${esc(m.status)}">${m.status==='read'?'✓✓ Read':m.status==='delivered'?'✓✓ Delivered':'✓ Sent'}</span>`:''}</div></div></div>`).join(''):'<div class="message-empty"><h3>Start the conversation</h3><p>Send a message to this account.</p></div>');
    if(scrollMode==='older')box.scrollTop=box.scrollHeight-prevHeight+prevTop;
    else if(scrollMode==='bottom'||nearBottom)box.scrollTop=box.scrollHeight;
    else box.scrollTop=prevTop;
    const olderButton=el('message-older');if(olderButton)olderButton.onclick=()=>load(false,older).catch(error);
  }
  async function load(force=false,before=null){
    const cid=selected,here=epoch;if(!cid||!el('message-history'))return;
    const data=await api(`messages/conversations/${cid}${before?'?before='+before:''}`);
    if(here!==epoch||cid!==selected||!el('message-history'))return;
    const prior=current,oldest=historyRows[0]?.id;
    current=data.conversation;
    const previousRows=historyRows,previousOlder=older;
    // If more than a page arrived since the last poll, restart from the latest
    // page rather than silently leaving a hole in the locally cached history.
    const gap=!before&&previousRows.length&&data.messages.length===50&&!data.messages.some(m=>previousRows.some(p=>p.id===m.id));
    const map=new Map((gap?[]:previousRows).map(m=>[m.id,m]));data.messages.forEach(m=>map.set(m.id,m));
    historyRows=[...map.values()].sort((a,b)=>a.id-b.id);
    if(before||!oldest||gap)older=data.next_before;
    if(force||!prior||prior.can_send!==current.can_send)header();
    if(force||before||previousOlder!==older||previousRows.length!==historyRows.length||historyRows.some((m,i)=>m.id!==previousRows[i]?.id||m.status!==previousRows[i]?.status))render(before?'older':force?'bottom':null);
    // Acknowledge delivery on retrieval; mark read only when the thread is visible.
    const unseen=data.messages.filter(m=>m.receiver===uid&&!m.read_at);
    const visible=!document.hidden&&el('message-shell').classList.contains('message-selected');
    const ids=unseen.filter(m=>visible||!m.delivered_at).map(m=>m.id);
    if(ids.length){const r=await api(`messages/conversations/${cid}/receipt`,{ids,read:visible});if(here===epoch)count(r.unread,false);}
  }
  function mountMonitor(){
    const host=el('messages-monitor');if(!host)return;
    host.innerHTML='<div id="monitor-error" class="message-error" role="alert"></div><div id="monitor-stats"></div><article><div class="row"><h3>Conversation metadata</h3><label>Search by user ID<input id="monitor-search" maxlength="50" placeholder="User ID"></label></div><div id="monitor-list"></div><div class="actions" id="monitor-pages"></div></article><article><h3>Communication audit</h3><div id="monitor-audit"></div></article>';
    el('monitor-search').addEventListener('input',()=>{adminPage=1;monitor().catch(error)});
    monitor().catch(error);
  }
  async function monitor(){
    const field=el('monitor-search'),here=epoch;if(!field)return;
    const q=field.value,data=await api('messages/admin?q='+encodeURIComponent(q)+'&page='+adminPage);
    if(here!==epoch||!field.isConnected||field.value!==q)return;
    const stats=[['Total conversations',data.total_conversations],['Total messages',data.total_messages],['Active conversations',data.active_conversations],['SMTP delivered',data.notifications.delivered||0]];
    el('monitor-stats').innerHTML=`<div class="stats">${stats.map(([k,v])=>`<article><small>${k}</small><strong>${v}</strong></article>`).join('')}</div><div class="two charts"><article><h3>Daily message volume (UTC)</h3>${data.activity.length?bars(data.activity.map(x=>x[0].slice(5)),data.activity.map(x=>x[1]),String):'<p class="empty">No messages yet.</p>'}</article><article><h3>Email notification status</h3>${facts(Object.entries(data.notifications))}<p>${data.admin_transcripts?'Third-party exports enabled by local administrator policy. A reason is required and logged.':'Third-party chat content and transcripts are not available to administrators by default.'}</p></article></div>`;
    el('monitor-list').innerHTML=data.conversations.map(c=>`<div class="item monitor-item"><div><strong>#${c.id} · ${c.participants.map(p=>esc(p.id)).join(' ↔ ')}</strong><small>${c.participants.map(p=>esc(p.kind)).join(' / ')} · ${c.messages} messages · ${esc(time(c.updated))}</small></div>${data.admin_transcripts?`<div class="actions"><select aria-label="Export reason" id="reason-${c.id}"><option value="">Select authorized reason</option><option value="complaint">Complaint</option><option value="security_review">Security review</option><option value="authorized_retention">Authorized retention</option></select><select aria-label="Transcript format" id="format-${c.id}"><option value="pdf">PDF</option><option value="txt">TXT</option><option value="csv">CSV</option></select>${button('Audited export',`data-admin-export="${c.id}"`)}</div>`:''}</div>`).join('')||'<p class="empty">No matching conversations.</p>';
    el('monitor-list').querySelectorAll('[data-admin-export]').forEach(b=>b.onclick=async()=>{const id=b.dataset.adminExport;try{const reason=el('reason-'+id).value;if(!reason)throw new Error('Choose an authorized reason.');await downloadTranscript(id,el('format-'+id).value,reason);await monitor();}catch(e){error(e)}});
    el('monitor-pages').innerHTML=`${button('Previous','id="monitor-prev" '+(adminPage===1?'disabled':''))}<small>Page ${adminPage} · ${data.matches} matching</small>${button('Next','id="monitor-next" '+(adminPage*50>=data.matches?'disabled':''))}`;
    el('monitor-prev').onclick=()=>{adminPage--;monitor().catch(error)};el('monitor-next').onclick=()=>{adminPage++;monitor().catch(error)};
    el('monitor-audit').innerHTML=data.audit.map(a=>`<div class="item"><div><b>${esc(a.event.replaceAll('_',' '))}</b><small>${esc(a.actor)} · conversation #${a.conversation} · ${esc(time(a.created))}${a.details?.reason?' · '+esc(a.details.reason):''}</small></div></div>`).join('')||'<p class="empty">No events yet.</p>';
  }
  async function poll(){
    if(busy||!uid)return;busy=true;const here=epoch;
    try{
      if(page==='Messages'&&el('messages-center')){await list();if(selected)await load();}
      else{const r=await api('messages/summary');if(here===epoch)count(r.unread);}
    }catch(e){if(here===epoch&&e.status===401){clearInterval(timer);timer=null;}else if(here===epoch&&page==='Messages')error(e);}
    finally{busy=false;}
  }
  window.messagesUI={sync(me,next){
    epoch++;clearInterval(timer);timer=null;page=next;
    if(!me||me.id!==uid){uid=me?.id||null;selected=null;current=null;historyRows=[];older=null;draftToken=null;unreadCount=null;adminPage=1;}
    if(!uid)return;
    count(state.unreadMessages||0,false);
    if(page==='Messages'){mount();list().catch(error);if(selected)load(true).catch(error);}
    else if(page==='Communication monitoring'){mountMonitor();}
    timer=setInterval(poll,5000);
  }};
  if(state?.me)window.messagesUI.sync(state.me,tab);
})();
