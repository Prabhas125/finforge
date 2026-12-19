// Keep each verification tied to the actual File selected in this form.
const proofSelections=new WeakMap()
function upload(label){
 return `<section class="proof-box">
  <div class="row"><strong>${icon('shield',17)} ${esc(label)} (optional)</strong>
  ${button('Remove','clear-proof','link','hidden')}</div>
  <small id="proof-note">Use a Lendwell demo PDF only, up to 100 KB. Never upload real identity or bank records.</small>
  <input type="file" name="file" accept=".pdf,application/pdf" aria-label="${esc(label)}" aria-describedby="proof-note proof-status">
  <div id="proof-status" role="status" aria-live="polite"></div>
  <div class="proof-links">${button('Download signed PDF','sample','link')}${button('Download altered example','altered-proof','link')}</div>
 </section>`
}
function downloadProof(pdf,name){
 download('lendwell-'+name+'.pdf',Uint8Array.from(atob(pdf),c=>c.charCodeAt(0)),'application/pdf')
}
function checkedProof(form){
 const input=form.elements.file, record=proofSelections.get(input)
 if(!record?.verified || record.file!==input.files[0])throw new Error('Wait for verification or remove the unverified file.')
 return {pdf:record.pdf}
}
async function checkProof(input){
 const form=input.form, file=input.files[0], record={file}
 proofSelections.set(input,record)
 const status=form.querySelector('#proof-status'), submit=form.querySelector('button.primary')
 form.querySelector('[data-a=clear-proof]').hidden=!file
 status.textContent=file?'Checking issuer signature and QR code…':''
 status.dataset.state='pending'
 submit.disabled=!!file
 if(!file)return
 try{
  if(!file.size || file.size>100000 || !/\.pdf$/i.test(file.name))throw new Error('Select a demo PDF up to 100 KB.')
  const bytes=new Uint8Array(await file.arrayBuffer())
  let binary=''
  for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192))
  record.pdf=btoa(binary)
  if(proofSelections.get(input)!==record)return
  const result=await api('proofs/verify',{pdf:record.pdf})
  if(proofSelections.get(input)!==record)return
  if(result.verified!==true)throw new Error('Verification could not be confirmed.')
  record.verified=true
  status.dataset.state='verified'
  status.textContent='Demo QR verified · Signature and borrower match · '+result.reference
  submit.disabled=false
 }catch(error){
  if(proofSelections.get(input)!==record)return
  status.dataset.state='failed'
  status.textContent='Unverified · '+error.message+' Remove or replace this file.'
 }
}
document.addEventListener('change',event=>{
 if(event.target.matches('#apply input[name=file]'))checkProof(event.target)
})
