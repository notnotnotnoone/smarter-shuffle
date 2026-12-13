import { Component, type ReactNode } from "react";

/** If the 3D renderer fails (blocked GPU, lost context, render error), show a message instead of a blank page. */
export class SceneBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(_error: unknown) {
    return { failed: true };
  }

  render() {
    if (this.state.failed) return <p className="no-webgl">This needs WebGL to draw the galaxy.</p>;
    return this.props.children;
  }
}
