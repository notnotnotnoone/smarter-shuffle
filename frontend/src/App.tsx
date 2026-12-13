import React, { useEffect, useState } from "react";
import { LiveGalaxyPage } from "./pages/LiveGalaxyPage";
import { PlaygroundPage } from "./pages/PlaygroundPage";

export const App: React.FC = () => {
  const [path, setPath] = useState<string>(() => window.location.pathname);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = (nextPath: string) => {
    if (nextPath !== window.location.pathname) {
      window.history.pushState({}, "", nextPath);
      setPath(nextPath);
    }
  };

  if (path === "/playground" || path === "/playgrounds") {
    return <PlaygroundPage onNavigate={navigate} />;
  }
  return <LiveGalaxyPage onNavigate={navigate} />;
};
