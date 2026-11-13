/* Own isolated Edge profile and temporary simulation workspace only. */
const fs=require('node:fs/promises'),path=require('node:path'),assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function main(){
  const folder=path.resolve('artifacts/simulation-browser');
  const env=JSON.parse(await fs.readFile(path.join(folder,'environment.json'),'utf8'));
  const basePort=Number(new URL(env.base_url).port);
  const originalDatabase=JSON.parse(await fs.readFile(path.join(env.directory,'current.json'),'utf8')).database;
  assert(path.resolve(env.directory).startsWith(folder+path.sep),'temporary workspace only');
  let occupied=false;try{await fetch('http://127.0.0.1:9231/json/version');occupied=true}catch{}
  assert(!occupied,'Do not use another browser debug endpoint');
  const browser=spawn(process.env.GROUPMEET_BROWSER_PATH||'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',[
    '--headless','--disable-gpu','--no-first-run','--no-default-browser-check','--window-size=1440,1000',
    '--remote-debugging-port=9231','--remote-debugging-address=127.0.0.1',`--user-data-dir=${path.join(folder,'profile-'+Date.now())}`,'about:blank'
  ],{windowsHide:true,stdio:'ignore'});
  const pages=[],checks=[];
  async function page(port){
    let target;
    for(let n=0;n<100;n++){try{target=await(await fetch('http://127.0.0.1:9231/json/new?about:blank',{method:'PUT'})).json();if(target.webSocketDebuggerUrl)break}catch{}await delay(100)}
    assert(target?.webSocketDebuggerUrl);
    const ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
    let id=0;const pending=new Map();
    ws.onmessage=e=>{const m=JSON.parse(e.data),p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}};
    const send=(method,params={})=>new Promise((resolve,reject)=>{pending.set(++id,{resolve,reject});ws.send(JSON.stringify({id,method,params}))});
    const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
    const wait=async expression=>{for(let n=0;n<100;n++){try{if(await evaluate(expression))return}catch{}await delay(100)}throw Error('Timed out: '+expression+' | '+await evaluate('document.body.innerText.slice(-600)'))};
    const go=async route=>{await send('Page.navigate',{url:`http://127.0.0.1:${port+basePort-5010}${route}`});await wait(`location.pathname===${JSON.stringify(route)} && document.readyState==='complete'`);if(port!==5010)await wait("document.querySelector('h1,h2') && !document.querySelector('.loading')")};
    const fill=async fields=>evaluate(`Object.entries(${JSON.stringify(fields)}).forEach(([name,value])=>{const e=document.querySelector('[name='+name+']');if(e.type==='checkbox')e.checked=value;else e.value=value;e.dispatchEvent(new Event(e.tagName==='SELECT'?'change':'input',{bubbles:true}))})`);
    const login=async(user,password)=>{await go('/login');await fill({username:user,password});await evaluate("document.querySelector('form[data-native]').requestSubmit()");await wait("document.querySelector('.account') && document.querySelector('h1')?.textContent==='工作概览'")};
    const screenshot=async name=>{await send('Page.bringToFront');const r=await send('Page.captureScreenshot',{format:'png'});await fs.writeFile(path.join(folder,name+'.png'),Buffer.from(r.data,'base64'))};
    await send('Page.enable');const p={ws,send,evaluate,wait,go,fill,login,screenshot};pages.push(p);return p;
  }
  try{
    const console=await page(5010);await console.go('/');
    const reset=async mode=>{await console.go('/');await console.fill({mode,confirmed:true});await console.evaluate("window.confirm=()=>true;document.querySelector('form').requestSubmit()");await console.wait(`document.querySelector('select') && document.body.textContent.includes(${JSON.stringify(mode==='demo'?'已载入虚构示例':'当前从空库开始')})`)};
    const teacher=await page(5011),organizer=await page(5012),student=await page(5013);
    await teacher.go('/register');await teacher.wait("document.querySelector('[name=group_name]')");
    await teacher.fill({group_name:'浏览器从零课题组',username:'first_teacher',name:'首位导师',password:'Demo12345!',confirm_password:'Demo12345!'});
    await teacher.evaluate("document.querySelector('form[data-native]').requestSubmit()");
    await teacher.wait("location.pathname==='/login' || document.querySelector('.form-feedback')");
    if(await teacher.evaluate("location.pathname==='/register' && document.querySelector('.form-feedback')?.textContent.includes('页面校验已更新')")){
      await teacher.evaluate("document.querySelector('form[data-native]').requestSubmit()");
    }
    await teacher.wait("location.pathname==='/login' && document.querySelector('.login-card .flash-message')");
    assert.equal(await teacher.evaluate("!document.querySelector('.simulation-notice') && !document.querySelector('main > .notice')"),true);
    await teacher.wait("!document.querySelector('.flash-message')");
    checks.push('registration-message-inside-card-auto-dismisses-and-no-simulation-banner');
    await teacher.login('first_teacher','Demo12345!');
    assert.equal(await teacher.evaluate("!document.querySelector('.simulation-notice') && !document.body.textContent.includes('测试控制台 / 从零重置')"),true);
    await teacher.go('/students');
    const csv=path.join(folder,'student-import.csv');await fs.writeFile(csv,'\ufeff姓名,学号,入学年份,培养层次\r\n从零学生,20269999,2026,硕士\r\n');
    const doc=await teacher.send('DOM.getDocument');const input=await teacher.send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'input[type=file]'});await teacher.send('DOM.setFileInputFiles',{nodeId:input.nodeId,files:[csv]});
    await teacher.evaluate("document.querySelector('input[name=students]').dispatchEvent(new Event('change',{bubbles:true}));[...document.querySelectorAll('button')].find(b=>b.textContent==='预览名单').click()");
    await teacher.wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='确认导入')");await teacher.evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='确认导入').click()");
    await teacher.wait("document.body.textContent.includes('已创建 1 个学生账号')");
    await student.login('20269999','123456');
    assert.equal(await teacher.evaluate("document.querySelector('.account').textContent.includes('首位导师')"),true);
    checks.push('empty-first-teacher-import-student-number-and-123456-login');
    await reset('demo');
    await teacher.login('teacher','Demo12345!');await organizer.login('20260001','123456');await student.login('20260002','123456');
    for(const [p,expected] of [[teacher,'teacher'],[organizer,'20260001'],[student,'20260002']]){
      await p.go('/meetings');assert.equal(await p.evaluate("fetch('/api/session').then(r=>r.json()).then(b=>b.user.username)"),expected);
    }
    assert.equal(await teacher.evaluate("!!document.querySelector('a[href=\"/meetings/new\"]') && !!document.querySelector('a[href=\"/meetings/collect\"]')"),true);
    assert.equal(await organizer.evaluate("!!document.querySelector('a[href=\"/meetings/new\"]')"),true);
    assert.equal(await student.evaluate("!document.querySelector('a[href=\"/meetings/new\"]')"),true);
    checks.push('same-browser-three-tabs-independent-role-sessions-and-teacher-entry');
    await teacher.go('/students');
    assert.equal(await teacher.evaluate("document.querySelectorAll('table.student-list input:not([type=hidden]),table.student-list select').length"),0);
    await teacher.evaluate("document.querySelector('[data-sort=student_no]').closest('th').click()");
    await teacher.wait("document.querySelector('table.student-list tbody tr').textContent.includes('20260002')");
    await teacher.evaluate("document.querySelector('[data-sort=student_no]').closest('th').click()");
    await teacher.wait("document.querySelector('table.student-list tbody tr').textContent.includes('20260001')");
    const originalProfile=await teacher.evaluate("fetch('/api/students').then(r=>r.json()).then(b=>b.data.students.find(s=>s.student_no==='20260002'))");
    assert(originalProfile.grade.includes('一年级'));
    assert.equal(await teacher.evaluate("document.querySelectorAll('[aria-label=学生排序字段],[aria-label=学生排序方向]').length"),0);
    await teacher.evaluate("document.querySelector('[data-sort=study_level]').click()");
    assert.equal(await teacher.evaluate("document.querySelector('[data-sort=study_level]').closest('th').getAttribute('aria-sort')"),'descending');
    await teacher.evaluate("document.querySelector('[data-sort=study_level]').click()");
    assert.equal(await teacher.evaluate("document.querySelector('[data-sort=study_level]').closest('th').getAttribute('aria-sort')"),'ascending');
    const openEdit=()=>teacher.evaluate("[...document.querySelectorAll('table.student-list tbody tr')].find(r=>r.textContent.includes('20260002')).querySelector('td:nth-child(6) button').click()");
    await openEdit();await teacher.wait("document.querySelector('dialog[open]')");
    assert.deepEqual(await teacher.evaluate("[...document.querySelector('dialog [name=study_level]').options].map(o=>o.textContent)"),['博','硕','本']);
    await teacher.fill({entry_year:'2025',study_level:'博士'});
    await teacher.evaluate("[...document.querySelectorAll('dialog button')].find(b=>b.textContent==='取消').click()");
    assert.equal(await teacher.evaluate("fetch('/api/students').then(r=>r.json()).then(b=>b.data.students.find(s=>s.student_no==='20260002').study_level)"),originalProfile.study_level);
    await openEdit();await teacher.fill({entry_year:'2099',study_level:'博士'});
    await teacher.evaluate("document.querySelector('dialog form').requestSubmit()");
    await teacher.wait("document.querySelector('dialog[open] .notice.error')");
    assert.equal(await teacher.evaluate("document.querySelector('dialog [name=entry_year]').value"),'2099');
    await teacher.fill({entry_year:'2025',study_level:'博士'});await teacher.evaluate("document.querySelector('dialog form').requestSubmit()");
    await teacher.wait("!document.querySelector('dialog[open]') && document.querySelector('table.student-list')?.textContent.includes('博士二年级')");
    await teacher.evaluate("document.querySelector('[data-sort=study_level]').closest('th').click()");
    await teacher.wait("document.querySelector('table.student-list tbody tr').textContent.includes('20260002')");
    assert.equal(await teacher.evaluate("document.querySelector('table.student-list tbody tr td:nth-child(3)').textContent"),'博');
    checks.push('header-click-desc-asc-short-levels-modal-validation-and-chinese-grade');
    await teacher.screenshot('student-list-sorted');
    await openEdit();await teacher.screenshot('student-edit-dialog');await teacher.evaluate("document.querySelector('[aria-label=关闭编辑]').click()");
    await student.go('/account/password');
    await student.fill({current_password:'wrong',new_password:'StudentNew123!',confirm_password:'StudentNew123!'});
    await student.evaluate("document.querySelector('main form').requestSubmit()");await student.wait("document.body.textContent.includes('当前密码不正确')");
    await student.fill({current_password:'123456',new_password:'StudentNew123!',confirm_password:'StudentNew123!'});
    await student.evaluate("document.querySelector('main form').requestSubmit()");
    await student.wait("document.body.textContent.includes('密码已修改') && document.querySelector('[name=current_password]')?.value===''");
    await student.evaluate("document.querySelector('.account form').requestSubmit()");await student.wait("location.pathname==='/login'");
    assert.equal(await student.evaluate("!document.querySelector('a[href=\"/forgot-password\"]') && document.body.textContent.includes('忘记密码请联系导师重置')"),true);
    await student.login('20260002','StudentNew123!');
    checks.push('student-self-password-change-new-password-login-and-no-recovery-page');
    await teacher.evaluate("window.confirm=()=>true;[...document.querySelectorAll('table.student-list tbody tr')].find(r=>r.textContent.includes('20260002')).querySelector('td:last-child button').click()");
    await teacher.wait("document.body.textContent.includes('密码已重置')");
    assert.equal(await student.evaluate("fetch('/api/session').then(r=>r.json()).then(b=>b.user)"),null);
    await student.login('20260002','123456');
    checks.push('teacher-reset-revokes-student-session-and-restores-default-password');

    await teacher.go('/meetings/new');await teacher.fill({title:'导师实际发布组会',location:'302',start_at:'2026-11-20T14:00',end_at:'2026-11-20T15:00',confirmed:true});
    await teacher.evaluate("document.querySelector('form.card').requestSubmit()");await teacher.wait("document.querySelector('.meeting-meta') && document.body.textContent.includes('导师实际发布组会')");
    await student.go('/meetings');assert.equal(await student.evaluate("document.body.textContent.includes('导师实际发布组会')"),true);
    await teacher.screenshot('teacher-published');checks.push('teacher-publishes-real-meeting-visible-to-student');
    await student.evaluate("document.querySelector('.account form').requestSubmit()");await student.wait("location.pathname==='/login'");
    assert.equal(await teacher.evaluate("fetch('/api/session').then(r=>r.json()).then(b=>b.user.role)"),'teacher');
    assert.equal(await organizer.evaluate("fetch('/api/session').then(r=>r.json()).then(b=>b.user.is_organizer)"),1);
    checks.push('student-logout-does-not-log-out-other-two-tabs');
    await reset('empty');
    for(const p of [teacher,organizer,student]){await p.go('/register');await p.wait("document.querySelector('[name=group_name]')");assert.equal(await p.evaluate("fetch('/api/session').then(r=>r.json()).then(b=>b.user)"),null)}
    const record=JSON.parse(await fs.readFile(path.join(env.directory,'current.json'),'utf8'));
    assert.equal(record.mode,'empty');assert.equal(record.database,originalDatabase,'reset must reuse the same database');await console.screenshot('empty-reset-console');await teacher.screenshot('empty-initialization');
    checks.push('same-database-reset-all-role-logins-expire-and-return-to-empty-first-registration');
    await fs.writeFile(path.join(folder,'result.json'),JSON.stringify({passed:true,checks},null,2));global.console.log(JSON.stringify({passed:true,checks},null,2));
  }finally{if(pages.length){try{await pages[0].send('Browser.close')}catch{}for(const p of pages)p.ws.close()}else browser.kill()}
}
main().catch(e=>{console.error(e.stack);process.exitCode=1});
