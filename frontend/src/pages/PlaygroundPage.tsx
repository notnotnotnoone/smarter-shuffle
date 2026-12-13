import { useMemo } from "react";
import { GalaxyScene } from "../scene/GalaxyScene";
import { generateMockGalaxy } from "../lib/mockGalaxy";
import { initialView } from "../lib/engineView";

// Temporary bare mount (Task 5); replaced by the full playground in Task 8.
export function PlaygroundPage(_props: { onNavigate?: (path: string) => void }) {
  const view = useMemo(() => initialView(generateMockGalaxy({ seed: 1, size: "normal" })), []);
  return <GalaxyScene view={view} frozen={false} follow={false} routeMode={false} onSystemClick={() => {}} />;
}
