/* Optional browser regression: Node 24 + installed Edge; isolated test accounts only. */
const fs = require('node:fs/promises');
const path = require('node:path');
const { spawn } = require('node:child_process');
const assert = require('node:assert/strict');

async function main() {
  const folder = path.resolve('artifacts/feedback-browser');
  const env = JSON.parse(await fs.readFile(path.join(folder, 'environment.json'), 'utf8'));
  const port = 9229;
  let occupied = false;
  try { await fetch(`http://127.0.0.1:${port}/json/version`); occupied = true; } catch {}
  if (occupied) throw new Error('9229 is occupied; do not connect to another browser.');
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
      throw new Error('Timed out: '+label);
    };
    const go = async route => {
      await send('Page.navigate',{url:env.base_url+route});
      await wait(`location.pathname===${JSON.stringify(route)} && document.readyState==='complete' && document.documentElement.clientWidth>0`,route);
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
      await wait("location.pathname==='/' && document.querySelector('.account')",'login');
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
    await go('/login');
    await screenshot('login-clean');
    assert.equal(await evaluate("!!document.querySelector('.login-intro,footer,.sidebar-bottom')"),false);
    assert.equal(await evaluate("[document.body,...document.querySelectorAll('.login-layout,.login-card')].every(el=>getComputedStyle(el).backgroundColor==='rgb(255, 255, 255)')"),true);
    checks.push('clean-login');
    assert.equal(await evaluate("[...document.querySelectorAll('.auth-university-logo,.university-motto')].every(el=>el.complete && el.naturalWidth>0) && document.querySelectorAll('.auth-university-logo,.university-motto').length===2"),true);
    await go('/register');
    await wait("[...document.querySelectorAll('.auth-university-logo,.university-motto')].every(el=>el.complete && el.naturalWidth>0)",'register images');
    assert.equal(await evaluate("[...document.querySelectorAll('.auth-university-logo,.university-motto')].every(el=>el.complete && el.naturalWidth>0)"),true);
    await screenshot('register-branded');
    await login('student');
    await wait("document.querySelector('.university-logo').naturalWidth===273",'header image');
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});
    assert.equal(await evaluate("document.documentElement.scrollWidth<=innerWidth"),true);
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
    checks.push('university-assets-and-narrow-header');
    await screenshot('dashboard-clean');
    assert.equal(await evaluate("[document.body,...document.querySelectorAll('.sidebar,.card,.stat,th,.badge')].every(el=>getComputedStyle(el).backgroundColor==='rgb(255, 255, 255)')"),true);
    await go('/meetings/2/report');
    await evaluate("document.querySelector('[name=title]').value='浏览器保留测试'; document.querySelector('[name=progress]').value='失败后仍保留的进展'; document.querySelector('[name=shared]').checked=true;");
    await setFile(env.bad_file);
    await evaluate("document.querySelector('form[enctype]').requestSubmit()");
    await wait("document.querySelector('.form-feedback')?.textContent.includes('附件内容与文件格式不符')",'upload error');
    await preservedReport();
    checks.push('invalid-upload-keeps-text-checkbox-file');
    await screenshot('report-error-preserved');
    await evaluate("document.querySelector('form[enctype] [name=csrf_token]').value='bad'; document.querySelector('form[enctype]').requestSubmit()");
    await wait("document.querySelector('.form-feedback')?.textContent.includes('页面校验已更新')",'CSRF recovery');
    await preservedReport();
    checks.push('csrf-error-keeps-fields-and-refreshes-token');
    await send('Network.enable');
    await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:-1,uploadThroughput:-1});
    await evaluate("document.querySelector('form[enctype]').requestSubmit()");
    await wait("document.querySelector('.form-feedback')?.textContent.includes('连接异常')",'offline preservation');
    await preservedReport();
    await send('Network.emulateNetworkConditions',{offline:false,latency:0,downloadThroughput:-1,uploadThroughput:-1});
    checks.push('network-failure-keeps-fields');
    await setFile(env.valid_file);
    await evaluate("document.querySelector('form[enctype]').requestSubmit()");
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
    checks.push('result-error-preserves-text-and-submit-button-action');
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
