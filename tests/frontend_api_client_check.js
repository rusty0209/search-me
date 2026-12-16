const fs=require('fs');
function load(host,cfg){
  const els=new Proxy({}, {get:()=>()=>[]});
  global.window={SEARCH_ME_CONFIG:cfg};
  global.location={hostname:host,protocol:'https:',href:'https://'+host+'/search-me/ask.html'};
  const calls=[];global.fetch=(u,o)=>{calls.push([o.method,u]);return Promise.reject(new TypeError('fail'))};
  global.document={body:{dataset:{}},documentElement:{dataset:{}},querySelectorAll:()=>[],getElementById:()=>null,querySelector:()=>null,addEventListener(){},readyState:'complete'};
  global.localStorage={getItem(){},setItem(){}};
  eval(fs.readFileSync(require('path').join(__dirname,'..','frontend','assets','app.js'),'utf8'));
  return {S:window.SearchMe,calls};
}
(async()=>{
  for (const [host,cfg] of [['rusty0209.github.io',{apiBaseUrl:''}],['rusty0209.github.io',{apiBaseUrl:'https://api.example.com/'}],['rusty0209.github.io',{apiBaseUrl:'/relative'}]]){
    const {S,calls}=load(host,cfg);
    try{await S.requestJson('/api/ask',{method:'POST',body:{query:'x'}})}catch(e){console.log(host,JSON.stringify(cfg),'->',e.code,'| fetch calls:',JSON.stringify(calls))}
  }
})();
