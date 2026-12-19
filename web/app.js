const $=s=>document.querySelector(s), root=$('#app'), modal=$('#modal')
const money=n=>'₹'+Number(n).toLocaleString('en-IN',{maximumFractionDigits:0})
const date=s=>new Date(s).toLocaleString(window.lendwellLanguage()==='te'?'te-IN':'en-IN',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'})
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const kinds=['Home','Personal','Vehicle','Education','Business','Gold']
const levels=['Low','Intermediate','High'],colors=['#26654e','#d69c50','#b4513b']
const paths={
 Home:'M2 11 12 3l10 8 M5 10v11h14V10 M10 21v-7h4v7 M16 6V4h3v5',
 Personal:'M8 7a4 4 0 1 0 8 0 4 4 0 1 0-8 0 M4 21v-2a8 6 0 0 1 16 0v2',
 Vehicle:'M3 11l2.6-6h12.8L21 11v8H3z M3 11h18 M6 15h2m8 0h2 M5 19v2m14-2v2 M1 10h2m18 0h2',
 Education:'M1 9l11-6 11 6-11 6z M5 12v6q7 5 14 0v-6 M22 10v7',
 Business:'M3 7h18v14H3z M8 7V3h8v4 M3 12q9 4 18 0 M12 13v3',
 Gold:'M2 10l5-6h10l5 6-10 11z M2 10h20 M12 4l-4 6 4 11 4-11z',
 arrow:'M4 12h16m-6-6 6 6-6 6',up:'M5 19 19 5 M6 5h13v13',close:'M5 5l14 14M5 19 19 5',
 shield:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6z M8 12l3 3 5-6',
 play:'M9 7l8 5-8 5z M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0',
 bell:'M3 17q2-2 2-6 0-8 7-8t7 8q0 4 2 6z M10 20q2 3 4 0',
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 file:'M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6m-6 4h5',
 chain:'M10 13a5 5 0 0 0 7 0l4-4a5 5 0 0 0-7-7l-2 2 M14 11a5 5 0 0 0-7 0l-4 4a5 5 0 0 0 7 7l2-2',
 plus:'M12 4v16M4 12h16',logout:'M10 4H4v16h6m-1-8h13m-5-5 5 5-5 5',
 bank:'M2 8 12 2l10 6z M5 11v7m5-7v7m4-7v7m5-7v7M2 21h20',
 refresh:'M21 4v6h-6 M21 10A9 9 0 1 0 20 17',check:'m4 13 5 5L20 6',
 chart:'M4 20V9m8 11V3m8 17v-6',menu:'M3 6h18M3 12h18M3 18h18'
}
const icon=(name,size=20)=>`<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.65"><path d="${paths[name]}"/></svg>`
const brand=`<a class="brand" href="/"><img src="/web/mark.svg" width="35" alt="">Lendwell</a>`
const languageMenu=`<select class="language-menu" data-language aria-label="Language"><option value="en" lang="en">English</option><option value="te" lang="te">తెలుగు</option></select>`
const button=(label,action,cls='primary',extra='')=>`<button type="button" class="${cls}" data-a="${action}" ${extra}>${label}</button>`
const field=(label,name,value='',type='text',attr='')=>`<label>${label}<input required name="${name}" value="${esc(value)}" type="${type}" ${attr}></label>`
const opt=(v,l=v)=>`<option value="${esc(v)}">${esc(l)}</option>`
const select=(label,name,options)=>`<label>${label}<select name="${name}" required>${options}</select></label>`
const badge=s=>`<span class="badge ${esc(s.split(' ')[0])}">${esc(s)}</span>`
const empty=s=>`<p class="empty">${s}</p>`
const facts=pairs=>`<dl>${pairs.map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>`
let state,tab='Overview',selected=0,cat='Personal',timer,working=false
function toast(message){
 $('#toast').textContent=message;$('#toast').classList.add('show')
 clearTimeout(timer);timer=setTimeout(()=>$('#toast').classList.remove('show'),4200)
}
function popup(title,html,wide=false){
 modal.className=wide?'wide':''
 modal.innerHTML=`<div class="row"><h2 id="title">${title}</h2>${button(icon('close'),'close','circle','aria-label="Close"')}</div><div id="error" role="alert"></div>${html}`
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
async function api(path,body){
 const options=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Lendwell':'demo','X-Lendwell-Language':window.lendwellLanguage(),'X-CSRF':state?.csrf||''},body:JSON.stringify(body)}
 let res,data
 try{
  res=await fetch('/api/'+path,options)
 }catch{
  throw new Error('Cannot connect to Lendwell at '+location.origin+'. Run Start-Lendwell.cmd and keep its window open. Use the address it displays.')
 }
 try{data=await res.json()}catch{
  throw new Error('Unexpected server response (HTTP '+res.status+'). Open the address shown by Start-Lendwell.cmd.')
 }
 if(!res.ok)throw Object.assign(new Error(data.error||'Request failed'),{status:res.status,reverted:data.reverted})
 return data
}
function home(){
 window.lendingChat?.sync(null)
 window.messagesUI?.sync(null)
 state=null
 root.innerHTML=`<header><div class="wrap row">${brand}
 <nav><a href="#loans">Loan types</a><a href="#how">How it works</a><a href="#calculator">EMI calculator</a><a href="#trust">Security</a></nav>
 <div class="actions">${languageMenu}${button('Log in','login','plain')}${button('Register '+icon('up',16),'register')}${button(icon('menu'),'menu','circle mobile','aria-label="Menu"')}</div></div></header>
 <main><section class="hero"><canvas id="landscape" aria-label="An illustrated stone bridge across a green valley at sunrise"></canvas>
 <div class="wrap"><div class="intro"><div class="kicker"><span></span>Smart lending platform</div>
 <h1>A clearer path<br>to <i>borrowing.</i></h1>
 <p>Apply once, compare offers from verified lenders, and follow every step on a secure, transparent ledger.</p>
 <div class="actions">${button('Get started '+icon('arrow'),'register')}${button(icon('play',19)+' Explore demo','demo','outline')}</div>
 </div></div></section>
 <section class="wrap section" id="loans"><div class="row"><h2>What are you borrowing for?</h2><a href="#calculator" class="textlink">Calculate your EMI ${icon('arrow',17)}</a></div>
 <div class="categories">${kinds.map(k=>button(`<span>${icon(k,30)}</span>${k} loan ${icon('up',17)}`,'kind:'+k,'kind')).join('')}</div></section>
 <section class="cream" id="calculator"><div class="wrap split section"><div><div class="kicker">Loan planner</div><h2>Estimate your monthly payment</h2>
 ${select('Loan type','planType',kinds.map(k=>opt(k,k+' loan')).join(''))}
 ${[['Loan amount','amount',10000,10000000,10000,2500000],['Tenure in months','months',3,360,1,120],['Annual interest (%)','interest',1,30,.1,8.5]].map(([l,n,min,max,step,v])=>`<label><span class="row">${l}<output id="out${n}"></output></span><input name="${n}" type="range" value="${v}" min="${min}" max="${max}" step="${step}"></label>`).join('')}</div>
 <article id="estimate"></article></div></section>
 <section class="section wrap" id="how"><h2>How it works</h2><div class="three">
 ${[['One application','Choose a demo bank profile, enter your request and see which factors shape your risk assessment.'],['Compare offers','Check rates, monthly payments and total costs side by side. Choose the terms that suit you.'],['Track repayments','View the signed timeline, download your agreement and make simulated repayments.']].map(([t,p],i)=>`<div><div class="kicker">0${i+1}</div><h3>${t}</h3><p>${p}</p></div>`).join('')}</div></section>
 <footer id="trust"><div class="wrap section"><h2>${icon('shield',30)} Trust you can verify</h2><p>Signed demo identities, encrypted documents and a verifiable chain of events. Inspect a record or test a changed copy in the ledger explorer.</p>${button('Explore demo '+icon('arrow'),'demo','outline')}<hr>Hackathon sandbox · Synthetic profiles only · No real lending or transfers</div></footer></main>`
 landscape($('#landscape'));calc()
}
function calc(){
 const val=n=>+$('[name='+n+']').value
 let a=val('amount'),n=val('months'),r=val('interest')/1200,t=Math.round(n*a*r/(1-(1+r)**-n))
 $('#outamount').textContent=money(a);$('#outmonths').textContent=n;$('#outinterest').textContent=val('interest')+'%'
 $('#estimate').innerHTML=`<div class="muted">Monthly instalment</div><h2>${money(t/n)}</h2>${pie(['Principal','Interest'],[a,t-a],money,'Total',money(t))}<p>Illustrative figures only. Lenders set their own rates.</p>${button('Start application '+icon('arrow'),'register')}`
}
const demoWarning='<p class="sub">Use your registered user ID and demo password. Every sign-in requires a one-time email code.</p>'
let challenge=null,countdown
function login(demo=false,id=''){
 clearInterval(countdown)
 challenge=null
 popup(demo?'Choose a test account':'Log in',`${demoWarning}
 <form id="login">${field('User ID','id',id,'text','autocomplete="username" maxlength="24"')}${field('Password','password','','password','autocomplete="current-password"')}<button class="primary full">Continue to verification ${icon('arrow')}</button></form>
 <details ${demo?'open':''}><summary>Demo account IDs</summary><div class="actions">${['user','lender','admin','business','bank'].map(u=>button(u,'fill:'+u,'outline')).join('')}</div>
 <p class="sub">Use your assigned demo password. Business and bank invitations, when configured, create accounts only after email verification and require administrator approval.</p></details>
 ${button('Register a borrower or lender','register','plain')}`)
}
function verification(info){
 clearInterval(countdown)
 challenge=info.challenge
 const title={login:'Verify your login',register:'Verify registration',activate:'Activate your account'}[info.purpose]
 const local=info.transport==='local'
 popup(title,`<div class="otp-note">${icon('shield',23)}<div>${local?'Local test inbox':'Email verification'}<small>${local?esc(info.alias):'Check the email associated with your account.'}</small></div></div>
 <p>Enter the six-digit code. It expires in five minutes and can be used once.</p>
 ${local?`<p class="sub">For this local test, run the following command from the project folder.</p><pre>python inbox.py ${esc(info.alias)}</pre>`:''}
 <form id="otp"><label>Email code<input name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" placeholder="000000" required></label>
 <button class="primary full">${info.purpose==='register'?'Verify & register':'Verify & sign in'} ${icon('arrow',17)}</button></form>
 <div class="row">${button('Resend code','resend','link','id="resend" disabled')}${button('Start again',info.purpose==='register'?'register':'login','link')}</div>`)
 $('#otp input').focus()
 const ready=Date.now()+info.resendIn*1000
 function tick(){
  let b=$('#resend'),seconds=Math.ceil((ready-Date.now())/1000)
  if(!b||!modal.open){clearInterval(countdown);return}
  b.textContent=seconds>0?'Resend in '+seconds+'s':'Resend code'
  b.disabled=seconds>0
  if(!b.disabled)clearInterval(countdown)
 }
 tick();countdown=setInterval(tick,500)
}
function download(name,text,type='text/plain'){
 let url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a')
 a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
}
function pie(labels,values,format=String,title='Total',total=null){
 const sum=values.reduce((a,b)=>a+b,0)
 let offset=0
 return `<div class="pie"><div><svg viewBox="0 0 120 120" role="img" aria-label="${labels.map((v,i)=>v+' '+values[i]).join(', ')}"><circle cx="60" cy="60" r="50" stroke="#edece5" fill="none" stroke-width="17"/>
 ${values.map((n,i)=>{let len=sum?n*100/sum:0,prior=offset;offset+=len;return `<circle cx="60" cy="60" r="50" pathLength="100" stroke-dasharray="${len} ${100-len}" stroke-dashoffset="-${prior}" transform="rotate(-90 60 60)" stroke="${colors[i]}" fill="none" stroke-width="17"/>`}).join('')}</svg>
 <div><small>${title}</small><strong>${total??sum}</strong></div></div>
 <section>${labels.map((v,i)=>`<div><b style="background:${colors[i]}"></b>${v}<strong>${format(values[i])}</strong></div>`).join('')}</section></div>`
}
function bars(labels,values,format=String){
 return `<div class="bars">${values.map((n,i)=>`<div><strong>${format(n)}</strong><div style="height:${Math.max(1,n*74/Math.max(...values,1))}%"></div><small>${labels[i]}</small></div>`).join('')}</div>`
}


const role=()=>state.me.role,borrower=()=>state.me.canBorrow,lender=()=>state.me.canLend,admin=()=>role()==='admin'
const current=()=>state.loans.find(l=>l.id==selected)
async function refresh(next=tab){
 state=await api('dashboard');tab=next;draw()
}
function draw(){
 window.lendingChat?.sync(state.me)
 const u=state.me,unread=state.notices.filter(n=>!n.seen).length
 const pages={'Overview':'grid','Applications':'file','Messages':'file',...(admin()?{'Accounts':'Personal','Products':'Business','Communication monitoring':'chart'}:{}),
 'Transactions':'bank','Documents':'file','Ledger':'chain','Notifications':'bell','Profile':'shield'}
 const titles={Overview:borrower()?'Welcome, '+esc(u.name.split(' ')[0]):lender()?esc(u.category)+' lending':'Platform overview',Ledger:'Ledger explorer',Profile:'Identity & profile'}
 root.innerHTML=`<div class="workspace"><aside>${brand}<div class="role">${esc(u.role)} workspace</div>
 <nav>${Object.entries(pages).map(([p,i])=>button(icon(i,18)+p+(p==='Messages'?`<b id="messages-badge" ${state.unreadMessages?'':'hidden'}>${state.unreadMessages||0}</b>`:p==='Notifications'&&unread?'<b>'+unread+'</b>':''),'tab:'+p,p===tab?'on':'')).join('')}</nav>
 <div class="asidefoot">${button(icon('logout',18)+' Log out','logout','plain')}<small>Simulation only · Demo INR</small></div></aside>
 <main class="desk"><div class="row top"><div class="actions">${button(icon('menu'),'sidebar','circle mobile','aria-label="Navigation"')}<span>${esc(u.name)} &nbsp; / &nbsp; ${esc(u.id)}</span></div>
 <div class="actions">${languageMenu}${button(icon('refresh',17),'refresh','circle','aria-label="Refresh data"')}${button(icon('bell',18)+(unread?'<em></em>':''),'tab:Notifications','circle','aria-label="Notifications"')}${button(esc(u.name.slice(0,1)),'tab:Profile','avatar','aria-label="Profile"')}${button(icon('logout',17),'logout','circle mobile','aria-label="Log out"')}</div></div>
 <div class="row heading"><h1>${titles[tab]||tab}</h1>${borrower()&&['Applications','Overview'].includes(tab)?button(icon('plus',18)+' New application','apply'):badge(state.verification.ok?'Ledger verified':'Integrity failure')}</div>
 <div id="content">${page()}</div><p class="foot">${esc(state.database)} · ${state.otpTransport==='local'?'Local test inbox':'Brevo OTP'} · Simulated transactions</p></main></div>`
 window.messagesUI?.sync(state.me,tab)
}
function page(){
 switch(tab){
 case 'Overview':return summary()
 case 'Messages':return '<div id="messages-center"></div>'
 case 'Communication monitoring':return '<div id="messages-monitor"></div>'
 case 'Applications':return selected&&current()?detail(current()):`<article>${filters()}<div id="results">${loanList(state.loans)}</div></article>`
 case 'Profile':return profile()
 case 'Ledger':return ledger()
 case 'Documents':return `<article><h3>Encrypted document vault</h3><p>Open a record to verify its content identifier across the storage nodes.</p>${documents(state.docs)}</article>`
 case 'Transactions':return `<article><h3>Disbursements & repayments</h3>${transfers(state.loans.flatMap(l=>l.transfers).sort((a,b)=>b.id-a.id))}</article>`
 case 'Accounts':return accounts()
 case 'Products':return `<article><h3>Loan categories</h3><p>Pausing a category stops new requests. Existing applications stay open.</p>${state.products.map(p=>`<div class="item"><strong>${p.category} loan</strong>${badge(p.enabled?'Enabled':'Paused')}${button(p.enabled?'Pause':'Enable','product:'+p.category+':'+(p.enabled?'Paused':'Enabled'),'outline')}</div>`).join('')}</article>`
 case 'Notifications':return `<article><div class="row"><h3>Activity inbox</h3>${button('Mark all read','seen','outline')}</div>${state.notices.map(n=>`<div class="item"><div>${n.seen?'':'<b class="dot">● </b>'}${esc(n.message)}<small>${date(n.created)}</small></div><small>Local SMTP · ${n.mail}</small></div>`).join('')}</article>`
 }
}
function summary(){
 let loans=state.loans,b=state.bank,active=loans.filter(l=>l.state==='Active')
 let stats=borrower()?[['Demo credit score',b.credit+' / 1000'],['Current balance',money(b.balance)],['Open offers',loans.flatMap(l=>l.offers).filter(o=>o.state==='Offered').length],['Outstanding',money(active.filter(l=>l.owner===state.me.id).reduce((a,l)=>a+l.total-l.paid,0))]]:
 admin()?[['Borrowers',state.users.filter(u=>u.role==='borrower').length],['Lenders',state.users.filter(u=>u.role==='lender').length],['Applications',loans.length],['Pending lenders',state.users.filter(u=>u.status==='Pending').length]]:
 [['To review',loans.filter(l=>l.state==='Review'&&!l.offers.length).length],['Offers sent',loans.filter(l=>l.offers[0]?.rate).length],['To disburse',loans.filter(l=>l.state==='Accepted').length],['Active loans',active.length]]
 let amounts=admin()?['Accepted','Rejected','Active','Completed'].map(k=>[k,loans.filter(l=>l.state===k).length]):[]
 let balances=borrower()?b.balances:kinds.map(k=>loans.filter(l=>l.category===k).length)
 if(lender()&&!borrower())balances=['Review','Accepted','Active','Completed','Closed','Rejected'].map(s=>loans.filter(l=>l.state===s).length)
 let upcoming=active.filter(l=>l.owner===state.me.id&&l.schedule.nextDate).sort((a,b)=>a.schedule.nextDate.localeCompare(b.schedule.nextDate))[0]
 return `<div class="stats">${stats.map(([k,v])=>`<article><small>${k}</small><strong>${v}</strong></article>`).join('')}</div>
 ${admin()?`<article class="strip">${amounts.map(([k,v])=>`<span>${k} <b>${v}</b></span>`).join('')}${button('Manage accounts '+icon('arrow',16),'tab:Accounts','link')}</article>`:''}
 ${admin()?`<article><h3>Business lending and risk history</h3>${facts([['Registered users',state.users.length],['Businesses',state.financeSummary.businesses],['Business applications',state.financeSummary.businessLoans]])}
 ${Object.entries(state.financeSummary.riskCounts).map(([kind,levels])=>`<details><summary>${esc(kind)} assessments</summary>${facts(Object.entries(levels))}</details>`).join('')}</article>`:
 `<article class="strip">${button(state.me.kind==='Business'?'Business financial workspace':'Financial workspace','finance','outline')}</article>`}
 ${borrower()&&upcoming?`<article class="strip"><span>Next instalment &nbsp; <b>${money(upcoming.schedule.due)}</b> &nbsp; due ${upcoming.schedule.nextDate}</span>${button('View loan '+icon('arrow',16),'loan:'+upcoming.id,'link')}</article>`:''}
 <div class="two charts"><article><h3>${borrower()?'Bank balance · last 6 months':admin()?'Applications by category':'Application status'}</h3>
 ${bars(borrower()?balances.map((_,i)=>new Date(new Date().getFullYear(),new Date().getMonth()-5+i,1).toLocaleString('en',{month:'short'})):lender()?['Review','Accepted','Active','Paid','Closed','Declined']:['Home','Personal','Vehicle','Study','Business','Gold'],balances,borrower()?n=>'₹'+(n/1000).toFixed(1)+'k':String)}</article>
 <article><h3>Risk across applications</h3>${pie(levels,levels.map(k=>loans.filter(l=>l.risk.label===k).length))}</article></div>
 <article><div class="row"><h3>Recent applications</h3>${button('View all '+icon('arrow',16),'tab:Applications','link')}</div>${loanList(loans.slice(0,5))}</article>`
}
function filters(){
 return `<div class="two"><label>Search applications<input id="query" placeholder="Loan ID, applicant or category"></label>${select('Status','filter',opt('','All statuses')+[...new Set(state.loans.map(l=>l.state))].map(s=>opt(s)).join(''))}</div>`
}
function loanList(loans){
 return loans.length?loans.map(l=>button(`<span class="symbol">${icon(l.category,21)}</span><div><b>${l.category} loan · #${l.id}</b><small>${borrower()?l.months+' months':esc(l.applicant.name)}</small></div><strong>${money(l.amount)}</strong>${badge(l.risk.label+' risk')}${badge(l.state)}${icon('arrow',16)}`,'loan:'+l.id,'loanrow')).join(''):empty('No applications here yet.')
}
function profile(){
 const u=state.me,b=state.bank,p=u.profile
 return `<article><div class="row"><h3>${esc(u.name)}</h3>${badge(u.verified?'Signature valid':'Mismatch')}</div>${facts(Object.entries(p))}
 <details><summary>Ed25519 identity credential</summary><pre>${esc(JSON.stringify(u.proof,null,2))}</pre></details></article>
 ${borrower()?`<div class="two"><article><h3>Mock bank profile</h3>${facts([['Credit score',b.credit],['Average balance',money(b.balance)],['Loans incl. commitments',b.existing],['Monthly obligations',money(b.obligations)]])}
 <h4>Existing bank loans</h4>${b.loans.length?facts(b.loans.map(l=>[l.name,money(l.balance)+' · EMI '+money(l.emi)])):empty('No external loans.')}</article><article><h3>Sample transactions</h3>${facts(b.transactions.map(t=>[t.description,money(t.amount)]))}
 <h4>12-month repayment history</h4><div class="history">${b.history.map((s,i)=>`<span title="Month ${i+1} · ${s}" class="${s==='Late'?'late':''}"></span>`).join('')}</div><small>${12-b.late} on time · ${b.late} late</small></article></div>`:''}`
}
function riskView(r,full=true){
 if(r.score!==undefined)return '<h3>Synthetic financial risk assessment</h3>'+assessmentView(r)+(full&&r.inputs?`<details><summary>Model inputs</summary>${facts(Object.entries(r.inputs))}</details>`:'')
 return `<div class="row"><h3>ML risk assessment</h3>${badge(r.label+' risk')}</div>
 ${levels.map((k,i)=>`<div class="meter"><span>${k}</span><div><i style="width:${r.probabilities[i]}%;background:${colors[i]}"></i></div><b>${r.probabilities[i]}%</b></div>`).join('')}
 <p>${esc(r.explanation)}</p>${full?`<h4>Main influences</h4>${facts(r.factors.map(f=>[f.name,(f.effect>0?'+':'')+f.effect]))}
 <small>Contributions to high versus low log odds relative to the training average. Positive values increase those odds.</small>
 <details><summary>Model & financial inputs</summary>${facts(Object.entries(r.inputs))}<p>Multinomial logistic regression · ${state.model.training} training rows · ${(state.model.accuracy*100).toFixed(1)}% accuracy on ${state.model.holdout} synthetic holdout rows.</p><code>${r.version}</code></details>`:''}
 <small>Simulated risk classes only. These percentages do not estimate actual default rates.</small>`
}
function applyForm(){
 const cats=state.products.filter(p=>p.enabled).map(p=>p.category)
 if(!cats.length)return toast('All loan categories are paused.')
 popup('New loan application',`<p>Risk assessment uses your linked synthetic bank record.</p><form id="apply">
 <div class="two">${select('Loan type','category',cats.map(k=>opt(k,k+' loan')).join(''))}
 ${field('Requested amount (₹)','amount',450000,'number','min="10000" max="20000000"')}
 ${field('Tenure (months)','months',24,'number','min="3" max="360"')}
 ${field('Preferred annual rate (%)','preference',12,'number','min="0.01" max="36" step=".01"')}
 ${field('Employment details','employment',state.me.profile.occupation+' at Demo Studio')}
 ${field('Demo IFSC','ifsc','DEMO0000001','text','readonly')}</div>
 ${upload(state.me.kind==='Business'?'Business financial statement':'Supporting document')}<div id="preview"></div><div class="actions end">${button('Preview risk','preview','outline')}${button('Save assessment','save-assessment','outline')}${button('Find lenders','match','outline')}<button class="primary">Submit application ${icon('arrow',17)}</button></div></form>`,true)
 const defaultCat=state.me.kind==='Business'?'Business':cat
 if(cats.includes(defaultCat))$('[name=category]').value=defaultCat
}
function detail(l){
 const s=l.schedule,own=l.offers[0],borrower=()=>l.actingRole==='borrower',lender=()=>l.actingRole==='lender'
 const canReview=lender()&&l.state==='Review'&&!own
 return `<div class="row back">${button('← All applications','tab:Applications','link')}${badge(l.state)}</div>
 <div class="two detail"><div><article><div class="row"><h2>${l.category} · #${l.id}</h2>${icon(l.category,30)}</div>
 ${facts([['Applicant',l.applicant.name],['Identity',l.applicant.verified?'Signature verified':'Invalid'],['Requested',money(l.amount)],['Tenure',l.months+' months'],['Employment',l.employment],['Monthly income',money(l.income)],['Existing loans',l.risk.inputs.existing],['Bank balance',money(l.risk.inputs.balance)],['Credit score',l.risk.inputs.credit],['Late payments',l.risk.inputs.late],['Sent to',l.routed.join(', ')],['Submitted',date(l.created)]])}
 ${canReview?`<div class="actions">${button('Approve & offer','offer')}${button('Decline','decline','outline')}</div>`:''}
 ${lender()&&l.state==='Accepted'?button('Disburse '+money(l.amount),'confirm:disburse'):''}
 ${borrower()&&l.state==='Accepted'?'<p>Waiting for the selected lender to disburse.</p>':''}</article>
 ${l.funded?`<article><h3>Repayment schedule</h3>${facts([['Total including interest',money(l.total)],['Paid',money(l.paid)],['Outstanding',money(s.outstanding)],['Instalments covered',s.instalments+' / '+l.months],['Next payment',s.nextDate?money(s.due)+' · '+s.nextDate:'Paid in full']])}<progress max="${l.total}" value="${l.paid}"></progress>
 ${borrower()&&s.outstanding?button('Make a repayment','repay'):''}</article>`:''}</div>
 <article>${riskView(l.risk)}</article></div>
 <article><h3>Offers & decisions</h3>${l.offers.length?`<div class="offers">${l.offers.map(o=>`<section><div class="row"><strong>${esc(o.name)}</strong>${badge(o.state)}</div>
 ${o.rate?facts([['Annual rate',(o.rate/100).toFixed(2)+'%'],['Monthly estimate',money(o.total/l.months)],['Total interest',money(o.total-l.amount)],['Total repayment',money(o.total)]]):''}
 ${o.assessment?`<details open><summary>Transaction suitability</summary>${facts([['Lender trust',o.assessment.lender.trust_score],['Lender risk',o.assessment.lender.risk]])}${assessmentView(o.assessment)}</details>`:''}
 <p>${esc(o.reason)}</p><small>${esc(o.terms)}</small>
 ${borrower()&&o.state==='Offered'?`<div class="actions">${button('Accept','confirm:accept:'+o.id)}${button('Reject','confirm:reject:'+o.id,'outline')}</div>`:''}</section>`).join('')}</div>`:empty('No decisions yet.')}</article>
 ${l.transfers.length?`<article><h3>Transactions</h3>${transfers(l.transfers)}</article>`:''}
 <article><h3>Documents</h3>${documents(state.docs.filter(d=>d.loan===l.id))}</article>
 <article><div class="row"><h3>Loan timeline</h3>${button('Verify chain','verify','outline')}</div>
 ${!admin()?`<details><summary>Test an invalid contract action</summary><p>${borrower()?'Attempt to pay more than the balance.':'Attempt disbursement without acceptance or after release.'}</p>${lender()&&l.state==='Accepted'?'Test after disbursement.':button('Run invalid action','invalid','outline')}</details>`:''}
 ${timeline(state.blocks.filter(b=>b.loan===l.id))}</article>`
}
function documents(docs){
 return docs.length?docs.map(d=>`<div class="item"><div><b>${d.name} · ${d.loan?'#'+d.loan:esc(d.owner)}</b><small>${esc(d.owner)} · ${date(d.created)}</small><code>${d.cid}</code></div>${button('Open '+icon('up',15),'doc:'+d.id,'outline')}</div>`).join(''):empty('No documents.')
}
function transfers(list){
 return list.length?list.map(t=>`<div class="item"><div><b>${t.kind==='repay'?'Repayment':'Disbursement'} · #${t.loan}</b><small>${date(t.created)}</small><code>${t.reference}</code></div><b>${money(t.amount)}</b></div>`).join(''):empty('No transactions yet.')
}
function timeline(blocks){
 return blocks.map(b=>`<details><summary>${badge('#'+b.height)} ${esc(b.event)} ${b.loan?'· Loan '+b.loan:''} <small>${esc(b.actor)} · ${date(b.created)}</small></summary><pre>${esc(JSON.stringify({...b,payload:JSON.parse(b.payload)},null,2))}</pre></details>`).join('')
}
function ledger(){
 const v=state.verification
 return `<article><h3>Signed local blockchain</h3><p>${v.ok?v.height+' blocks verified · '+v.loans+' loan records matched their latest commitments.':esc(v.reason)}</p>
 <code>${v.head||''}</code><div class="actions">${button('Verify chain','verify')}${button('Test tampering','tamper','outline')}${admin()?button('Export signed chain','export','outline'):''}</div></article>
 <article><h3>Activity & contract history</h3>${select('Show events','events',opt('all','All permitted events')+opt('contracts','Contract executions')+opt('failures','Failed transactions'))}<div id="events">${timeline(state.blocks)}</div></article>`
}
function accounts(){
 return `<article><h3>Demo accounts & lender approvals</h3>${[...state.users].sort((a,b)=>(b.status==='Pending')-(a.status==='Pending')).map(u=>`<div class="item"><div><b>${esc(u.name)}</b><small>${esc(u.id)} · ${u.role} ${u.category||''} · ${u.activated?'Email verified':'Activation pending'}</small></div>${badge(u.status)}
 ${u.role==='admin'?'':`<div class="actions">${u.status!=='Approved'?button('Approve','manage:'+u.id+':Approved','outline'):button('Suspend','manage:'+u.id+':Suspended','outline')}${u.status==='Pending'?button('Reject','manage:'+u.id+':Rejected','outline'):''}</div>`}</div>`).join('')}</article>`
}


async function readForm(form){
 const data=Object.fromEntries(new FormData(form))
 if(form.id==='apply' && form.elements.file.files.length)data.attachment=checkedProof(form)
 delete data.file
 for(let k of ['sample','amount','income','months','offer'])if(k in data)data[k]=+data[k]
 if(data.rate)data.bps=Math.round(+data.rate*100)
 if(data.preference)data.preferred_bps=Math.round(+data.preference*100)
 return data
}
async function contractAction(action,data){
 if(action==='repay')data.expectedPaid=current().paid
 let result=await api('loans/'+selected+'/'+action,data)
 modal.close();await refresh();toast(result.message)
}
async function submit(form){
 const data=await readForm(form)
 if(form.getAttribute('id')==='login'){
  verification(await api('login',data))
 }else if(form.getAttribute('id')==='register-financial'){
  if(!form.elements.use_existing_account?.checked)delete data.account_number
  delete data.use_existing_account
  delete data.bank_id
  verification(await api('register',{...data,kind:form.dataset.kind,lender_type:data.lender_type||'Individual'}))
 }else if(form.getAttribute('id')==='finance-lender'){
  await api('finance/lender',numeric(data,lenderFields))
  await refresh();await financePanel();toast('Lending preferences saved')
 }else if(form.getAttribute('id')==='otp'){
  const res=await api('otp/verify',{challenge,code:data.code})
  challenge=null;clearInterval(countdown)
  if(res.csrf){
   selected=0;modal.close();await refresh('Overview');window.scrollTo(0,0);return
  }
  popup('Account created',`${res.password?'<p>Save the generated demo password.</p>':''}${facts([['User ID',res.id],...(res.password?[['Demo password',res.password]]:[]),['Status',res.status]])}${res.status==='Pending'?'<p>Ask the administrator to approve this lender under Accounts.</p>':''}${button('Go to login','login')}`)
 }else if(form.getAttribute('id')==='apply'){
  const result=await api('apply',data);selected=result.loan;modal.close();await refresh('Applications')
  window.scrollTo(0,0);toast('Submitted · '+result.risk.label+' risk')
 }else await contractAction(form.getAttribute('id'),data)
}
async function action(a){
 const [key,id,value]=a.split(':')
 switch(key){
 case 'menu':$('header nav').classList.toggle('open');break
 case 'sidebar':$('aside').classList.toggle('open');break
 case 'close':modal.close();break
 case 'kind':
  cat=id;$('[name=planType]').value=id
  let defaults={Home:[2500000,120,8.5],Personal:[300000,24,12],Vehicle:[700000,48,9],Education:[500000,60,8],Business:[900000,36,11],Gold:[120000,12,10]}
  ;['amount','months','interest'].forEach((n,i)=>$('[name='+n+']').value=defaults[id][i])
  calc();$('#calculator').scrollIntoView();break
 case 'login':login();break
 case 'register':financialRegistration('Individual');break
 case 'financial-register':financialRegistration(id);break
 case 'finance':await financePanel();break
 case 'assess-lender':popup('Lender risk assessment',assessmentView((await api('assessments/lender',{})).assessment),true);break
 case 'assess-borrower':applyForm();break
 case 'demo':login(true);break
 case 'resend':verification(await api('otp/resend',{challenge}));break
 case 'fill':login(true,id);break
 case 'logout':await api('logout',{});home();window.scrollTo(0,0);break
 case 'tab':selected=0;await refresh(id);window.scrollTo(0,0);break
 case 'loan':selected=+id;await refresh('Applications');window.scrollTo(0,0);break
 case 'refresh':await refresh();toast('Dashboard updated');break
 case 'seen':await api('seen',{});await refresh();break
 case 'export':download('lendwell-audit.json',JSON.stringify(await api('export',{}),null,2));await refresh();break
 case 'apply':applyForm();break
 case 'sample':case 'altered-proof':{
  const altered=key==='altered-proof'
  const result=await api('proofs/sample',{altered})
  downloadProof(result.pdf,altered?'altered-example':'signed-proof')
  break
 }
 case 'clear-proof':{
  const input=$('#apply [name=file]')
  input.value=''
  await checkProof(input)
  break
 }
 case 'preview':case 'match':case 'save-assessment':{
  let form=$('#apply')
  if(form.reportValidity()){
   const route=key==='match'?'matches':key==='save-assessment'?'assessments/'+(state.me.kind==='Business'?'business':'borrower'):'preview'
   const data=await readForm(form)
   delete data.attachment
   let r=await api(route,data)
   $('#preview').innerHTML=key==='match'?matchView(r):riskView(r.assessment||r,false)
   $('#preview').scrollIntoView({block:'center'})
  }break
 }
 case 'offer':case 'decline':
  popup(key==='offer'?'Propose an offer':'Decline request',`<form id="${key}">${key==='offer'?field('Annual interest (%)','rate',9.5,'number','min=".01" max="36" step=".01"')+field('Terms','terms','Monthly instalments, no fees'):''}
  ${field('Decision reason','reason','','text','maxlength="180"')}<button class="primary full">${key==='offer'?'Approve & send offer':'Confirm decline'}</button></form>`);break
 case 'confirm':{
  let offer=current().offers.find(o=>o.id===+value)
  popup(id==='disburse'?'Simulate disbursement?':id==='accept'?'Accept this offer?':'Reject this offer?',
  `<form id="${id}">${offer?`<input type="hidden" name="offer" value="${offer.id}"><p>${esc(offer.name)} · ${offer.rate/100}% · ${money(offer.total)} total.</p>`:''}
  <p>${id==='accept'?'All competing offers will close.':id==='disburse'?'Record a simulated transfer of '+money(current().amount)+' and issue an agreement.':'You cannot reopen this offer.'}</p><button class="primary full">Confirm ${id==='disburse'?'transfer':id==='accept'?'acceptance':'rejection'}</button></form>`);break
 }
 case 'repay':{
  let s=current().schedule
  popup('Simulate repayment',`<form id="repay"><p>Outstanding · ${money(s.outstanding)}</p>${field('Amount (₹)','amount',s.due,'number','min="1" max="'+s.outstanding+'"')}<button class="primary full">Confirm repayment</button></form>`);break
 }
 case 'invalid':
  if(current().actingRole==='lender'&&current().state==='Accepted')break
  await contractAction(current().actingRole==='borrower'?'repay':'disburse',current().actingRole==='borrower'?{amount:current().total+1}:{testOnly:true});break
 case 'manage':case 'product':{
  let res=await api('admin',{[key==='manage'?'id':'category']:id,status:value})
  await refresh();toast(res.message);break
 }
 case 'verify':case 'tamper':{
  let v=await api('verify',{tamper:key==='tamper'})
  popup(v.ok?'Integrity verified':key==='tamper'?'Tampering detected':'Integrity failure',`<p>${v.ok?v.height+' signed blocks checked. All '+v.loans+' loan records match.':esc(v.reason)+(v.height?' at block '+v.height:'')}</p><code>${v.head||''}</code>${key==='tamper'?'<p>One event was edited in a temporary copy. The stored ledger is unchanged.</p>':''}`);break
 }
 case 'doc':{
  let d=await api('documents/'+id,{})
  if(d.proof){
   popup('Demo QR proof verified',`<p>${icon('shield',17)} Issuer signature, borrower and file integrity checked.</p>${facts([['Issuer',d.proof.issuer],['Reference',d.proof.reference]])}<small>File SHA-256</small><code>${esc(d.proof.sha256)}</code><small>Storage CID</small><code>${esc(d.cid)}</code>${button('Download PDF','download')}`,true)
   modal.querySelector('[data-a=download]').onclick=()=>downloadProof(d.pdf,'proof-'+id)
   break
  }
  popup('Stored document',`<p>${icon('check',17)} Storage integrity checked · Storage nodes ${d.replicas.join(', ')} of 3</p><small>This check does not verify the original issuer.</small><code>${d.cid}</code><pre>${esc(d.text)}</pre>${button('Download text','download')}`,true)
  modal.querySelector('[data-a=download]').onclick=()=>download('lendwell-'+id+'.txt',d.text);break
 }
 }
}
async function run(fn){
 if(working)return
 working=true
 let err=$('#error');if(err)err.textContent=''
 try{await fn()}catch(e){
  if(e.reverted){modal.close();await refresh();popup('Contract reverted',`<p>${esc(e.message)}</p><p>No transfer occurred. The failed execution is recorded in the loan timeline.</p>`)}
  else if(e.status===401&&state){modal.close();home();login();toast(e.message)}
  else if(modal.open){$('#error').textContent=e.message;modal.scrollTop=0}
  else toast(e.message)
 }finally{working=false}
}
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-a]')
 if(el){e.preventDefault();run(()=>action(el.dataset.a))}
 if(e.target.closest('header nav a'))$('header nav').classList.remove('open')
})
document.addEventListener('submit',e=>{e.preventDefault();run(()=>submit(e.target))})
document.addEventListener('input',e=>{
 let el=e.target
 if(el.type==='range')calc()
 if(el.closest('#apply'))$('#preview').innerHTML=''
 if(el.id==='query'||el.name==='filter'){
  let q=$('#query').value.toLowerCase(),s=$('[name=filter]').value
  $('#results').innerHTML=loanList(state.loans.filter(l=>(!s||s===l.state)&&('#'+l.id+' '+l.applicant.name+' '+l.category).toLowerCase().includes(q)))
 }
})
document.addEventListener('change',e=>{
 const {name,value}=e.target
 if(name==='planType')action('kind:'+value)
 if(name==='events')$('#events').innerHTML=timeline(state.blocks.filter(b=>value==='all'||(value==='failures'?b.event==='Contract reverted':/Contract|accepted|rejected|offered|declined|Disbursed|Repay|Repaid/.test(b.event))))
})
refresh().catch(e=>{home();if(e.status!==401)toast(e.message)})
