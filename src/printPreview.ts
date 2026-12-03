import PrintPreviewWindow from "./lib/components/PrintPreviewWindow.svelte";
import "./index.css";

new PrintPreviewWindow({ target: document.getElementById("app")! });
