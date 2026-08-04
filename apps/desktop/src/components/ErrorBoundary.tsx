import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props { children: ReactNode }
interface State { error: Error | null }

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Unhandled UI error", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="page">
          <div className="callout error" role="alert">
            <strong>Something went wrong in the interface.</strong>
            <p className="small dim">{this.state.error.message}</p>
            <button className="primary" onClick={() => window.location.reload()}>
              Reload workspace
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
