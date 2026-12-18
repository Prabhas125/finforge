// A deterministic landscape composed at two device-independent print scales.
function landscape(canvas) {
 const ctx=canvas.getContext('2d'),W=900,H=560
 canvas.width=W*2;canvas.height=H*2;ctx.scale(2,2)
 let seed=1957
 function r(){seed=seed*16807%2147483647;return seed/2147483647}
 function line(pts,c,w=1,fill=false){
  ctx.beginPath();for(let [x,y] of pts)ctx.lineTo(x,y)
  if(fill){ctx.fillStyle=c;ctx.fill()}else{ctx.strokeStyle=c;ctx.lineWidth=w;ctx.stroke()}
 }
 function poly(p,c){line(p,c,1,true)}
 function rect(x,y,w,h,c){ctx.fillStyle=c;ctx.fillRect(x,y,w,h)}
 function oval(x,y,a,b,c,angle=0){ctx.beginPath();ctx.ellipse(x,y,a,b,angle,0,Math.PI*2);ctx.fillStyle=c;ctx.fill()}
 function curve(x,y,cx,cy,X,Y,c,w){ctx.beginPath();ctx.moveTo(x,y);ctx.quadraticCurveTo(cx,cy,X,Y);ctx.strokeStyle=c;ctx.lineWidth=w;ctx.stroke()}
 const ink='#173e34',forest='#265344',leaf='#57775b',sage='#94a682',paper='#fcf8ee',gold='#cf8545'
 let sky=ctx.createLinearGradient(0,0,0,420)
 sky.addColorStop(0,paper);sky.addColorStop(1,'#f8eacb');rect(0,0,W,H,sky)
 oval(547,182,89,89,'#edb464')
 for(let y=96;y<270;y+=3){
  let a=Math.sqrt(89**2-(182-y)**2)
  line([[547-a,y],[547+a,y]],'#ffedb832',1.5)
 }
 for(let [x,y,w] of [[315,155,139],[583,137,155],[356,185,80],[635,93,75],[135,208,154],[710,176,134]]){
  for(let i=0;i<14;i++)oval(x+r()*w,y-r()*7,8+r()*35,1+r()*2,'#fffbeeae')
 }
 function ridge(points,color,jitter,hatch,trees=0,base=580){
  let p=[],j=1,z=0
  for(let x=0;x<=W;x++){
   if(x>points[j][0])j++
   let [a,b]=points[j-1],[c,d]=points[j]
   z=.87*z+(r()-.5)*jitter
   let y=b+(d-b)*(x-a)/(c-a)+z
   p.push([x,y])
   if(trees && r()<.54){
    let h=trees*(.15+r())
    poly([[x-3,y+4],[x,y-h],[x+3,y+4]],color)
   }
  }
  poly([...p,[900,base],[0,base]],color)
  if(hatch)for(let i=0;i<3400;i++){
   let x=Math.floor(r()*899),y=p[x][1]+r()**1.6*92
   if(y<base)line([[x,y],[x-3-r()*8,y+3+r()*6]],hatch,.62)
  }
 }
 ridge([[0,322],[202,222],[255,240],[389,170],[412,166],[506,217],[647,179],[765,201],[900,108]],'#e3dcc0',2,'#cbbb914c')
 ridge([[0,275],[179,286],[315,228],[366,246],[475,193],[520,217],[587,243],[746,151],[820,174],[900,130]],'#c4c9aa',2,'#8a95723d')
 ridge([[0,283],[154,251],[247,267],[325,247],[471,293],[564,246],[596,251],[699,208],[823,186],[900,238]],'#9faf93',2,'#ffffde45',4)
 ridge([[0,350],[158,262],[230,276],[352,314],[510,313],[641,265],[768,245],[900,220]],'#7d987e',1.5,'#20433236',9)
 for(let [x,y,s] of [[342,107,1.05],[399,137,.8],[317,135,.62],[679,70,.65],[705,53,.85]]){
  curve(x-12*s,y-5*s,x-3*s,y-5*s,x,y,ink,1.6*s)
  curve(x,y,x+2*s,y-8*s,x+11*s,y-9*s,ink,1.6*s)
 }
 // Water and its horizontal engraved reflection.
 let water=ctx.createLinearGradient(0,342,0,560)
 water.addColorStop(0,'#e9ead3');water.addColorStop(1,'#72a193')
 rect(0,342,900,218,water)
 for(let i=0;i<2500;i++){
  let x=r()*900,y=342+r()*219
  rect(x,y,3+r()*(y-280)*.19,r()*1.45,Math.abs(x-540)<r()*136?'#fff2c6b5':r()<.52?'#42796766':'#fffbe896')
 }
 function pine(x,y,h,dark=ink,light=leaf){
  rect(x-h*.014,y-h,h*.028,h,dark)
  for(let i=0;i<90;i++){
   let t=.03+r()*.9,a=h*(.035+.155*t)*r(),b=y-h+t*h
   poly([[x-a,b+h*.07],[x,b-h*.105],[x+a,b+h*.07],[x,b+h*.03]],dark)
   line([[x-a,b+h*.07],[x,b-h*.06]],light,.6)
  }
 }
 function cypress(x,y,h,c){
  rect(x-1,y-h,2,h,ink)
  for(let i=0;i<220;i++){
   let t=r()*.94,a=Math.sin(t*3.15)**.78*h*.081
   oval(x+(r()-.5)*a,y-h+t*h,.8+a*.7,2+h*.035,c)
  }
  for(let i=0;i<110;i++){
   let t=r()*.92
   line([[x-r()*h*.07,y-h+t*h],[x,y-h+t*h-6]],'#f8edaa3b',.75)
  }
 }
 function house(x,y,s){
  ctx.save();ctx.translate(x,y);ctx.scale(s,s)
  rect(0,-39,77,39,'#fff2ce');rect(48,-39,29,39,'#d9c59b')
  poly([[-6,-38],[12,-61],[66,-61],[84,-38]],'#aa5934')
  rect(54,-68,8,17,'#ac653c')
  poly([[0,-38],[22,-60],[47,-38]],'#fff4cd')
  line([[-5,-37],[22,-62],[49,-37]],ink,2.7)
  for(let a of [6,30,54,66])rect(a,-30,6,10,forest)
  rect(17,-19,9,19,forest);rect(52,-14,8,9,forest)
  for(let i=0;i<20;i++)line([[28+i*1.9,-59],[44+i*1.9,-40]],'#643b2c66',1)
  ctx.restore()
 }
 for(let i=0;i<50;i++)pine(610+r()*290,320,30+r()*86,leaf,sage)
 house(680,268,1);house(757,270,.73)
 for(let [x,h] of [[644,74],[659,90],[773,86],[808,110],[595,47],[611,66]])cypress(x,280,h,forest)
 // The masonry viaduct has open archways, individual voussoirs and cutwaters.
 const masonry='#d7c499'
 ctx.save()
 ctx.beginPath();ctx.rect(176,294,665,110)
 for(let i=0;i<5;i++){
  let x=247+i*128
  ctx.moveTo(x-51,408);ctx.lineTo(x-51,361);ctx.arc(x,361,51,Math.PI,2*Math.PI);ctx.lineTo(x+51,408)
 }
 ctx.clip('evenodd')
 rect(175,294,668,111,masonry)
 for(let y=297;y<410;y+=5)for(let x=165;x<840;x+=12){
  rect(x+(y%2)*6,y,11,4.3,r()<.45?'#9a885e4f':'#fff1c04f')
 }
 for(let i=0;i<5;i++){
  let x=247+i*128
  for(let j=0;j<27;j++){
   let t=Math.PI+j*Math.PI/27
   line([[x+Math.cos(t)*51,361+Math.sin(t)*51],[x+Math.cos(t)*61,361+Math.sin(t)*61]],'#7a684d',1.3)
  }
  ctx.beginPath();ctx.arc(x,361,52,Math.PI,2*Math.PI);ctx.strokeStyle='#675e46';ctx.lineWidth=4;ctx.stroke()
  rect(x-61,360,10,46,'#7e7757')
 }
 ctx.restore()
 for(let i=0;i<5;i++){
  let x=247+i*128
  ctx.beginPath();ctx.arc(x+5,361,50,Math.PI,Math.PI*1.64);ctx.strokeStyle='#505740';ctx.lineWidth=9;ctx.stroke()
  rect(x-51,360,11,44,'#505740')
  rect(x-80,398,36,7,'#938564')
  for(let k=0;k<65;k++)rect(x-84+r()*37,405+r()*55,r()*22,1,'#48645077')
 }
 rect(173,292,658,6,'#776e53');rect(173,290,658,4,'#e1d5af')
 for(let x=179;x<800;x+=11)rect(x,281,2,10,'#605f47')
 rect(175,280,635,2.5,'#67604b')
 function bankSide(p,c,hatch){
  ctx.save();poly(p,c);ctx.clip()
  for(let i=0;i<6200;i++){
   let x=r()*900,y=230+r()*335
   line([[x,y],[x+10,y-4-r()*4]],hatch,r()*1.45)
  }ctx.restore()
 }
 bankSide([[551,288],[619,270],[706,262],[900,213],[910,551],[794,474],[682,430],[582,416],[622,372]],'#87925b','#d9daa279')
 bankSide([[650,365],[745,304],[900,285],[900,575],[767,533],[694,459],[578,429]],forest,'#acc28857')
 bankSide([[0,265],[140,282],[207,314],[265,365],[340,415],[428,455],[368,498],[0,540]],'#789065','#e7db9a70')
 for(let i=0;i<21;i++){let x=75+r()*182;pine(x,322+(x-75)*.31,r()*88+32,forest,'#90a56f')}
 for(let [x,h] of [[782,150],[830,220],[861,195],[898,267],[729,112]])pine(x,382,h,ink,'#527859')
 function bush(x,y,w,h,c,l){
  oval(x,y,w,h,c)
  for(let i=0;i<w*6;i++){
   let t=r()*6.28,d=.55+r()*.58
   oval(x+Math.cos(t)*w*d,y+Math.sin(t)*h*d,1+r()*4,1+r()*2,r()<.3?l:c,r()*2)
  }
 }
 for(let i=0;i<38;i++){
  let x=110+r()*280
  bush(x,357+(x-100)*.35,14+r()*25,12+r()*19,i%2?leaf:forest,'#b4bb7966')
 }
 for(let i=0;i<44;i++){
  let x=610+r()*290
  bush(x,444-(x-610)*.24,18+r()*35,10+r()*24,i%2?ink:forest,'#b6bd7777')
 }
 bankSide([[0,335],[139,385],[279,455],[410,480],[525,560],[0,560]],'#305542','#bfbc8066')
 bankSide([[580,562],[728,507],[831,398],[908,396],[908,562]],ink,'#8c9d6555')
 for(let i=0;i<680;i++){
  let x=r()*920,y=475+r()*114
  if(x>400+(y-475)*1.45 && x<825-(y-475)*2.6)continue
  let h=5+r()*43,f=(r()-.5)*32
  curve(x,y,x+f*.34,y-h*.75,x+f,y-h,i%2?ink:'#818e56',1)
  for(let j=1;j<4;j++)oval(x+f*j/4,y-h*j/4,2,h*.16,i%4?leaf:'#c89b52',j%2?.9:-.9)
 }
 // Grain and soft paper edge blend the drawing into the surrounding page.
 let pixels=ctx.getImageData(0,0,1800,1120)
 for(let i=0;i<pixels.data.length;i+=4){
  let noise=(r()-.5)*27
  for(let j=0;j<3;j++)pixels.data[i+j]+=noise
 }
 ctx.putImageData(pixels,0,0)
 let fade=ctx.createLinearGradient(0,0,305,0)
 fade.addColorStop(0,paper);fade.addColorStop(.44,'#fcf8eef5');fade.addColorStop(.8,'#fcf8ee40');fade.addColorStop(1,'#fcf8ee00')
 rect(0,0,315,H,fade)
}
