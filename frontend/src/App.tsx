import { useEffect, useState } from "react";

type ApiStatus = "checking" | "online" | "offline";

const statusLabels: Record<ApiStatus, string> = {
  checking: "Checking API",
  online: "API online",
  offline: "API offline",
};

function App() {
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");

  useEffect(() => {
    const controller = new AbortController();

    fetch("/health", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error("Health check failed");
        }

        const result: { status?: string } = await response.json();
        setApiStatus(result.status === "ok" ? "online" : "offline");
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setApiStatus("offline");
        }
      });

    return () => controller.abort();
  }, []);

  return (
    <main className="page-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="ProvLog home">
          <span className="brand-mark" aria-hidden="true">
            P
          </span>
          ProvLog
        </a>
        <span className={`api-status api-status--${apiStatus}`} role="status">
          <span className="status-dot" aria-hidden="true" />
          {statusLabels[apiStatus]}
        </span>
      </header>

      <section className="hero" aria-labelledby="hero-title">
        <p className="eyebrow">Media provenance, made clear</p>
        <h1 id="hero-title">
          Know what’s
          <br />
          <span>inside your media.</span>
        </h1>
        <p className="hero-copy">
          See the signals behind an image or video, from embedded credentials to
          visible AI marks.
        </p>
      </section>

      <section className="workspace" aria-labelledby="workspace-title">
        <div className="workspace-heading">
          <div>
            <p className="eyebrow">Your workspace</p>
            <h2 id="workspace-title">A clearer picture starts here.</h2>
          </div>
          <span className="phase-label">Phase 1 · App shell</span>
        </div>

        <div className="workspace-content">
          <div className="scan-icon" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <h3>Media analysis is on its way</h3>
          <p>
            ProvLog will help you inspect provenance, metadata, and visual
            markers—all in one place.
          </p>
          <div className="signal-list" aria-label="Signals ProvLog will inspect">
            <span>C2PA</span>
            <span>IPTC &amp; XMP</span>
            <span>AI watermarks</span>
          </div>
        </div>
      </section>

      <footer>
        <span>ProvLog</span>
        <span>Evidence first. Context always.</span>
      </footer>
    </main>
  );
}

export default App;
