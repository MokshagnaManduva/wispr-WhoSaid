import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import { VoiceProvider } from './voice.jsx'
import './styles.css'

createRoot(document.getElementById('root')).render(
  <VoiceProvider>
    <App />
  </VoiceProvider>,
)
