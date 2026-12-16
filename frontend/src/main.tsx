import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";
import { NewVersionBanner } from "./components/NewVersionBanner";
import { installStaleChunkReload } from "./lib/staleChunk";

installStaleChunkReload();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
    <NewVersionBanner />
  </React.StrictMode>,
);
