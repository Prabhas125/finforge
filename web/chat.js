(() => {
 let currentUser, generation=0, waiting=false
 const host=document.createElement('section')
 host.className='lending-chat'
 host.innerHTML='<button type="button" class="primary chat-launch" aria-label="Open customer support chat" aria-controls="customer-chat" aria-expanded="false" title="Customer support"><svg aria-hidden="true" viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.7-3.4A8.5 8.5 0 1 1 21 11.5Z"/><path d="M8 10h8m-8 4h5"/></svg></button>'+
 '<section id="customer-chat" class="chat-panel" aria-label="Smart Lending AI Assistant" hidden>'+
 '<header><div><strong>Smart Lending AI Assistant</strong><small>Gemini AI</small></div>'+
 '<button type="button" class="plain chat-clear">Clear</button><button type="button" class="plain chat-close" aria-label="Close">×</button></header>'+
 '<div class="chat-log" role="log" aria-live="polite"></div><div class="chat-suggestions"></div>'+
 '<form class="chat-form"><label class="chat-label">Question<input name="message" required maxlength="1400" autocomplete="off" placeholder="Ask about the demo lending platform"></label><button class="primary">Send</button></form>'+
 '</section>'
 document.body.append(host)
 const find=selector=>host.querySelector(selector)
 const panel=find('.chat-panel'), log=find('.chat-log'), form=find('form'), input=form.elements.message
 const launch=find('.chat-launch')
 function line(text,css){
  const node=document.createElement('div')
  node.className='chat-message '+css
  // Render a small Markdown subset with DOM nodes. No provider HTML or links execute.
  for(const entry of text.split('\n')){
   const paragraph=document.createElement('div')
   if(/^[-*] /.test(entry)){
    paragraph.className='chat-bullet'
    paragraph.append('• ')
   }
   const plain=entry.replace(/^#{1,6} |^[-*] /,'')
   const fragments=plain.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
   for(const fragment of fragments){
    if(fragment.startsWith('**')&&fragment.endsWith('**')){
     const strong=document.createElement('strong');strong.textContent=fragment.slice(2,-2);paragraph.append(strong)
    }else if(fragment.startsWith('`')&&fragment.endsWith('`')){
     const code=document.createElement('code');code.textContent=fragment.slice(1,-1);paragraph.append(code)
    }else paragraph.append(fragment)
   }
   node.append(paragraph)
  }
  log.append(node);log.scrollTop=log.scrollHeight
  return node
 }
 function reset(){
  generation++;waiting=false
  form.querySelector('button').disabled=false
  log.replaceChildren()
  line('Need help with registration, an OTP, or an error? Tell us what happened. Keep passwords, OTPs and private information out of the chat.','assistant')
 }
 function openPanel(open){
  panel.hidden=!open
  launch.setAttribute('aria-expanded',String(open))
  launch.setAttribute('aria-label',open?'Close customer support chat':'Open customer support chat')
 }
 launch.addEventListener('click',()=>{openPanel(panel.hidden);if(!panel.hidden)input.focus()})
 find('.chat-close').addEventListener('click',()=>{openPanel(false);launch.focus()})
 find('.chat-clear').addEventListener('click',async()=>{
  try{await api(currentUser?'chatbot/clear':'chatbot/support/clear',{});reset()}catch(e){line(e.message,'error')}
 })
 form.addEventListener('submit',async event=>{
  event.preventDefault()
  event.stopPropagation()
  const message=input.value.trim()
  if(!message||waiting)return
  const requestGeneration=generation
  waiting=true
  form.querySelector('button').disabled=true
  input.value=''
  line(message,'user')
  const loading=line('Gemini is preparing a reply…','assistant')
  try{
   const result=await api(currentUser?'chatbot/message':'chatbot/support',{message})
   if(requestGeneration!==generation)return
   loading.remove()
   line(result.reply,'assistant')
   for(const m of result.matches||[]){
    line(`${m.rank}. ${m.name} (${m.type}) · Match ${m.score}/1000 · ${m.risk} risk · ${m.annual_rate}% for ${m.months} months`,'assistant')
   }
   if(result.emi){
    const e=result.emi
    const rupees=n=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(n)
    line(`**Illustrative calculation**\n- Principal: ${rupees(e.principal)}\n- Annual interest: ${e.annual_rate_pct}%\n- Tenure: ${e.months} months\n- Monthly EMI: ${rupees(e.monthly_emi)}\n- Total repayment: ${rupees(e.total)}\n- Total interest: ${rupees(e.interest)}`,'assistant')
   }
  }catch(e){
   if(requestGeneration===generation){loading.remove();line(e.message,'error')}
  }finally{
   if(requestGeneration===generation){
    waiting=false;form.querySelector('button').disabled=false
    if(!panel.hidden)input.focus()
   }
  }
 })
 window.lendingChat={sync(user){
  if((user?.id??null)===currentUser)return
  currentUser=user?.id??null
  openPanel(false)
  reset()
  const guidance=!user?['I need help registering.','My OTP did not arrive.','I cannot sign in.']:
   user.kind==='Business'?['How does B2B lending work?','Explain my business risk assessment.','Find suitable business lenders.']:
   user.role==='admin'?['How do I verify the ledger?','Explain our user roles.']:
   ['How do I apply for a loan?','How does my credit score work?','Find suitable lenders.']
  if(user?.canLend)guidance.push('Explain my lender trust score.','What is my available lending amount?')
  if(user)guidance.push('Calculate EMI if I borrow ₹100000 at 12% for 12 months.')
  const suggestions=find('.chat-suggestions')
  suggestions.replaceChildren(...guidance.map(q=>{
   const b=document.createElement('button');b.type='button';b.className='outline';b.textContent=q
   b.onclick=()=>{input.value=q;input.focus()};return b
  }))
 }}
 // A modal makes the rest of the page inert. Attach the same assistant to its
 // content while it is open so support remains usable during registration and OTP.
 const dialog=document.querySelector('#modal')
 if(dialog){
  new MutationObserver(()=>{
   const container=dialog.open?dialog:document.body
   if(host.parentElement!==container)container.append(host)
  }).observe(dialog,{attributes:true,attributeFilter:['open'],childList:true})
 }
 window.lendingChat.sync(typeof state!=='undefined'?state?.me:null)
})()
