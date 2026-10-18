// Preload — the only bridge into the renderer. It exposes just the resolved
// backend URL so the UI's IPC client knows where localhost FastAPI is listening.
// contextIsolation keeps the renderer sandboxed (no Node in React).
const { contextBridge, ipcRenderer } = require("electron");

const BACKEND_PORT = process.env.RXPHARMA_PORT || "8765";
contextBridge.exposeInMainWorld("RXPHARMA_API", `http://127.0.0.1:${BACKEND_PORT}`);
contextBridge.exposeInMainWorld("RXPHARMA_PRINTER", {
	list: () => ipcRenderer.invoke("rxpharma:printers"),
	print: jobId => ipcRenderer.invoke("rxpharma:print", jobId),
	test: (settings, mode) => ipcRenderer.invoke("rxpharma:test-print", settings, mode),
});
// The headset's play/pause button, relayed by the shell while the pharmacy window has focus.
contextBridge.exposeInMainWorld("RXPHARMA_VOICE", {
	onToggle: callback => {
		const listener = () => callback();
		ipcRenderer.on("rxpharma:voice-toggle", listener);
		return () => ipcRenderer.removeListener("rxpharma:voice-toggle", listener);
	},
});
