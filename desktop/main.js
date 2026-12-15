const { app, BrowserWindow, dialog } = require('electron');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const http = require('http');

let windowRef;
const desktopVersion = require('./package.json').version;
const bundledProjectDir = path.join(process.resourcesPath, 'project');
const projectDir = path.join(app.getPath('userData'), 'project');
const isWin = process.platform === 'win32';
const docker = isWin ? 'docker.exe' : 'docker';

function run(command, args, cwd) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd, windowsHide: true, shell: false });
    let output = '';
    child.stdout?.on('data', d => output += d.toString());
    child.stderr?.on('data', d => output += d.toString());
    child.on('error', reject);
    child.on('close', code => code === 0 ? resolve(output) : reject(new Error(output || `${command} exited ${code}`)));
  });
}
function reachable(url) {
  return new Promise(resolve => {
    const req = http.get(url, res => { res.resume(); resolve(res.statusCode >= 200 && res.statusCode < 500); });
    req.setTimeout(1800, () => { req.destroy(); resolve(false); });
    req.on('error', () => resolve(false));
  });
}
async function waitForApp() {
  for (let i = 0; i < 180; i++) {
    if (await reachable('http://127.0.0.1:3000')) return true;
    await new Promise(r => setTimeout(r, 2000));
  }
  return false;
}
async function boot() {
  const versionFile = path.join(projectDir, '.dentiq-version');
  const installedVersion = fs.existsSync(versionFile) ? fs.readFileSync(versionFile, 'utf8').trim() : null;
  if (!fs.existsSync(projectDir) || installedVersion !== desktopVersion) {
    if (!fs.existsSync(bundledProjectDir)) throw new Error('Bundled application files are missing. Reinstall Dentiq.');
    const oldEnv = path.join(projectDir, 'backend', '.env');
    const savedEnv = fs.existsSync(oldEnv) ? fs.readFileSync(oldEnv) : null;
    fs.rmSync(projectDir, { recursive: true, force: true });
    fs.mkdirSync(path.dirname(projectDir), { recursive: true });
    fs.cpSync(bundledProjectDir, projectDir, { recursive: true, filter: source => {
      const normalized = source.split(path.sep).join('/');
      return !normalized.includes('/.git/') && !normalized.includes('/node_modules/') && !normalized.includes('/.next/');
    }});
    if (savedEnv) fs.writeFileSync(path.join(projectDir, 'backend', '.env'), savedEnv);
    fs.writeFileSync(versionFile, desktopVersion, 'utf8');
  }
  const envFile = path.join(projectDir, 'backend', '.env');
  if (!fs.existsSync(envFile)) fs.copyFileSync(path.join(projectDir, 'backend', '.env.example'), envFile);
  await run(docker, ['info'], projectDir);
  // Compose starts the local Ollama service and pulls both models on first run.
  await run(docker, ['compose', 'up', '-d', '--build'], projectDir);
  const ready = await waitForApp();
  if (!ready) throw new Error('Dentiq did not start in time. Check Docker Desktop and run `docker compose logs` in the bundled project folder.');
}
function createWindow() {
  windowRef = new BrowserWindow({ width: 1440, height: 940, minWidth: 1050, minHeight: 700,
    backgroundColor: '#080d18', title: 'Dentiq — Dental Intelligence',
    webPreferences: { contextIsolation: true, nodeIntegration: false } });
  windowRef.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(`
    <html><body style="margin:0;background:#080d18;color:#e8eef8;font:15px Segoe UI, sans-serif;display:grid;place-items:center;height:100vh">
    <div style="text-align:center;max-width:520px;padding:36px"><div style="font-size:38px;font-weight:700;letter-spacing:-1px">dentiq<span style="color:#42d6c3">.</span></div>
    <p style="color:#9baac0">Preparing your clinical workspace…</p><div style="height:4px;background:#1b293b;border-radius:8px;overflow:hidden"><div style="height:100%;width:40%;background:#42d6c3;animation:p 1.4s infinite alternate"></div></div>
    <style>@keyframes p{to{width:95%}}</style><p style="font-size:12px;color:#71829a">First launch may take several minutes while services are built.</p></div></body></html>`));
}
app.whenReady().then(async () => {
  createWindow();
  try { await boot(); await windowRef.loadURL('http://127.0.0.1:3000'); }
  catch (error) { dialog.showMessageBox(windowRef, { type: 'error', title: 'Dentiq startup failed', message: 'Could not start Dentiq', detail: `${error.message}\n\nMake sure Docker Desktop is installed and running. The first launch downloads the local AI models.` }); }
});
app.on('before-quit', () => { /* Keep containers running so startup is fast next time. */ });
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
