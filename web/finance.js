const businessFields=['turnover','revenue','operating_expenses','liabilities','equity','cash_flow','years']
const lenderFields={
 min_amount:10000,max_amount:2000000,preferred_bps:1200,min_months:3,max_months:120
}
const bankLabels={emi:'Existing monthly EMI (₹)',on_time:'On-time months (last 12)',missed:'Missed months (last 12)',
 preferred_bps:'Preferred interest in basis points (1200 = 12%)',cash_flow:'Monthly cash flow (₹)',
 stability:'Self-reported demo stability (0–100)',capital:'Simulated revolving capital (₹)'}
function numberFields(defaults,existing={}){
 return Object.entries(defaults).map(([key,value])=>field(bankLabels[key]||key.replaceAll('_',' '),
  key,existing[key]??value,'number','step="1"')).join('')
}
function financialRegistration(kind){
 const business=kind==='Business'
 popup(business?'Register a business or bank':'Create an account',`<p>Verify an email address you control to create your account. A synthetic financial profile will be assigned automatically. Use fictional details and a unique demo password; never enter real banking or identity information.</p>
 ${button(business?'Register an individual instead':'Register a business or bank instead','financial-register:'+(business?'Individual':'Business'),'outline')}
 <form id="register-financial" data-kind="${kind}"><div class="two">
 ${field('User ID','id','','text','pattern="[a-z][a-z0-9_]{3,23}" maxlength="24"')}
 ${field(business?'Company name':'Full name','name')}
 ${field('Email address','email','','email','maxlength="254" autocomplete="email"')}
 ${field('Fictional phone number','phone','','tel','placeholder="DEMO-555-1234" maxlength="16"')}
 <label>${business?'Demo company ID (optional)':'Demo identity ID (optional)'}<input name="identity" autocomplete="off" placeholder="${business?'ORG-DEMO-2002':'ID-DEMO-1002'} or leave blank"><small>Use ${business?'ORG-DEMO-':'ID-DEMO-'} for identity; ACCT-DEMO- is a bank reference.</small></label>
 ${field('Demo password','password','','password','minlength="10" maxlength="100" autocomplete="new-password"')}
 ${select('Roles','role',opt('borrower','Borrower')+opt('lender','Lender')+opt('both','Borrower and lender'))}
 ${business?field('Business type','business_type','Demo trading')+select('Lender type','lender_type',opt('Business')+opt('Bank')):''}
 </div><details><summary>Use an existing unlinked demo bank reference (optional)</summary><label class="row"><span>Link an existing synthetic account instead of generating one</span><input type="checkbox" name="use_existing_account" autocomplete="off" style="width:auto"></label><fieldset id="demo-account-fields" disabled style="border:0;padding:0;margin:0;min-width:0"><div class="two"><label>Demo account number<input name="account_number" autocomplete="off" placeholder="ACCT-DEMO-${business?'2001':'1001'}" pattern="ACCT-DEMO-[A-Z0-9\\-]{2,24}" required></label><label>Assigned bank ID<input name="bank_id" autocomplete="off" readonly placeholder="Assigned automatically"></label></div></fieldset><p id="bank-lookup-status" role="status"></p></details>
 <small>Email is used for verification codes and private-message notification alerts. Lenders and banks require administrator approval.</small>
 <button class="primary">Send registration code</button></form>`,true)
 const form=$('#register-financial'), account=form.elements.account_number, assigned=form.elements.bank_id
 const status=$('#bank-lookup-status')
 const choice=form.elements.use_existing_account, accountFields=$('#demo-account-fields')
 // Disabled fields are excluded from FormData, even if browser autofill inserts
 // values into the collapsed optional section.
 choice.checked=false
 choice.addEventListener('change',()=>{accountFields.disabled=!choice.checked;if(!choice.checked){account.value='';assigned.value='';status.textContent=''}})
 if(business)form.elements.lender_type.addEventListener('change',()=>{
  if(form.elements.lender_type.value==='Bank')form.elements.role.value='lender'
 })
 account.addEventListener('input',()=>{assigned.value='';status.textContent=''})
 account.addEventListener('change',async()=>{
  account.value=account.value.trim().toUpperCase()
  const number=account.value
  if(!choice.checked||!number||!account.validity.valid)return
  try{
   const row=await api('bank-id?account_number='+encodeURIComponent(number))
   if(account.value===number){assigned.value=row.bank_id;status.textContent='Bank ID assigned.'}
  }catch(e){if(account.value===number)status.textContent=e.message}
 })
}
function numeric(payload,fields){
 for(const key of Object.keys(fields))if(key in payload)payload[key]=Number(payload[key])
 return payload
}
async function financePanel(){
 const info=await api('finance/profile')
 const bank=info.bank
 const factsToShow=bank?Object.entries(bank).filter(([key])=>key!=='kind'&&(info.kind==='Business'||!businessFields.includes(key))):[]
 popup(info.kind==='Business'?'Business financial workspace':'Financial workspace',`
 <p>Read-only synthetic data from the linked bank account.</p>
 ${bank?facts(factsToShow.map(([key,value])=>[bankLabels[key]||key.replaceAll('_',' '),value])):empty('No linked bank account.')}
 ${info.canLend?`<h3>${esc(info.lenderType)} lender assessment</h3>${assessmentView(info.lenderAssessment)}
 <h3>Lending preferences</h3>
 <form id="finance-lender"><div class="two">${numberFields(lenderFields,info.lender||{})}</div>
 <button class="primary">Save lending profile</button> ${button('Assess lender risk','assess-lender','outline')}</form>`:''}
 ${info.canBorrow?button('Assess borrower risk','assess-borrower','outline'):''}
 <h3>Assessment history</h3>${info.history.map(row=>`<details><summary>${esc(row.kind)} · ${esc(row.report.risk)} · ${esc(date(row.created))}</summary>${assessmentView(row.report)}</details>`).join('')||empty('No saved assessments yet.')}`,true)
}
function assessmentView(r){
 const pairs=[['Risk',r.risk],['Score',r.overall_risk_score===undefined?r.score+' / 1000':r.overall_risk_score+' / 1000 (risk)']]
 for(const [label,key] of [['Recommended loan maximum','recommended_maximum'],['Monthly repayment capacity','repayment_capacity'],
                          ['Available lending capital','available'],['Simulated monthly EMI','emi']]){
  if(r[key]!==undefined)pairs.push([label,money(r[key])])
 }
 if(r.suitability)pairs.push(['Suitability',r.suitability])
 if(r.financial_stability)pairs.push(['Financial stability',r.financial_stability])
 for(const [label,key] of [['Repayment probability','repayment_probability'],['Default probability','default_probability'],
                          ['Reliability probability','reliability_probability']]){
  if(r[key]!==undefined)pairs.push([label,(r[key]*100).toFixed(1)+'%'])
 }
 return facts(pairs)+`<p>${esc(r.explanation)}</p>`+facts(r.factors.map(f=>[f.name,f.effect+' pts']))
}
function matchView(result){
 return `<h3>Recommended lenders</h3>${result.matches.map(m=>`<details><summary>${esc(m.name)} · ${esc(m.type)} · Match ${m.score}/1000</summary>
 ${facts([['Proposed rate',(m.bps/100).toFixed(2)+'%'],['Tenure',m.months+' months'],
          ['Lender trust',m.assessment.lender.trust_score],['Lender risk',m.assessment.lender.risk],
          ['Available lending capital',money(m.assessment.lender.available)]])}${assessmentView(m.assessment)}</details>`).join('')||empty('No eligible lender has enough capital for this request.')}`
}
