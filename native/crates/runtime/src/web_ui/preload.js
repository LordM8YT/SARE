// Runs in every page before its own scripts, and gives it the two functions
// that pages made for FiveM look for.
const { contextBridge, ipcRenderer } = require('electron')
const name = ipcRenderer.sendSync('resource')
if (name !== null) {
  contextBridge.executeInMainWorld({
    func: resource => {
      window.GetParentResourceName = () => resource
      window.invokeNative = () => {}
    },
    args: [name]
  })
}
