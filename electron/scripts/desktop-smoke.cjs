const { spawn } = require('node:child_process');
const { once } = require('node:events');
const net = require('node:net');
const path = require('node:path');
const fs = require('node:fs');

const root = path.resolve(__dirname, '..');
const appCandidates = process.env.COPPERLINE_SMOKE_EXE ? [process.env.COPPERLINE_SMOKE_EXE] : process.platform === 'win32'
  ? [path.join(root, 'release', 'win-unpacked', 'Copperline.exe')]
  : [path.join(root, 'release', `mac-${process.arch}`, 'Copperline.app', 'Contents', 'MacOS', 'Copperline'),
     path.join(root, 'release', 'mac', 'Copperline.app', 'Contents', 'MacOS', 'Copperline')];
const appPath = appCandidates.find(candidate => fs.existsSync(candidate));

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(error => error ? reject(error) : resolve(port));
    });
  });
}

async function waitForPage(port, child) {
  const deadline = Date.now() + 45000;
  let lastError;
  while (Date.now() < deadline) {
    if (child.launchError) throw new Error(`Could not launch packaged app: ${child.launchError.message}`);
    if (child.exitCode !== null) throw new Error(`Packaged app exited early (${child.exitCode})`);
    try {
      const response = await fetch(`http://127.0.0.1:${port}/json/list`);
      const pages = await response.json();
      const page = pages.find(item => item.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch (error) { lastError = error; }
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  throw new Error(`Timed out waiting for packaged app CDP${lastError ? `: ${lastError.message}` : ''}`);
}

async function main() {
  if (!appPath) throw new Error(`Packaged application was not found. Checked: ${appCandidates.join(', ')}`);
  const port = await freePort();
  const userData = path.join(root, 'release', `.smoke-profile-${process.pid}`);
  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  const child = spawn(appPath, [`--remote-debugging-port=${port}`, `--user-data-dir=${userData}`, '--no-first-run'], {
    env, stdio: 'ignore', windowsHide: true
  });
  child.on('error', error => { child.launchError = error; });
  let socket;
  try {
    const wsUrl = await waitForPage(port, child);
    socket = new WebSocket(wsUrl);
    await once(socket, 'open');
    let nextId = 0;
    const pending = new Map();
    socket.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      if (!message.id) return;
      const wait = pending.get(message.id);
      if (!wait) return;
      pending.delete(message.id);
      message.error ? wait.reject(new Error(message.error.message)) : wait.resolve(message.result);
    });
    const cdp = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++nextId;
      pending.set(id, { resolve, reject });
      socket.send(JSON.stringify({ id, method, params }));
      setTimeout(() => { if (pending.delete(id)) reject(new Error(`CDP timed out: ${method}`)); }, 10000).unref();
    });
    await cdp('Runtime.enable');
    await cdp('Page.enable');
    await cdp('Page.handleJavaScriptDialog', { accept: true }).catch(() => {});
    const evaluate = async expression => {
      const result = await cdp('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
      if (result.exceptionDetails) throw new Error(result.exceptionDetails.text || 'UI evaluation failed');
      return result.result.value;
    };
    const waitFor = async (expression, label) => {
      const deadline = Date.now() + 30000;
      while (Date.now() < deadline) {
        if (await evaluate(expression)) return;
        await new Promise(resolve => setTimeout(resolve, 200));
      }
      throw new Error(`Timed out waiting for ${label}`);
    };

    await waitFor("document.querySelectorAll('#ranges button').length >= 5 && document.querySelector('#catalog')", 'dashboard UI');
    await evaluate("document.querySelector('#catalog').click()");
    await waitFor("document.querySelectorAll('#rows .row').length === 100", '100-company catalogue');
    await evaluate("document.querySelector('#favorites-only').checked = true; document.querySelector('#favorites-only').dispatchEvent(new Event('change'))");
    if (await evaluate("document.querySelectorAll('#rows .row').length") !== 2) throw new Error('Favorites filter did not show the two defaults');
    await evaluate("document.querySelector('#favorites-only').checked = false; document.querySelector('#favorites-only').dispatchEvent(new Event('change')); const s=document.querySelector('#search'); s.value='AAPL'; s.dispatchEvent(new Event('input'))");
    if (await evaluate("document.querySelectorAll('#rows .row').length === 1 && document.querySelector('#rows .row').textContent.includes('AAPL')") !== true) throw new Error('Company search did not find AAPL');
    await evaluate("document.querySelector('.close').click()");
    await evaluate("[...document.querySelectorAll('#ranges button')].find(b=>b.textContent.trim()==='3M').click()");
    if (await evaluate("[...document.querySelectorAll('#ranges button')].find(b=>b.textContent.trim()==='3M').classList.contains('active')") !== true) throw new Error('Range control did not activate 3M');
    await evaluate("[...document.querySelectorAll('#ranges button')].find(b=>b.textContent.trim()==='1Y').click()");
    const assets = await evaluate("({logo:document.querySelector('.brand img').complete && document.querySelector('.brand img').naturalWidth>0, turtle:document.querySelector('footer .turtle').complete && document.querySelector('footer .turtle').naturalWidth>0, portrait:document.querySelector('.scout-portrait').complete && document.querySelector('.scout-portrait').naturalWidth>0})");
    if (!assets.logo || !assets.turtle || !assets.portrait) throw new Error('Bundled logo or Scout image did not load');
    await evaluate("document.querySelector('#ask-scout').click()");
    await waitFor("document.querySelector('#scout-facts').textContent.includes('PRICE TRAIL')", 'Scout evidence sections');
    await evaluate("document.querySelector('#question').value='what is beta?'; document.querySelector('#send').click()");
    await waitFor("document.querySelector('#chatlog').textContent.includes('Beta estimates')", 'Scout beta answer');
    console.log('Packaged desktop smoke passed: catalogue, favorites, search, ranges, bundled images, Scout IPC.');
  } finally {
    if (socket && socket.readyState === WebSocket.OPEN) socket.close();
    child.kill();
    await Promise.race([once(child, 'exit').catch(() => {}), new Promise(resolve => setTimeout(resolve, 5000))]);
  }
}

main().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
