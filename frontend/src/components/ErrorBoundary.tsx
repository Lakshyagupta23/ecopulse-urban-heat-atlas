import { Component, type ErrorInfo, type ReactNode } from 'react';

interface State {
  hasError: boolean;
  message: string;
}

export default class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || 'Unexpected UI error.' };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('EcoPulse UI boundary caught error:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="loading-screen">
          <div>
            <h2>Something went wrong</h2>
            <p>{this.state.message}</p>
            <button type="button" className="btn-primary" onClick={() => window.location.reload()}>
              Reload EcoPulse
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
