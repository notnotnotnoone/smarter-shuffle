import { useEffect, useState } from "react";

const GRACE_MS = 3000;

/** Shown when the live socket stays down: says what is wrong and the exact command to fix it. */
export function BackendOffline({ reconnecting }: { reconnecting: boolean }) {
  const [show, setShow] = useState(false);
  useEffect(() => {
    if (!reconnecting) {
      setShow(false);
      return;
    }
    const id = window.setTimeout(() => setShow(true), GRACE_MS);
    return () => window.clearTimeout(id);
  }, [reconnecting]);

  if (!show) return null;
  return (
    <section className="panel offline-card" role="alert">
      <h2 className="caps">Can't reach the Smarter Shuffle server</h2>
      <p>The galaxy is frozen because nothing is answering on port 27182. In the project folder, run:</p>
      <pre>python start.py</pre>
      <p className="dim">
        On Windows you can double-click <code>Start.bat</code> instead. This page reconnects by itself, so no
        refresh is needed.
      </p>
    </section>
  );
}
