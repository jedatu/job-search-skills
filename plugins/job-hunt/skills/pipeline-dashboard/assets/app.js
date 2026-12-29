// Desktop app mode. Inlined by `pipeline_dashboard.py app`; never part of the web page.
// The installed Mac app reads the vault live, runs the plugin's scripts on this computer,
// and commits and pushes each change. It holds no applicant data itself.
const SKILLS_REPO = '__SKILLS_REPO__';
const WEB_TASK = 'Rebuild web dashboard';
const CFG_KEY = 'jh-app-cfg';
const RANKS = {draft:0, ready:1, applied:2, screening:3, interviewing:4, offer:5};

function appCfg(){let c={};try{c=JSON.parse(localStorage.getItem(CFG_KEY)||'{}');}catch(e){}
  return {vault:c.vault||'~/Workspaces/job-search-data', python:(c.python==='python3'?'':c.python)||''};}  // 'python3' was the old default: treat it as unset
function sq(s){return "'"+String(s).replace(/'/g,"'\\''")+"'";}
function firstLine(t){return String(t||'').trim().split('\n')[0];}
function lastLine(t){const l=String(t||'').trim().split('\n');return l[l.length-1]||'';}
function banner(text,kind,...extra){const b=$('appmsg');b.replaceChildren(el('div',{class:'card '+(kind||'')},text,el('div',null,...extra)));b.hidden=false;}
function localDate(){const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');}

function drawIcon(){
  const c=document.createElement('canvas');c.width=c.height=256;const g=c.getContext('2d');
  g.fillStyle='#1f6f5c';g.beginPath();g.roundRect(8,8,240,240,52);g.fill();
  g.fillStyle='#ffffff';[[56,140,36,64],[110,100,36,104],[164,60,36,144]].forEach(([x,y,w,h])=>{g.beginPath();g.roundRect(x,y,w,h,8);g.fill();});
  return c.toDataURL('image/png');
}

function nextStatuses(cur){
  if (cur==='rejected'||cur==='withdrawn') return [];
  if (cur==='draft') return ['withdrawn'];
  return Object.keys(RANKS).filter(s=>s!=='ready'&&RANKS[s]>(RANKS[cur]??1)).concat(['rejected','withdrawn']);
}
function statusPicker(a){
  const opts=nextStatuses(a.status); if(!opts.length) return null;
  const s=el('select',{'data-act':'1','aria-label':'Set status for '+a.company},el('option',{value:''},'Set status'),...opts.map(o=>el('option',{value:o},o)));
  s.addEventListener('change',()=>{const to=s.value;s.value='';if(!to)return;
    banner('Mark '+a.company+', '+a.role+' as '+to+'? Status only moves forward, so this cannot be undone from the app.','warn',
      el('button',{on:{click:()=>APP.act({title:a.company+' '+to,script:'track-application/scripts/track_application.py',args:['update','--app',a.folder,'--status',to,'--date',localDate()],
        paths:['postings','applications/'+a.folder],message:'applications: '+a.folder+' '+to})}},'Mark '+to),
      el('button',{on:{click:()=>{$('appmsg').hidden=true;}}},'Cancel'));});
  return el('span',null,s,' ');
}

// The packet's wrap-up block under a to-do row: folder, files that open in their apps, links and the salary line.
// Only in the Mac app: it reads the vault on this computer, and the web page never shows the salary line.
function detailsBtn(x){
  const b=el('button',{type:'button','aria-expanded':'false'},'Details ▸');
  b.addEventListener('click',async()=>{
    const tr=b.closest('tr'), open=tr.nextElementSibling&&tr.nextElementSibling.classList.contains('det');
    if(open){tr.nextElementSibling.remove();b.textContent='Details ▸';b.setAttribute('aria-expanded','false');return;}
    b.textContent='Details ▾';b.setAttribute('aria-expanded','true');
    const td=el('td',{colspan:String(tr.children.length)},'Loading the wrap-up…');tr.after(el('tr',{class:'det'},td));
    try{td.replaceChildren(wrapView(await APP.wrapup(x.folder)));}
    catch(e){td.textContent='Could not read the wrap-up: '+(e.message||e);}
  });
  return b;
}
function wrapView(w){
  const open=(path,label)=>el('button',{type:'button',on:{click:()=>APP.openPath(path)}},label);
  const cp=t=>el('button',{type:'button',on:{click:()=>navigator.clipboard.writeText(String(t)).then(()=>toast('Copied.'),()=>toast('Copy failed.'))}},'Copy');
  const link=u=>/^https:\/\//.test(u||'')?el('a',{href:u,target:'_blank',rel:'noopener'},u):(u||'none');
  const files=f=>!f.md?'none':[f.pdf?open(f.pdf,'Open PDF'):el('span',{class:'mut'},'PDF missing '),open(f.md,'Open markdown')];
  const row=(k,...v)=>[el('dt',null,k),el('dd',null,...v.flat())];
  return el('dl',null,
    ...row('Folder',el('span',null,w.folder+' '),open(w.folder,'Show in Finder')),
    ...row('Resume',files(w.resume)),
    ...row('Cover letter',files(w.cover_letter)),
    ...row('Posting',link(w.posting)),
    ...row('LinkedIn',link(w.linkedin),' ',cp(w.linkedin)),
    ...row('Salary line',el('span',null,'"'+w.salary_line+'" '),cp(w.salary_line)),
    ...(w.salary_note?row('',el('span',{class:'mut'},w.salary_note)):[]),
    ...row('Bare number',el('span',null,w.number+' '),cp(w.number)));
}

function makeApp(desktop){
  let home=null, busy=false, rendered=false, builtDay=null;
  // Left open past midnight, the Today tab still counts the day it was built. On coming back to the window on a
  // new day, rebuild, so "sent today", to-dos and posting ages are for the new day.
  const rollover=()=>{if(!document.hidden&&rendered&&!busy&&builtDay&&localDate()!==builtDay)location.reload();};
  document.addEventListener('visibilitychange',rollover); window.addEventListener('focus',rollover);
  // Programs the app starts can read and write files inside ~/Documents but cannot use a folder there as
  // their working folder (getcwd fails, and git stops). So every command runs from the home folder, and git
  // reaches the vault through --git-dir and --work-tree. Automatic gc is off: it would start a git there.
  const sh=async(cmd,cwd)=>{const r=await desktop.childProcess.exec('/bin/zsh -lc '+sq('cd '+sq(cwd)+' && '+cmd),{cwd,timeout:180000});
    return r;};
  async function paths(){
    if(!home) home=await desktop.os.homedir();
    const c=appCfg();
    const vault=c.vault.replace(/^~(?=\/|$)/,home);
    // Blank Python setting: the app's own venv with PyYAML, made on first open, so nothing goes into system Python.
    const own=!c.python, py=own?home+'/.job-hunt-app/venv/bin/python':c.python.replace(/^~(?=\/|$)/,home);
    return {vault, skills:home+'/.job-hunt-app/job-search-skills', py, own,
      git:`git --git-dir=${sq(vault+'/.git')} --work-tree=${sq(vault)} -c gc.auto=0 -c maintenance.auto=false`};
  }
  const script=(p,rel)=>p.skills+'/plugins/job-hunt/skills/'+rel;
  function setBusy(on){for(const b of document.querySelectorAll('[data-act]'))b.disabled=on;}

  async function load(){
    if(rendered){location.reload();return;}
    if(busy) return; busy=true; setBusy(true);
    try{
      const p=await paths(), notes=[];
      $('built').textContent='Updating the scripts and pulling the vault…';
      await ensurePython(p);
      let r=await sh(`if [ -d ${sq(p.skills+'/.git')} ]; then git -C ${sq(p.skills)} pull --ff-only -q; else mkdir -p ${sq(home+'/.job-hunt-app')} && git clone -q --depth 1 ${sq(SKILLS_REPO)} ${sq(p.skills)}; fi`,home);
      if(r.code!==0){
        if(!await desktop.fs.exists(p.skills+'/plugins')) throw new Error('Could not get the job-hunt scripts from '+SKILLS_REPO+':\n'+(r.stderr||r.stdout).trim());
        notes.push('Scripts not updated: '+firstLine(r.stderr));
      }
      if(!await desktop.fs.exists(p.vault+'/profile')) throw new Error('No vault at '+p.vault+' (profile/ is missing). Set the vault folder in Settings.');
      if(/\/(Documents|Desktop|Downloads)(\/|$)/.test(p.vault)) notes.push('Your vault is under '+p.vault.match(/\/(Documents|Desktop|Downloads)/)[1]+'. macOS blocks git there for this app, so pulls and buttons will fail. Move the vault out, for example to ~/Workspaces/job-search-data, and set it in Settings.');
      r=await sh(`${p.git} fetch -q && ${p.git} merge --ff-only -q '@{u}'`,home);
      if(r.code!==0) notes.push('Vault not pulled, so this shows the copy on this Mac: '+(r.stderr||r.stdout).trim());
      const out=(await desktop.os.tmpdir())+'/job-hunt-app';
      r=await sh(`${sq(p.py)} ${sq(script(p,'pipeline-dashboard/scripts/pipeline_dashboard.py'))} build --vault ${sq(p.vault)} --out ${sq(out+'/dash.html')} --json ${sq(out+'/dash.json')} --today ${builtDay=localDate()}`,home);
      if(r.code!==0) throw new Error('The dashboard build failed:\n'+(r.stderr||r.stdout).trim());
      const D=JSON.parse(await desktop.fs.readFile(out+'/dash.json','utf8'));
      $('appmsg').hidden=true; rendered=true;
      render(D);
      $('built').textContent+=' Live from '+p.vault+' at '+new Date().toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})+'.';
      $('appsnote').textContent='Set status and Discard change the vault and push it. Research follow-up and Prep interview copy a request to paste into the Project chat.';
      const done=sessionStorage.getItem('jh-done'); if(done){sessionStorage.removeItem('jh-done');notes.unshift(done);}
      if(notes.length) banner(notes.join('\n'),done&&notes.length===1?'ok':'warn');
    }catch(e){banner(String(e.message||e),'bad',el('button',{on:{click:()=>location.reload()}},'Try again'));if(!rendered)$('built').textContent='';}
    finally{busy=false;setBusy(false);}
  }

  // The scripts need PyYAML. With no Python set, keep a venv at ~/.job-hunt-app/venv and install it there once.
  async function ensurePython(p){
    let r=await sh(`${sq(p.py)} -c 'import yaml'`,home);
    if(r.code===0) return;
    if(!p.own) throw new Error('The Python in Settings ('+p.py+') cannot import PyYAML, which the scripts need. Clear the setting to let the app use its own Python, or install PyYAML for it.\n'+(r.stderr||r.stdout).trim());
    $('built').textContent='Setting up the app\'s Python with PyYAML (one time)…';
    const venv=home+'/.job-hunt-app/venv';
    r=await sh(`mkdir -p ${sq(home+'/.job-hunt-app')} && { [ -x ${sq(venv+'/bin/python')} ] || python3 -m venv ${sq(venv)}; } && ${sq(venv+'/bin/python')} -m pip install -q --disable-pip-version-check pyyaml`,home);
    if(r.code!==0) throw new Error('Could not set up the app\'s Python at '+venv+':\n'+(r.stderr||r.stdout).trim()+'\nOr set a Python that has PyYAML in Settings.');
  }

  // Pull, run one script, commit only the paths it may touch, push. Stops rather than overwrite.
  // git merge of diverged history starts a helper git inside the vault, which cannot run here, so when the
  // push loses a race the app takes back its own commit, fast-forwards, and runs the script again once.
  async function act(spec){
    if(busy){toast('Another action is still running.');return;}
    busy=true; setBusy(true); banner(spec.title+'…','');
    try{
      const p=await paths(), V=sq(p.vault), G=p.git, scope=spec.paths.map(sq).join(' ');
      let r=await sh(`${G} status --porcelain -- ${scope}`,home);
      if(r.code!==0) throw new Error('git status failed:\n'+r.stderr.trim());
      if(r.stdout.trim()) throw new Error('Stopped before changing anything. These vault files have changes that are not committed yet, maybe from a packet session that is still working:\n'+r.stdout.trim()+'\nTry again once that work is committed.');
      let said='';
      for(let attempt=1;;attempt++){
        r=await sh(`${G} fetch -q && ${G} merge --ff-only -q '@{u}'`,home);
        if(r.code!==0) throw new Error((attempt===1?'Stopped before changing anything. ':'Nothing was pushed and your change was taken back. ')+'The vault pull failed:\n'+(r.stderr||r.stdout).trim());
        r=await sh(`${sq(p.py)} ${sq(script(p,spec.script))} ${spec.args.map(sq).join(' ')} --vault ${V}`,home);
        if(r.code!==0) throw new Error('Nothing was committed. The script refused:\n'+(r.stderr||r.stdout).trim());
        said=lastLine(String(r.stdout||'').split('\n').filter(l=>!/^dashboard: stale/.test(l)).join('\n'));
        r=await sh(`${G} add -A -- ${scope} && if ${G} diff --cached --quiet -- ${scope}; then echo nothing to commit; else ${G} commit -q -m ${sq(spec.message+' (app)')} -- ${scope}; fi`,home);
        if(r.code!==0) throw new Error('The change was made on this Mac but the commit failed:\n'+(r.stderr||r.stdout).trim());
        if(/nothing to commit/.test(r.stdout)) break;
        r=await sh(`${G} push -q`,home);
        if(r.code===0) break;
        if(attempt>=2) throw new Error('Committed on this Mac but not pushed, because the vault on GitHub changed twice while this ran. Nothing was overwritten. Press Refresh and try again, or ask in the Project chat:\n'+(r.stderr||r.stdout).trim());
        // Someone pushed first: take back only this commit and its files (they were clean before), then redo.
        r=await sh(`${G} reset -q --soft HEAD~1 && ${G} restore -q --staged --worktree -- ${scope} && ${G} clean -fdq -- ${scope}`,home);
        if(r.code!==0) throw new Error('Committed on this Mac but not pushed, and taking the commit back failed. Ask in the Project chat to sort out the vault:\n'+(r.stderr||r.stdout).trim());
      }
      sessionStorage.setItem('jh-done',spec.title+': done and pushed. '+said+'\nThe web dashboard updates at its next rebuild, or press Refresh web dashboard.');
      location.reload();
    }catch(e){banner(String(e.message||e),'bad');busy=false;setBusy(false);}
  }

  async function refreshWeb(){
    const fallback='Rebuild and republish the job search dashboard.';
    let mcp=null; try{mcp=await claude.use('mcp');}catch(e){}
    if(!mcp){banner('This window cannot start the web rebuild.','warn',el('button',{on:{click:()=>copy(fallback)}},'Copy a request instead'));return;}
    try{
      const id=findTask(await mcp.callTool('Claude Code Remote','list_triggers',{limit:100}));
      if(!id) throw new Error('no scheduled task named "'+WEB_TASK+'" was found');
      await mcp.callTool('Claude Code Remote','fire_trigger',{trigger_id:id});
      banner('Web dashboard rebuild started. The page your coach sees updates in a few minutes.','ok');
    }catch(e){banner('Could not start the web rebuild: '+(e.message||e.code||e),'bad',el('button',{on:{click:()=>copy(fallback)}},'Copy a request instead'));}
  }

  async function wrapup(folder){
    const p=await paths();
    const r=await sh(`${sq(p.py)} ${sq(script(p,'track-application/scripts/track_application.py'))} wrapup --vault ${sq(p.vault)} --app ${sq(folder)} --json`,home);
    if(r.code!==0) throw new Error((r.stderr||r.stdout).trim());
    return JSON.parse(r.stdout);
  }
  async function openPath(path){
    try{await desktop.shell.openPath(path);}catch(e){toast('Could not open it: '+(e.message||e));}
  }

  return {load, act, refreshWeb, wrapup, openPath};
}

function findTask(res){
  const texts=[];
  const walk=v=>{if(v==null)return;if(typeof v==='string'){texts.push(v);return;}
    if(Array.isArray(v)){v.forEach(walk);return;}
    if(typeof v==='object'){if(v.name===WEB_TASK&&/^trig_/.test(v.id||''))texts.push('ID:'+v.id);Object.values(v).forEach(walk);}};
  walk(res);
  for(const t of texts){
    if(t.startsWith('ID:')) return t.slice(3);
    const m=t.match(/"id"\s*:\s*"(trig_[^"]+)"[^{}]*?"name"\s*:\s*"Rebuild web dashboard"/); if(m) return m[1];
  }
  return null;
}

function showSettings(){
  const box=$('settings'), c=appCfg();
  const v=el('input',{value:c.vault,'aria-label':'Vault folder'}), py=el('input',{value:c.python,'aria-label':'Python command'});
  box.replaceChildren(el('b',null,'Settings'),
    el('label',null,'Vault folder (a git clone of the vault)',v),
    el('label',null,'Python command. Leave blank for the app\'s own Python with PyYAML, kept in ~/.job-hunt-app/venv',py),
    el('button',{on:{click:()=>{localStorage.setItem(CFG_KEY,JSON.stringify({vault:v.value.trim(),python:py.value.trim()}));location.reload();}}},'Save and reload'),
    el('button',{on:{click:()=>{box.hidden=true;}}},'Close'));
  box.hidden=false;
}

async function boot(){
  $('built').textContent='Opening…';
  let desktop=null;
  try{desktop=await claude.use('desktop');}catch(e){}
  if(!desktop?.fs){
    $('built').textContent='';
    const st=desktop?.install?await desktop.install.state().catch(()=>'unavailable'):'unavailable';
    const open=st==='installed'&&desktop.install.open;
    if(st==='available'||open){
      const b=el('button',{on:{click:()=>desktop.install[open?'open':'request']().catch(()=>{})}},open?'Open app':'Install as app');
      banner('This is the Mac app version of the dashboard. It reads your vault and runs its scripts on your computer.','',b);
    } else banner('This page works only in its desktop app. Install it from the Claude desktop app, then open it from your apps.','warn');
    return;
  }
  desktop.app.dock.setIcon(drawIcon()).catch(()=>{});
  APP=makeApp(desktop);
  $('appbar').append(
    el('button',{type:'button','data-act':'1',on:{click:()=>APP.load()}},'↻ Refresh'),
    el('button',{type:'button',on:{click:()=>APP.refreshWeb()}},'Refresh web dashboard'),
    el('button',{type:'button',on:{click:showSettings}},'Settings'));
  const st=await desktop.permissions.state('full-access').catch(()=>'unavailable');
  $('built').textContent='';
  if(st==='granted') return APP.load();
  if(st==='prompt') return banner('The app needs to read your vault folder and run git and the job-hunt scripts on this Mac.','',el('button',{on:{click:()=>APP.load()}},'Connect to my vault'));
  if(st==='denied') return banner('File and command access is turned off for this app, so it cannot read the vault.','warn',el('button',{on:{click:()=>desktop.permissions.manage().then(()=>location.reload())}},'Open permissions'));
  banner('File and command access is not available in this window right now. Try again in a moment.','warn',el('button',{on:{click:()=>location.reload()}},'Try again'));
}
if (!RAW) boot();
