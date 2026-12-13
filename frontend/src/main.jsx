import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import { VoiceProvider } from './voice.jsx'
import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import './styles.css'
import { installMotion } from './motion.js'
import { installHoverRing } from './hoverRing.js'

installMotion()
installHoverRing()

createRoot(document.getElementById('root')).render(
  <VoiceProvider>
    <App />
  </VoiceProvider>,
)

// Chrome offers installing once, early; keep the offer for the Install button in Settings.
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault()
  window.__whosaidInstall = e
  window.dispatchEvent(new Event('whosaid-installable'))
})
window.addEventListener('appinstalled', () => { window.__whosaidInstall = null; window.dispatchEvent(new Event('whosaid-installable')) })

// Installable app + screens that open offline (production builds only; needs https or localhost).
if ('serviceWorker' in navigator && import.meta.env.PROD && window.isSecureContext) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}))
}
