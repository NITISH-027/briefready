import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import Landing from './landing/Landing.jsx'
import ErrorBoundary from './components/ErrorBoundary.jsx'
import './styles.css'
import './screens/desk.css'

/* Routing: "/" is the landing page, "/app" is the tool itself. The tool reads
   ?example=1 to replay the recorded bakery run, which is what the landing's
   "see it on a real request" link uses. */
const path = window.location.pathname.replace(/\/+$/, '')
const isTool = path === '/app' || path.startsWith('/app/')

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorBoundary>{isTool ? <App /> : <Landing />}</ErrorBoundary>
  </React.StrictMode>,
)
