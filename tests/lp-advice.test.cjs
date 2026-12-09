const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm');
const source=fs.readFileSync('web/app.js','utf8'),start=source.indexOf('function createLpAdvice()'),end=source.indexOf("if(typeof window!=='undefined')",start),context={};vm.createContext(context);vm.runInContext(source.slice(start,end),context);
test('minute totals preserve raw LP corrections and old receiver lane adjustment',()=>{
 const a=context.createLpAdvice(),live={running:true,file:'a',work:{id:'1'},tolerance:2,gnss:{fix_age:0,fix:{ref1:100,ref2:200}},rns:{sample_received:1,lp_age:0,lp1:113.8,lp2:199.5},rns2:{sample_received:1,lp_age:0,lp1:99.5,lp2:200.2}};
 let r=a.update(live,{},1000);assert(Math.abs(r.rns.lp1+13.8)<1e-8);assert(Math.abs(r.rns.normalized1+1)<1e-8);assert(r.rns.lane);assert.equal(r.rns2.lp1,.5);
 r=a.update(live,{},2000);assert.equal(r.rns.count,1);
 live.rns.sample_received=2;live.rns.lp1=112.8;r=a.update(live,{},3000);assert.equal(r.rns.count,2);assert(Math.abs(r.rns.lp1+13.3)<1e-8);
 live.gnss.fix=null;r=a.update(live,{},64000);assert.equal(r.rns.count,0);assert.equal(r.rns.fresh,false);
});
test('reject stale observations and reset when input context changes',()=>{const a=context.createLpAdvice(),live={running:true,work:{id:1},gnss:{fix_age:0,fix:{ref1:10,ref2:20}},rns:{lp_age:5,sample_received:1,lp1:10,lp2:20}};assert.equal(a.update(live,{},0).rns.count,0);live.rns.lp_age=0;assert.equal(a.update(live,{},1000).rns.count,1);live.running=false;assert.equal(a.update(live,{},2000).rns.count,0);});

test('new receiver lane slips are normalized per sample while full input correction is preserved',()=>{
 const a=context.createLpAdvice(),live={running:true,file:'a',gnss:{fix_age:0,fix:{ref1:100,ref2:200}},rns2:{sample_received:1,lp_age:0,lp1:113.3,lp2:199.8}};
 let r=a.update(live,{},1000).rns2;assert(r.lane);assert(Math.abs(r.normalized1+.5)<1e-8);assert(Math.abs(r.lp1+13.3)<1e-8);assert(Math.abs(r.lp2-.2)<1e-8);
 live.rns2.sample_received=2;live.rns2.lp1=100.5;r=a.update(live,{},2000).rns2;assert(Math.abs(r.normalized1+.5)<1e-8);assert(Math.abs(r.lp1+6.9)<1e-8);
 live.rns2.sample_received=3;r=a.update(live,{},62000).rns2;assert.equal(r.count,1);assert.equal(r.lane,false);assert.equal(r.lp1,-.5);
});
