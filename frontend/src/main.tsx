import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router'
import { App } from './App'
import { Pie } from './componentes/Pie'
import './estilos.css'
import { crearQueryClient } from './sesion/sesion'

async function iniciarMocks() {
  // `npm run dev` usa mocks; `npm run dev:api` y el build van contra el backend.
  if (import.meta.env.DEV && import.meta.env.MODE !== 'api') {
    const { worker } = await import('./mocks/browser')
    // quiet: MSW no escribe en consola las respuestas interceptadas.
    await worker.start({ quiet: true })
  }
}

await iniciarMocks()

const queryClient = crearQueryClient()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      {/* HashRouter: con assets relativos, recargar una ruta anidada sigue funcionando. */}
      <HashRouter>
        <App />
        <Pie />
      </HashRouter>
    </QueryClientProvider>
  </StrictMode>,
)
