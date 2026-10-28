"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const source = fs.readFileSync(process.env.CELSIUS_DOCUMENT_ACTIVE_JS || path.join(__dirname,"../../core/web_api/static/app.js"),"utf8");
function section(start,end) {
  const from=source.indexOf(start), to=source.indexOf(end,from);
  assert.ok(from>=0&&to>from,`Missing source section: ${start}`);
  return source.slice(from,to);
}
function harness(result={job:{status:"cancelling"}}) {
  const seen={requests:[],toasts:[],loads:0};
  const context=vm.createContext({state:{currentUser:{role:"user",module_permissions_version:1,module_permissions:{knowledge:["read","write"]}}},
    AbortController, setTimeout:(fn,ms)=>{const timer=setTimeout(fn,ms);timer.unref();return timer;}, clearTimeout,
    api:async(url,options)=>{seen.requests.push({url,options});if(result instanceof Error)throw result;return result;},
    loadDocuments:async()=>{seen.loads++;},showToast:(...args)=>seen.toasts.push(args)});
  vm.runInContext(section("function canInterruptDocument(","function renderDocuments("),context);
  vm.runInContext(section("async function interruptDocumentProcessing(","async function deleteDocument("),context);
  context.renderDocuments=()=>{seen.renders=(seen.renders||0)+1;};
  vm.runInContext(section("async function loadDocuments(","function openDocumentsDialog("),context);
  context.loadDocuments=async()=>{seen.loads++;};
  return {context,seen};
}
const active=()=>({status:"Processando",processing:{id:"job /?",status:"processing",phase:"indexing",can_interrupt:true}});
test("accepted request is shown as pending until the current stage ends",async()=>{
  const {context,seen}=harness();
  await context.interruptDocumentProcessing(active());
  assert.equal(seen.requests[0].url,"/documents/jobs/job%20%2F%3F/cancel");
  assert.equal(seen.requests[0].options.method,"POST");
  assert.match(seen.toasts[0][0],/solicitada/);
  assert.ok(!seen.toasts[0][0].includes("Processamento interrompido."));
  assert.equal(context.documentProcessingText({status:"Processando",processing:{status:"cancelling",phase:"cancelling"}}),"Interrompendo processamento · aguardando a etapa atual");
});
test("viewer, read-only grant and commit boundary cannot offer interruption",async()=>{
  const {context,seen}=harness();
  for(const user of [{role:"viewer"},{role:"user"},{role:"user",module_permissions:{}},{role:"user",module_permissions_version:1,module_permissions:{knowledge:["read"]}},{role:"user",module_permissions_version:0,module_permissions:{knowledge:["read","write"]}}]) {
    context.state.currentUser=user;await context.interruptDocumentProcessing(active());
  }
  context.state.currentUser={role:"user"};
  const committed=active();committed.processing.can_interrupt=false;
  await context.interruptDocumentProcessing(committed);
  assert.equal(seen.requests.length,0);
});
test("a late commit conflict reloads state without claiming success",async()=>{
  const {context,seen}=harness(new Error("Gravação em andamento"));
  await context.interruptDocumentProcessing(active());
  assert.equal(seen.toasts[0][1],"error");assert.equal(seen.loads,1);
});
test("terminal cancellation confirms original preservation",async()=>{
  const {context,seen}=harness({job:{status:"cancelled"}});
  await context.interruptDocumentProcessing(active());
  assert.match(seen.toasts[0][0],/original foi preservado/);
});

test("an older phase cannot overwrite a newer stop revision",()=>{
  const {context}=harness();
  const current={id:"job",revision:3,status:"cancelling",timings:{total_ms:10}};
  const old={id:"job",revision:2,status:"processing",timings:{total_ms:9}};
  assert.equal(context.newestDocumentJob(current,old),current);
});

test("a queued fresh catalog refresh prevents an earlier snapshot from restoring rows",async()=>{
  const {context,seen}=harness();
  vm.runInContext(section("async function loadDocuments(","function openDocumentsDialog("),context);
  context.state.documentsVisible=true;
  context.state.documentItems=[];
  const responses=[];
  context.api=()=>new Promise(resolve=>responses.push(resolve));
  const older=context.loadDocuments();
  const newer=context.loadDocuments();
  assert.equal(responses.length,1);
  responses[0]({items:[{id:"document",status:"Processando",processing:{id:"job",revision:2}}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(responses.length,2);
  assert.equal(seen.renders,undefined);
  responses[1]({items:[{id:"document",status:"Interrompido",processing:{id:"job",revision:4}}]});
  await Promise.all([older,newer]);
  assert.equal(context.state.documentItems[0].status,"Interrompido");
  assert.equal(context.state.documentItems[0].processing.revision,4);
  assert.equal(seen.renders,1);
});
