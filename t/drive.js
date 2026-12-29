// Plays the game: opens a page that reports where it was clicked.
const net=require('net'),fs=require('fs'),cp=require('child_process')
const [,,exe,scale,w,h,...flags]=process.argv
const W=+w,H=+h
const html=Buffer.from(`<body style="margin:0"><script>
const say=(n,d)=>fetch('https://t/'+n,{method:'POST',body:JSON.stringify(d)})
say('size',[innerWidth,innerHeight,devicePixelRatio])
addEventListener('resize',()=>say('size',[innerWidth,innerHeight,devicePixelRatio]))
addEventListener('mousedown',e=>say('down',[e.clientX,e.clientY]))</script>`)
const part=require('os').tmpdir()+'/part'+process.pid; fs.writeFileSync(part,Buffer.concat([Buffer.from(JSON.stringify([['i.html',html.length]])+'\n'),html]))
let child
const srv=net.createServer(s=>{const o=x=>s.write(JSON.stringify(x)+'\n');let b=Buffer.alloc(0),tok=false
 s.on('error',()=>{})
 s.on('data',d=>{b=Buffer.concat([b,d]);if(!tok){if(b.length<3)return;b=b.subarray(3);tok=true;o({open:{resource:'t',page:'i.html',parts:[part]}});o({focus:'t'})
   const click=(x,y)=>{o({mouse:{type:'move',x,y}});o({mouse:{type:'down',x,y,button:'left'}});o({mouse:{type:'up',x,y,button:'left'}})}
   setTimeout(()=>{click(W-100,H-100);click(100,100)},2500)
   setTimeout(()=>{o({size:{width:W+300,height:H+100}})},3500)
   setTimeout(()=>{click(W+200,H)},5000)
   setTimeout(()=>{child.kill();process.exit()},6500)}
  for(;;){if(b.length<5)return
   if(b[0]===2){const n=b.readUInt32LE(1);if(b.length<5+n)return;const j=JSON.parse(b.subarray(5,5+n));if(j.call){console.log(j.call.name,j.call.body);o({reply:{id:j.call.id,json:'1'}})}else console.log(JSON.stringify(j).slice(0,200));b=b.subarray(5+n)}
   else{if(b.length<25)return;const q=[0,1,2,3,4,5].map(i=>b.readUInt32LE(1+i*4));const n=25+q[4]*q[5]*4;if(b.length<n)return;if(srv.l!==q[0]+'x'+q[1])console.log('picture',srv.l=q[0]+'x'+q[1]);b=b.subarray(n);o({shown:true})}}})})
srv.listen(0,'127.0.0.1',()=>{child=cp.spawn(exe,['--no-sandbox',...flags,__dirname],{env:{...process.env,SARE_SCREEN_PORT:srv.address().port,SARE_SCREEN_TOKEN:'abc',SARE_WEB_VIEW:JSON.stringify({width:W,height:H,scale:+scale,fps:30})},stdio:'ignore'})})
console.log('window',W,H,'scale',scale,flags.join(' '))
