import React from 'react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: error?.message || 'An unexpected rendering error occurred.',
    }
  }

  componentDidCatch(error) {
    // Keep console visibility without breaking the fallback screen.
    if (typeof console !== 'undefined' && console.error) {
      console.error('ErrorBoundary caught:', error)
    }
  }

  handleReload = () => {
    if (typeof window !== 'undefined') {
      window.location.reload()
    }
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children
    }

    return (
      <main
        role="alert"
        style={{
          minHeight: '100vh',
          display: 'grid',
          placeItems: 'center',
          padding: '32px',
          background: '#114131',
          color: '#080806',
          fontFamily: "'IBM Plex Sans', system-ui, -apple-system, sans-serif",
        }}
      >
        <section
          style={{
            maxWidth: '540px',
            width: '100%',
            background: '#fbf4e6',
            border: '2px solid #080806',
            boxShadow: '10px 10px 0 rgba(0, 0, 0, 0.72)',
            padding: '28px 32px',
          }}
        >
          <h1
            style={{
              margin: 0,
              fontFamily: "'IBM Plex Mono', ui-monospace, monospace",
              fontSize: '20px',
              letterSpacing: '0.08em',
              textTransform: 'uppercase',
            }}
          >
            Something went wrong
          </h1>
          <p style={{ margin: '14px 0 0', fontSize: '16px', lineHeight: 1.5 }}>
            BriefReady hit an unexpected error while drawing this page. Your pasted text is not stored on the
            server.
          </p>
          {this.state.message ? (
            <p
              style={{
                margin: '10px 0 0',
                fontFamily: "'IBM Plex Mono', ui-monospace, monospace",
                fontSize: '13px',
                color: 'rgba(23, 23, 18, 0.72)',
                wordBreak: 'break-word',
              }}
            >
              {this.state.message}
            </p>
          ) : null}
          <button
            type="button"
            onClick={this.handleReload}
            style={{
              marginTop: '20px',
              background: '#123d2b',
              color: '#fbf4e6',
              border: 0,
              fontFamily: "'IBM Plex Mono', ui-monospace, monospace",
              fontSize: '15px',
              fontWeight: 600,
              letterSpacing: '0.1em',
              textTransform: 'uppercase',
              padding: '12px 20px',
              cursor: 'pointer',
            }}
          >
            Reload page
          </button>
        </section>
      </main>
    )
  }
}
