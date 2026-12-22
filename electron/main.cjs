const { app, BrowserWindow, ipcMain, dialog } = require('electron');
const { spawn } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');

let python;
function backend() {
  if (python && !python.killed) return python;
  const root = app.isPackaged ? path.join(process.resourcesPath, 'python') : path.resolve(__dirname, '..');
  const bundled = path.join(process.resourcesPath, 'python-runtime', process.platform === 'win32' ? 'python.exe' : 'bin/python3');
  const frozenService = path.join(process.resourcesPath, 'python-runtime', process.platform === 'win32' ? 'copperline-service.exe' : 'copperline-service');
  const frozen = app.isPackaged && fs.existsSync(frozenService);
  const localPython = path.resolve(__dirname, '..', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  const exe = frozen ? frozenService : fs.existsSync(localPython) ? localPython : process.platform === 'win32' ? 'python' : 'python3';
  python = spawn(exe, frozen ? [] : ['-u', path.join(root, 'service.py')], { cwd: root, windowsHide: true });
  python.stderr.on('data', d => console.error('[Copperline service]', String(d)));
  python.on('error', err => { for (const x of pending.values()) x.reject(err); pending.clear(); });
  return python;
}

function createWindow() {
  const win = new BrowserWindow({ width: 1440, height: 1000, minWidth: 1060, minHeight: 720,
    title: 'Copperline | Stock comparison', backgroundColor: '#10151d',
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false } });
  win.loadFile(path.join(__dirname, 'index.html'));
}
app.whenReady().then(() => { backend(); createWindow(); app.on('activate', () => { if (!BrowserWindow.getAllWindows().length) createWindow(); }); });
app.on('before-quit', () => python?.kill());
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });

let buffer = '', pending = new Map(), id = 0;
function request(method, params={}) { return new Promise((resolve, reject) => {
  const p = backend(); const req = ++id; pending.set(req, {resolve,reject});
  const timer=setTimeout(()=>{if(pending.delete(req))reject(new Error(`Data service timed out: ${method}`));},60000);
  p.stdin.write(JSON.stringify({id:req,method,params})+'\n', err=>{if(err){clearTimeout(timer);pending.delete(req);reject(err);}});
}); }
function readLines(child) { child.stdout.on('data', chunk => { buffer += chunk; let i; while ((i=buffer.indexOf('\n'))>=0) {
  const line=buffer.slice(0,i); buffer=buffer.slice(i+1); try { const msg=JSON.parse(line), wait=pending.get(msg.id); if(wait){pending.delete(msg.id);msg.error?wait.reject(new Error(msg.error)):wait.resolve(msg.result);} } catch(e){console.error('[Copperline service output]',line,e);} }
}); }
const originalBackend = backend;
backend = function(){ const p=originalBackend(); if(!p._reading){p._reading=true;readLines(p);p.on('exit',()=>{for(const x of pending.values())x.reject(new Error('Copperline data service exited'));pending.clear();});} return p; };
ipcMain.handle('api', (_e, method, params) => request(method, params));
ipcMain.handle('export', async (_e, files) => { const {canceled,filePath}=await dialog.showSaveDialog({title:'Save Copperline report',defaultPath:'copperline-report.txt',filters:[{name:'Text report',extensions:['txt']}]}); if(canceled||!filePath)return false; fs.writeFileSync(filePath,files.report,'utf8'); fs.writeFileSync(filePath.replace(/\.txt$/,'')+'-metrics.csv',files.csv,'utf8'); return true; });
