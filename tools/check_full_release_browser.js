/* Optional browser regression: Node 24 + installed Edge; isolated test accounts only. */
const fs = require('node:fs/promises');
const path = require('node:path');
const { spawn } = require('node:child_process');
const assert = require('node:assert/strict');

async function main() {
  const folder = path.resolve(process.argv.includes('--initial-only') ? 'artifacts/initial-browser' : 'artifacts/full-release-browser');
  await fs.mkdir(folder,{recursive:true});
  const env = JSON.parse(await fs.readFile(path.resolve('artifacts/feedback-browser/environment.json'), 'utf8'));
  const port = 9230;
  let occupied = false;
  try { await fetch(`http://127.0.0.1:${port}/json/version`); occupied = true; } catch {}
  if (occupied) throw new Error('9230 is occupied; do not connect to another browser.');
  const browser = spawn(process.env.GROUPMEET_BROWSER_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', [
    '--headless', '--disable-gpu', '--disable-background-networking', '--no-first-run',
    '--window-size=1440,1000',
    '--no-default-browser-check', `--remote-debugging-port=${port}`, '--remote-debugging-address=127.0.0.1',
    `--user-data-dir=${path.join(folder,'profile-'+Date.now())}`, 'about:blank',
  ], { windowsHide: true, stdio: 'ignore' });
  let ws, send;
  const checks = [];
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  try {
    let target;
    for (let attempt = 0; attempt < 80; attempt++) {
      try {
        target = await (await fetch(`http://127.0.0.1:${port}/json/new?${env.base_url}/login`, { method: 'PUT' })).json();
        if (target.webSocketDebuggerUrl) break;
      } catch {}
      await delay(100);
    }
    assert(target?.webSocketDebuggerUrl, 'Browser debug endpoint did not start');
    ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.onopen=resolve; ws.onerror=reject; });
    let sequence = 0;
    const pending = new Map();
    ws.onmessage = event => {
      const message = JSON.parse(event.data);
      const task = pending.get(message.id);
      if (!task) return;
      pending.delete(message.id);
      message.error ? task.reject(new Error(JSON.stringify(message.error))) : task.resolve(message.result);
    };
    send = (method, params={}) => new Promise((resolve, reject) => {
      const id = ++sequence;
      pending.set(id,{resolve,reject});
      ws.send(JSON.stringify({id,method,params}));
    });
    const evaluate = async expression => {
      const result = await send('Runtime.evaluate', {expression, returnByValue:true, awaitPromise:true});
      if (result.exceptionDetails) throw new Error(result.exceptionDetails.text);
      return result.result.value;
    };
    const wait = async (expression, label) => {
      for (let attempt=0;attempt<100;attempt++) {
        try { if (await evaluate('Boolean('+expression+')')) return; } catch {}
        await delay(100);
      }
      await screenshot('failure-'+label.replace(/[^a-z0-9]/gi,'-')); throw new Error('Timed out: '+label+' | '+await evaluate("location.href+' | '+document.body.innerText.slice(-1200)"));
    };
    const go = async route => {
      await send('Page.navigate',{url:env.base_url+route});
      await wait(`location.pathname+location.search===${JSON.stringify(route)} && document.readyState==='complete' && document.documentElement.clientWidth>0`,route);
      await wait("document.querySelector('main .login-layout,main .page-heading, main .notice.error')",'Vue route content');
      await evaluate('window.confirm=()=>true');
    };
    const screenshot = async name => {
      await send('Page.bringToFront');
      await wait('document.body.getBoundingClientRect().width>0','layout');
      const result = await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false,
        clip:{x:0,y:0,width:1440,height:1000,scale:1}});
      await fs.writeFile(path.join(folder,name+'.png'),Buffer.from(result.data,'base64'));
    };
    const login = async username => {
      await go('/login');
      await evaluate(`document.querySelector('[name=username]').value=${JSON.stringify(username)};
        document.querySelector('[name=password]').value='Demo12345!';
        document.querySelector('[name=remember]').checked=true;
        document.querySelector('form[data-native]').requestSubmit();`);
      await wait("location.pathname==='/' && document.querySelector('.account') && document.querySelector('h1')?.textContent==='工作概览'",'login');
    };
    const setFile = async file => {
      const doc = await send('DOM.getDocument');
      const input = await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'input[type=file]'});
      await send('DOM.setFileInputFiles',{nodeId:input.nodeId,files:[file]});
    };
    const preservedReport = async () => {
      const actual = await evaluate(`({title:document.querySelector('[name=title]').value,
        progress:document.querySelector('[name=progress]').value,
        shared:document.querySelector('[name=shared]').checked,
        file:document.querySelector('[name=ppt]').files[0]?.name})`);
      assert.deepEqual(actual,{title:'浏览器保留测试',progress:'失败后仍保留的进展',shared:true,file:'bad.pptx'});
    };
    await send('Page.enable');
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});

    if (process.argv.includes('--initial-only')) {
      await go('/register');
      await wait("document.querySelector('[name=group_name]')",'initial setup form');
      assert.equal(await evaluate("!document.querySelector('[name=join_code]') && document.querySelector('h2').textContent==='初始化课题组'"),true);
      await evaluate("Object.entries({group_name:'独立课题组',username:'first_mentor',name:'首位导师',password:'Demo12345!',confirm_password:'Demo12345!',academic_title:'讲师'}).forEach(([name,value])=>{document.querySelector('[name='+name+']').value=value});document.querySelector('form[data-native]').requestSubmit()");
      await wait("location.pathname==='/login' && document.body.textContent.includes('注册成功')",'first mentor created');
      await login('first_mentor');
      await go('/join-settings');
      assert.equal(await evaluate("document.body.textContent.includes('独立课题组')"),true);
      await evaluate("document.querySelector('.account form').requestSubmit()");
      await wait("location.pathname==='/login' && document.querySelector('.login-layout')",'logout initialized');
      await go('/register');
      await wait("document.body.textContent.includes('导师注册尚未开启')",'initialized registration information');
      assert.equal(await evaluate("!document.querySelector('[name=group_name]')"),true);
      checks.push('empty-installation-first-mentor-and-group-initialization','initialized-installation-no-second-setup-entry');
      await screenshot('initialization-complete');
      await fs.writeFile(path.join(folder,'result.json'),JSON.stringify({passed:true,checks},null,2));
      console.log(JSON.stringify({passed:true,checks},null,2));
      return;
    }
    await go('/login');
    await screenshot('login-clean');
    assert.equal(await evaluate("!!document.querySelector('.login-intro,footer,.sidebar-bottom')"),false);
    assert.equal(await evaluate("[document.body,...document.querySelectorAll('.login-layout,.login-card')].every(el=>getComputedStyle(el).backgroundColor==='rgb(255, 255, 255)')"),true);
    checks.push('clean-login');
    assert.equal(await evaluate("[...document.querySelectorAll('.auth-university-logo,.university-motto')].every(el=>el.complete && el.naturalWidth>0) && document.querySelectorAll('.auth-university-logo,.university-motto').length===2"),true);
    await go('/register');
    await wait("[...document.querySelectorAll('.auth-university-logo,.university-motto')].every(el=>el.complete && el.naturalWidth>0)",'register images');
    assert.equal(await evaluate("[...document.querySelectorAll('.auth-university-logo,.university-motto')].every(el=>el.complete && el.naturalWidth>0)"),true);
    await wait("document.body.textContent.includes('导师注册尚未开启') && document.body.textContent.includes('学生管理 → 导师注册设置')",'closed mentor registration explanation');
    await screenshot('register-branded');
    await login('student');
    await wait("document.querySelector('.university-logo').naturalWidth===273",'header image');
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});
    assert.equal(await evaluate("document.documentElement.scrollWidth<=innerWidth"),true);
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
    checks.push('university-assets-and-narrow-header');
    await screenshot('dashboard-clean');
    await evaluate("window.__pageMarker='same-app'; document.querySelector('.sidebar a[href=\"/meetings\"]').click()");
    await wait("location.pathname==='/meetings' && document.querySelector('#meetings')",'meeting list');
    assert.equal(await evaluate("window.__pageMarker==='same-app' && !document.querySelector('#followups,.stats-grid') && document.querySelectorAll('.sidebar .active').length===1"),true);
    await screenshot('meetings-separated');
    await evaluate("document.querySelector('.sidebar a[href=\"/tasks\"]').click()");
    await wait("location.pathname==='/tasks' && document.querySelector('#followups')",'task list');
    assert.equal(await evaluate("window.__pageMarker==='same-app' && !document.querySelector('#meetings,.stats-grid') && document.querySelectorAll('.sidebar .active').length===1"),true);
    await screenshot('tasks-separated');
    await go('/tasks');
    checks.push('separate-navigation-and-route-refresh');
    assert.equal(await evaluate("[document.body,...document.querySelectorAll('.sidebar,.card,.stat,th,.badge')].every(el=>getComputedStyle(el).backgroundColor==='rgb(255, 255, 255)')"),true);
    await go('/meetings/2/report');
    await evaluate("document.querySelector('[name=title]').value='浏览器保留测试'; document.querySelector('[name=progress]').value='失败后仍保留的进展'; document.querySelector('[name=shared]').checked=true;");
    await setFile(env.bad_file);
    await evaluate("document.querySelectorAll('input,textarea,select').forEach(el=>{el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))}); document.querySelector('form[enctype]').requestSubmit()");
    await wait("document.querySelector('.form-feedback')?.textContent.includes('附件内容与文件格式不符')",'upload error');
    await preservedReport();
    checks.push('invalid-upload-keeps-text-checkbox-file');
    await screenshot('report-error-preserved');
    await evaluate("window.originalFetch=window.fetch; window.fetch=(url,options)=>{if(options?.method==='POST'){options.body.set('csrf_token','bad');window.fetch=window.originalFetch;}return window.originalFetch(url,options)}; document.querySelectorAll('input,textarea,select').forEach(el=>{el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))}); document.querySelector('form[enctype]').requestSubmit()");
    await wait("document.querySelector('.form-feedback')?.textContent.includes('页面校验已更新')",'CSRF recovery');
    await preservedReport();
    checks.push('csrf-error-keeps-fields-and-refreshes-token');
    await send('Network.enable');
    await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:-1,uploadThroughput:-1});
    await evaluate("document.querySelectorAll('input,textarea,select').forEach(el=>{el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))}); document.querySelector('form[enctype]').requestSubmit()");
    await wait("document.querySelector('.form-feedback')?.textContent.includes('连接异常')",'offline preservation');
    await preservedReport();
    await send('Network.emulateNetworkConditions',{offline:false,latency:0,downloadThroughput:-1,uploadThroughput:-1});
    checks.push('network-failure-keeps-fields');
    await setFile(env.valid_file);
    await evaluate("document.querySelectorAll('input,textarea,select').forEach(el=>{el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))}); document.querySelector('form[enctype]').requestSubmit()");
    await wait("/^\\/reports\\/\\d+$/.test(location.pathname) && document.body.textContent.includes('汇报已保存')",'successful retry');
    checks.push('retry-saves-and-keeps-success-message');
    await evaluate("document.querySelector('.account form').requestSubmit()");
    await wait("location.pathname==='/login'",'logout');
    await login('teacher');
    await go('/meetings/2');
    assert.equal(await evaluate("[...document.querySelectorAll('a')].some(a=>/提交我的汇报|修改我的汇报/.test(a.textContent))"),false);
    await go('/meetings/2/report');
    assert(await evaluate("document.body.textContent.includes('仅学生可以提交汇报')"));
    checks.push('teacher-no-report-entry-and-direct-access-denied');
    await go('/meetings/new');
    await evaluate("document.querySelector('[name=title]').value='失败保留组会'; document.querySelector('[name=location]').value='302'; document.querySelector('[name=start_at]').value='2026-11-10T15:00'; document.querySelector('[name=end_at]').value='2026-11-10T14:00'; document.querySelector('[name=confirmed]').checked=true; document.querySelector('form.card').requestSubmit();");
    await wait("document.querySelector('.form-feedback')?.textContent.includes('结束时间应晚于开始时间')",'meeting validation');
    assert.equal(await evaluate("document.querySelector('[name=title]').value"),'失败保留组会');
    assert.equal(await evaluate("document.querySelector('[name=confirmed]').checked"),true);
    checks.push('meeting-validation-keeps-fields');
    await evaluate("document.querySelector('.account form').requestSubmit()");
    await wait("location.pathname==='/login'",'logout');
    await login('student');
    await go('/tasks/2');
    await evaluate("document.querySelector('textarea[name=body]').value='保留任务结果说明'");
    await setFile(env.bad_file);
    await evaluate("document.querySelector('form[enctype]').requestSubmit(document.querySelector('button[value=submit]'))");
    await wait("document.querySelector('.form-feedback')",'result attachment error');
    assert.equal(await evaluate("document.querySelector('textarea[name=body]').value"),'保留任务结果说明');
    await evaluate("document.querySelector('form[enctype]').requestSubmit(document.querySelector('button[value=progress]'))");
    await wait("!document.querySelector('.form-feedback') && document.querySelector('.timeline')?.textContent.includes('保留任务结果说明')",'progress action');
    await wait("document.querySelector('textarea[name=body]')?.value==='' && !document.querySelector('form[aria-busy=true]')",'progress settled');
    checks.push('result-error-preserves-text-and-submit-button-action');

    const role = async name => {
      await evaluate("document.querySelector('.account form').requestSubmit()");
      await wait("location.pathname==='/login' && document.querySelector('.login-layout')",'switch role');
      await login(name);
    };
    const fill = async values => {
      await wait(JSON.stringify(Object.keys(values))+".every(name=>document.querySelector('[name=\"'+name+'\"]'))",'form fields ready');
      await evaluate(`Object.entries(${JSON.stringify(values)}).forEach(([name,value])=>{ const el=document.querySelector('[name="'+name+'"]'); if(el.type==='checkbox')el.checked=value;else el.value=value; el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true})); })`);
    };
    await role('organizer');
    await go('/meetings/new');
    await fill({title:'Vue实际闭环组会',location:'302',start_at:'2025-01-02T14:00',end_at:'2025-01-02T15:00',confirmed:true});
    await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='添加专家').click()");
    await wait("document.querySelector('[name=guest_name]')",'guest row');
    await fill({guest_name:'外校专家',guest_affiliation:'某大学'});
    await evaluate("document.querySelector('[name=reporter][value=\"3\"]').checked=true; document.querySelector('[name=ppt_required][value=\"3\"]').checked=true; document.querySelector('form.card').requestSubmit()");
    await wait("/^\\/meetings\\/\\d+$/.test(location.pathname) && document.querySelector('.meeting-meta')",'meeting published');
    const meetingPath = await evaluate('location.pathname');
    await role('student');
    await go(meetingPath+'/report');
    await fill({title:'Vue闭环学生汇报',progress:'实际浏览器提交进展'});
    await setFile(env.valid_file);
    await evaluate("document.querySelector('form[enctype]').requestSubmit()");
    await wait("location.pathname.startsWith('/reports/') && document.querySelector('.file-link')",'new report');
    const reportPath = await evaluate('location.pathname');
    const download = await evaluate("fetch(document.querySelector('.file-link').href).then(async r=>({ok:r.ok,bytes:(await r.arrayBuffer()).byteLength,disposition:r.headers.get('content-disposition')}))");
    assert.equal(download.ok,true); assert(download.bytes>0); assert(download.disposition.includes('attachment'));
    await role('organizer');
    await go(meetingPath);
    await evaluate("window.confirm=()=>true; document.querySelector('main form').requestSubmit()");
    await wait("document.querySelector('.page-heading .badge')?.textContent==='已结束'",'meeting ended');
    await role('teacher');
    await go(reportPath);
    await evaluate("document.querySelector('details').open=true");
    await fill({body:'Vue老师点评',task_title:'Vue闭环事项',requirement:'提交复核结果',due_date:'2026-11-20'});
    await evaluate("document.querySelector('main form').requestSubmit()");
    await wait("document.querySelector('.comment .task-row')?.textContent.includes('Vue闭环事项')",'comment and assignment');
    const taskPath = await evaluate("new URL(document.querySelector('.comment .task-row').href).pathname");
    await role('student');
    await go(taskPath);
    await evaluate("document.querySelector('main form').requestSubmit()");
    await wait("document.querySelector('textarea[name=body]')",'start task');
    await fill({body:'第一次提交结果'});
    await evaluate("document.querySelector('form[enctype]').requestSubmit(document.querySelector('button[value=submit]'))");
    await wait("document.querySelector('.page-heading .badge')?.textContent==='待验收'",'first submission');
    await role('teacher');
    await go(taskPath);
    await fill({body:'请补充对照结果'});
    await evaluate("document.querySelector('main form').requestSubmit(document.querySelector('button[value=return]'))");
    await wait("document.querySelector('.page-heading .badge')?.textContent==='进行中'",'returned');
    await role('student');
    await go(taskPath);
    await fill({body:'补充对照后重提'});
    await evaluate("document.querySelector('form[enctype]').requestSubmit(document.querySelector('button[value=submit]'))");
    await wait("document.querySelector('.page-heading .badge')?.textContent==='待验收'",'resubmission');
    await role('teacher');
    await go(taskPath);
    await fill({body:'结果符合要求'});
    await evaluate("document.querySelector('main form').requestSubmit(document.querySelector('button[value=approve]'))");
    await wait("document.querySelector('.page-heading .badge')?.textContent==='已完成'",'approved');
    assert.equal(await evaluate("document.querySelector('.timeline').textContent.includes('请补充对照结果') && document.querySelector('.timeline').textContent.includes('补充对照后重提')"),true);
    await go('/history?student=3');
    assert.equal(await evaluate("document.querySelector('main').textContent.includes('Vue闭环学生汇报') && document.querySelector('main').textContent.includes('Vue闭环事项')"),true);
    await screenshot('history-complete');
    checks.push('vue-full-meeting-report-comment-return-resubmit-approve-history-workflow');

    await go('/students');
    const csvPath=path.join(folder,'students.csv');
    await fs.writeFile(csvPath,'\ufeff姓名,学号,入学年份,培养层次\r\n导入学生,20260088,2026,硕士\r\n');
    await setFile(csvPath);
    await evaluate("document.querySelector('input[name=students]').dispatchEvent(new Event('change',{bubbles:true})); [...document.querySelectorAll('button')].find(b=>b.textContent==='预览名单').click()");
    await wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='确认导入')",'student preview');
    await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='确认导入').click()");
    await wait("document.body.textContent.includes('已创建 1 个学生账号') && [...document.querySelectorAll('h2')].some(h=>h.textContent==='新账号与初始密码')",'student import');
    const imported=await evaluate("[...document.querySelectorAll('tr')].filter(r=>r.textContent.includes('20260088'))[0].querySelectorAll('td')[2].textContent");
    assert.equal(imported,'123456');
    await screenshot('student-management');
    await go('/join-settings');
    await evaluate("window.confirm=()=>true;document.querySelector('main form').requestSubmit(document.querySelector('button[value=rotate]'))");
    await wait("document.querySelector('[aria-label=当前导师加入码]')?.value.length===20",'mentor invitation');
    const mentorCode=await evaluate("document.querySelector('[aria-label=当前导师加入码]').value");
    await evaluate("document.querySelector('.account form').requestSubmit()");
    await wait("location.pathname==='/login' && document.querySelector('.login-layout')",'logout before student login');
    await go('/login');
    await fill({username:'20260088',password:imported});
    await evaluate("document.querySelector('form[data-native]').requestSubmit()");
    await wait("location.pathname==='/' && document.querySelector('h1')?.textContent==='工作概览'",'imported student login');
    assert.equal(await evaluate("!document.querySelector('.sidebar a[href=\"/students\"]')"),true);
    await role('teacher');
    await go('/students');
    await evaluate("window.confirm=()=>true;[...document.querySelectorAll('tr')].find(r=>r.textContent.includes('20260088')).querySelector('button[value=graduated]').form.requestSubmit([...document.querySelectorAll('tr')].find(r=>r.textContent.includes('20260088')).querySelector('button[value=graduated]'))");
    await wait("[...document.querySelectorAll('tr')].find(r=>r.textContent.includes('20260088'))?.textContent.includes('已毕业')",'student graduation');
    await evaluate("document.querySelector('.account form').requestSubmit()");
    await wait("location.pathname==='/login' && document.querySelector('.login-layout')",'logout for mentor registration');
    await go('/register');
    assert.equal(await evaluate("document.querySelector('h2').textContent==='导师注册' && !document.body.textContent.includes('学生注册')"),true);
    await fill({join_code:mentorCode,username:'mentor_new',name:'新导师',password:'Demo12345!',confirm_password:'Demo12345!',academic_title:'讲师'});
    await evaluate("document.querySelector('form[data-native]').requestSubmit()");
    await wait("location.pathname==='/login' && document.body.textContent.includes('注册成功')",'mentor registered');
    await login('mentor_new');
    assert.equal(await evaluate("!!document.querySelector('.sidebar a[href=\"/students\"]')"),true);
    checks.push('teacher-import-preview-student-number-default-password-login-and-graduation');
    checks.push('mentor-invitation-registration-student-self-registration-removed');

    assert.equal(await evaluate("!document.querySelector('.sidebar a[href=\"/meetings/new\"]')"),true);
    await go('/meetings');
    assert.equal(await evaluate("!!document.querySelector('main a[href=\"/meetings/new\"]') && !!document.querySelector('main a[href=\"/meetings/collect\"]')"),true);
    await go('/students');
    await evaluate("[...document.querySelectorAll('tr')].find(r=>r.textContent.includes('周同学')).querySelector('button[value=grant_organizer]').form.requestSubmit([...document.querySelectorAll('tr')].find(r=>r.textContent.includes('周同学')).querySelector('button[value=grant_organizer]'))");
    await wait("[...document.querySelectorAll('tr')].find(r=>r.textContent.includes('周同学'))?.querySelector('button[value=revoke_organizer]')",'organizer granted');
    await role('student');
    await go('/meetings');
    assert.equal(await evaluate("!!document.querySelector('main a[href=\"/meetings/new\"]') && !document.querySelector('.sidebar a[href=\"/meetings/new\"]')"),true);
    checks.push('teacher-authorizes-student-organizer-and-single-meeting-entry');
    await role('teacher');
    await go(meetingPath);
    assert.equal(await evaluate("document.querySelector('main').textContent.includes('外校专家') && document.querySelector('main').textContent.includes('某大学')"),true);
    await go(reportPath);
    await evaluate("{const form=document.querySelector('[name=kind][value=expert]').form;form.querySelector('textarea').value='专家建议补充实验';form.requestSubmit()}");
    await wait("document.querySelector('main').textContent.includes('专家建议补充实验') && document.querySelector('main').textContent.includes('陈老师代录')",'expert note recorded');
    checks.push('external-expert-roster-and-attributed-recording');
    await role('organizer');
    await go('/reports/2');
    await evaluate("{const form=document.querySelector('[name=kind][value=peer]').form;form.querySelector('textarea').value='师兄建议增加对照';form.requestSubmit()}");
    await wait("document.querySelector('main').textContent.includes('师兄建议增加对照')",'peer suggestion');
    assert.equal(await evaluate("!document.querySelector('button[value=approve]')"),true);
    await screenshot('peer-suggestions');
    await role('teacher');
    await go('/reports/2');
    assert.equal(await evaluate("document.querySelector('main').textContent.includes('师兄建议增加对照')"),true);
    checks.push('peer-suggestion-without-task-or-teacher-rights');

    // Complete first-release additions: collect time, review literature and checked archive.
    await role('organizer');
    await go('/meetings/collect');
    const later = days => {const d=new Date();d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10)};
    const day=later(7);
    await fill({title:'完整首版排期',location:'302',duration_minutes:'60',deadline:later(2)+'T20:00'});
    await evaluate(`{const el=document.querySelector('main input[type=date]');el.value=${JSON.stringify(day)};el.dispatchEvent(new Event('input',{bubbles:true}));document.querySelectorAll('main input[type=checkbox]').forEach(el=>{el.checked=(el.name==='invited'?['1','2','3']:el.name==='required'?['1','3']:['3']).includes(el.value);el.dispatchEvent(new Event('change',{bubbles:true}))})}`);
    await evaluate("document.querySelector('main form').requestSubmit()");
    await wait("location.pathname.endsWith('/schedule') && document.querySelector('form[action$=\"/availability\"]')",'collection created');
    const schedulePath=await evaluate('location.pathname');
    for(const account of ['teacher','student','organizer']){
      await role(account);await go(schedulePath);
      await evaluate("document.querySelectorAll('form[action$=\"/availability\"] input[type=checkbox]').forEach(el=>{el.checked=/14:00|14:30/.test(el.parentElement.textContent);el.dispatchEvent(new Event('change',{bubbles:true}))})");
      await evaluate("document.querySelector('form[action$=\"/availability\"]').requestSubmit()");
      await wait("!document.querySelector('form[aria-busy=true]') && document.body.textContent.includes('空闲时间已提交')",'availability saved');
    }
    await go(schedulePath);
    await evaluate("document.querySelector('form[action$=\"/publish-candidate\"] input[type=checkbox]').checked=true;document.querySelector('form[action$=\"/publish-candidate\"]').requestSubmit()");
    await wait("!location.pathname.endsWith('/schedule') && document.querySelector('.meeting-meta')?.textContent.includes('算法推荐')",'candidate published');
    const scheduledMeeting=await evaluate('location.pathname');
    await role('student');await go(scheduledMeeting+'/affairs');
    await evaluate("{const form=document.querySelector('form[action$=\"/leave\"]');form.querySelector('textarea').value='有课程冲突';form.requestSubmit(form.querySelector('button[value=apply]'))}");
    await wait("document.body.textContent.includes('请假记录已更新')",'leave applied');
    await role('teacher');await go(scheduledMeeting+'/affairs');
    await evaluate("{const form=document.querySelector('form[action$=\"/reschedule\"]');form.querySelector('[name=start_at]').value='"+later(8)+"T14:00';form.querySelector('[name=end_at]').value='"+later(8)+"T15:00';form.querySelector('[name=reason]').value='协调新时间';form.querySelector('[name=confirmed]').checked=true;form.requestSubmit()}");
    await wait("document.body.textContent.includes('第2次安排') && document.body.textContent.includes('历史')",'reschedule preserves old leave');
    checks.push('availability-collection-real-candidate-publication-reschedule-old-leave-history');
    await role('organizer');await go('/meetings/new');
    await fill({title:'首版文献归档组会',location:'302',start_at:'2025-02-01T14:00',end_at:'2025-02-01T15:00',confirmed:true});
    await evaluate("document.querySelectorAll('main input[type=checkbox][name=invited]').forEach(el=>el.checked=['1','2','3'].includes(el.value));document.querySelector('[name=reporter][value=\"3\"]').checked=true;document.querySelector('[name=ppt_required][value=\"3\"]').checked=true;document.querySelector('form.card').requestSubmit()");
    await wait("/^\\/meetings\\/\\d+$/.test(location.pathname) && document.querySelector('.meeting-meta')",'archive meeting created');
    const archiveMeeting=await evaluate('location.pathname');
    await role('student');await go(archiveMeeting+'/report');
    await fill({title:'含阅读记录的汇报',progress:'文献分析'});
    await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='添加文献').click()");
    await wait("document.querySelector('.literature-entry')",'literature editor');
    await evaluate("{const section=document.querySelector('.literature-entry');const inputs=section.querySelectorAll('input');['测试论文','作者','2025','10.1000/test','https://example.org/paper'].forEach((v,i)=>{inputs[i].value=v;inputs[i].dispatchEvent(new Event('input',{bubbles:true}))});const select=section.querySelector('select');select.value='read';select.dispatchEvent(new Event('change',{bubbles:true}))}");
    await wait("document.querySelector('.literature-entry input[type=date]')",'reading fields');
    await evaluate("{const section=document.querySelector('.literature-entry');const date=section.querySelector('input[type=date]');date.value='2026-01-01';date.dispatchEvent(new Event('input',{bubbles:true}));const notes=section.querySelector('textarea');notes.value='已阅读的主要方法';notes.dispatchEvent(new Event('input',{bubbles:true}))}");
    await setFile(env.valid_file);
    await evaluate("document.querySelector('form[enctype]').requestSubmit()");
    await wait("location.pathname.startsWith('/reports/') && document.body.textContent.includes('已阅读的主要方法')",'literature saved');
    const literatureReport=await evaluate('location.pathname');
    await role('organizer');await go(archiveMeeting);
    await evaluate("document.querySelector('main form').requestSubmit()");
    await wait("document.querySelector('.page-heading .badge')?.textContent==='已结束'",'ended archive meeting');
    await go(archiveMeeting+'/affairs');
    await evaluate("{const form=document.querySelector('form[action$=\"/notes\"]');const el=form.querySelector('textarea');el.value='会议纪要已核对';el.dispatchEvent(new Event('input',{bubbles:true}))}");
    await evaluate("document.querySelector('form[action$=\"/notes\"]').requestSubmit()");
    await wait("document.body.textContent.includes('纪要已保存')",'minutes saved');
    const photoPath=path.join(folder,'meeting.png');await fs.writeFile(photoPath,Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6gtcAAAAASUVORK5CYII=','base64'));
    await setFile(photoPath);
    await evaluate("document.querySelector('form[action$=\"/photos\"]').requestSubmit()");
    await wait("document.querySelector('a[href*=\"/meeting-assets/\"]')",'photo saved');
    for(const uid of ['1','2','3']){
      await evaluate(`{const form=[...document.querySelectorAll('form[action$="/attendance"]')].find(f=>f.querySelector('[name=user_id]').value===${JSON.stringify(uid)});form.querySelector('select').value='1';form.requestSubmit()}`);
      await wait("!document.querySelector('form[aria-busy=true]') && document.body.textContent.includes('实际到场已核对')",'attendance saved');
      await go(archiveMeeting+'/affairs');
    }
    await evaluate("{const form=document.querySelector('form[action$=\"/archive\"]');form.querySelector('[name=confirmed]').checked=true;form.requestSubmit()}");
    await wait("document.body.textContent.includes('组会已归档') && !document.querySelector('form[action$=\"/archive\"]')",'checked archive complete');
    await role('student');await go('/history');
    assert.equal(await evaluate("document.body.textContent.includes('测试论文') && document.body.textContent.includes('已阅读的主要方法')"),true);
    await go(literatureReport);
    assert.equal(await evaluate("!document.querySelector('a[href$=\"/report\"]') && document.body.textContent.includes('已阅读的主要方法')"),true);
    checks.push('report-literature-reading-history-and-ended-lock');
    checks.push('minutes-photo-attendance-and-checked-archive-through-ui');
    await screenshot('complete-first-release');

    await role('teacher');await go(archiveMeeting+'/affairs');
    await evaluate("{const form=document.querySelector('input[name=target][value=arrival]').form;form.querySelector('[name=user_id]').value='3';form.querySelector('[name=value]').value='0';form.querySelector('[name=reason]').value='更正实际未到场';form.requestSubmit()}");
    await wait("document.body.textContent.includes('更正实际未到场') && document.body.textContent.includes('缺席 1')",'arrival corrected');
    await evaluate("{const form=document.querySelector('input[name=target][value=leave]').form;form.querySelector('[name=user_id]').value='3';form.querySelector('[name=value]').value='1';form.querySelector('[name=reason]').value='确认会前已口头准假';form.requestSubmit()}");
    await wait("document.body.textContent.includes('确认会前已口头准假') && document.body.textContent.includes('已请假 1')",'leave evidence corrected separately');
    checks.push('archived-arrival-correction-and-separate-prior-leave-evidence');

    // BUG-001: full prior leave records and long unbroken text must stay within the page.
    const longReason='会前准假依据：'+ '长说明'.repeat(80)+'reference_'+ 'x'.repeat(240);
    await evaluate(`{const form=document.querySelector('input[name=target][value=leave]').form;form.querySelector('[name=user_id]').value='3';form.querySelector('[name=value]').value='0';form.querySelector('[name=reason]').value=${JSON.stringify(longReason)};form.requestSubmit()}`);
    await wait("!document.querySelector('form[aria-busy=true]') && document.body.textContent.includes('缺席 1')",'long leave evidence corrected');
    const auditBefore=await evaluate(`fetch('/api'+location.pathname).then(r=>r.json()).then(b=>b.data)`);
    assert(auditBefore.corrections.some(c=>c.target==='leave' && c.old_json.includes('teacher_note')));
    const checkAuditLayout=async (label) => {
      for(const width of [780,624,390]) {
        await send('Emulation.setDeviceMetricsOverride',{width,height:1000,deviceScaleFactor:1,mobile:false});
        await delay(100);
        const metrics=await evaluate(`({width:innerWidth,clientWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,records:[...document.querySelectorAll('.audit-values')].map(el=>({right:el.getBoundingClientRect().right,values:[...el.querySelectorAll('pre')].map(p=>p.textContent)}))})`);
        assert(metrics.records.length>0, label+' must include real audit history');
        assert(metrics.scrollWidth<=metrics.clientWidth, label+' page overflow at '+width+': '+JSON.stringify(metrics));
        assert(metrics.records.every(r=>r.right<=metrics.clientWidth+1), label+' audit outside viewport');
        const expected=label==='corrections'?auditBefore.corrections:changeBefore.changes;
        assert.deepEqual(metrics.records.slice(0,expected.length).map(r=>r.values.map(v=>JSON.parse(v))),expected.map(c=>[JSON.parse(c.old_json),JSON.parse(c.new_json)]),'all original/new values remain readable');
        await fs.writeFile(path.join(folder,label+'-layout-'+width+'.json'),JSON.stringify(metrics,null,2));
        await send('Runtime.evaluate',{expression:"document.querySelector('.audit-values').scrollIntoView({block:'start'})"});
        const image=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await fs.writeFile(path.join(folder,label+'-'+width+'.png'),Buffer.from(image.data,'base64'));
      }
    };
    await checkAuditLayout('corrections');
    assert.deepEqual(await evaluate(`fetch('/api'+location.pathname).then(r=>r.json()).then(b=>b.data)`),auditBefore,'layout checks do not change audit data');
    checks.push('bug-001-correction-history-full-values-no-overflow-780-624-390');
    await go(scheduledMeeting+'/affairs');
    await evaluate(`{const form=document.querySelector('form[action$="/handover"]');form.querySelector('[name=organizer_id]').value='3';form.querySelector('[name=reason]').value=${JSON.stringify(longReason)};form.requestSubmit()}`);
    await wait("!document.querySelector('form[aria-busy=true]') && document.querySelectorAll('.audit-values').length===2",'handover history generated');
    const changeBefore=await evaluate(`fetch('/api'+location.pathname).then(r=>r.json()).then(b=>b.data)`);
    await checkAuditLayout('changes');
    checks.push('bug-001-schedule-handover-history-full-values-no-overflow-780-624-390');

    await fs.writeFile(path.join(folder,'result.json'),JSON.stringify({passed:true,checks},null,2));
    console.log(JSON.stringify({passed:true,checks},null,2));
  } finally {
    if (send && ws?.readyState===WebSocket.OPEN) {
      try { await send('Browser.close'); } catch {}
      ws.close();
    } else browser.kill();
  }
}
main().catch(error=>{console.error(error.stack);process.exitCode=1;});
