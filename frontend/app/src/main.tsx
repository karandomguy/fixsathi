import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { DemoSplit, Hub } from "./hub";
import "./style.css";

// One built app, three pages: "/" hub, "/demo/<job>" split screen, "/j/<job>" technician phone.
function Page() {
  const demo = location.pathname.match(/^\/demo\/([^/]+)/);
  if (demo) return <DemoSplit jobId={decodeURIComponent(demo[1])} />;
  if (location.pathname === "/" || location.pathname === "") return <Hub />;
  return <App />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Page />
  </StrictMode>,
);
