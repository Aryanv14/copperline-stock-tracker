const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('copperline', {
  call: (method, params) => ipcRenderer.invoke('api', method, params),
  export: files => ipcRenderer.invoke('export', files)
});
