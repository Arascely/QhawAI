// Selector del modelo de predicción (ADR-37). Árbol de decisión para todos; Random Forest solo
// para planes con la capacidad modelo_mejor (Agricultor Pro y Empresa). En los demás se ve
// bloqueado, igual que la capa satelital del mapa. El backend vuelve a validar el plan.
import { useEffect, useState } from 'react'
import { mensajeApi, useSesion } from '../auth/SesionContext'
import { tieneModeloMejor } from '../auth/planes'
import { cargarModeloMejor, EVENTO_DATOS } from '../backend/datosApi'
import { MODO_API } from '../config'
import { hayModeloMejor, ranuraActiva, usarRanura, type RanuraModelo } from '../data/fuente'
import { Icon } from '../Visuals'

const OPCIONES: { ranura: RanuraModelo; nombre: string }[] = [
  { ranura: 'estandar', nombre: 'Árbol de decisión' },
  { ranura: 'mejor', nombre: 'Random Forest' },
]

const redibujar = () => window.dispatchEvent(new Event(EVENTO_DATOS))

export function SelectorModelo() {
  const { usuario } = useSesion()
  const permitido = MODO_API && tieneModeloMejor(usuario?.plan)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const actual = ranuraActiva()

  // Si la sesión cambia a un plan sin acceso, se vuelve al árbol.
  useEffect(() => {
    if (!permitido && ranuraActiva() === 'mejor') {
      usarRanura('estandar')
      redibujar()
    }
  }, [permitido])

  async function elegir(ranura: RanuraModelo) {
    if (ranura === actual || ocupado) return
    setError('')
    if (ranura === 'mejor' && !hayModeloMejor()) {
      setOcupado(true)
      try {
        await cargarModeloMejor()
      } catch (e) {
        setError(mensajeApi(e, 'No se pudo leer el pronóstico del Random Forest.'))
        setOcupado(false)
        return
      }
    }
    usarRanura(ranura)
    redibujar()
  }

  const nota = MODO_API ? 'Random Forest: disponible en Agricultor Pro y Empresa' : 'Random Forest: solo con el backend'
  return (
    <div className="selector-modelo">
      <span className="selector-modelo-titulo" id="titulo-selector-modelo"><Icon name="layers" size={16} />Modelo de predicción</span>
      <div className="selector-modelo-opciones" role="group" aria-labelledby="titulo-selector-modelo">
        {OPCIONES.map(o => {
          const bloqueado = o.ranura === 'mejor' && !permitido
          return (
            <button key={o.ranura} type="button" aria-pressed={actual === o.ranura} disabled={bloqueado || ocupado}
              title={bloqueado ? nota : `Ver el pronóstico del ${o.nombre.toLowerCase()}`} onClick={() => elegir(o.ranura)}>
              <Icon name={bloqueado ? 'lock' : o.ranura === 'mejor' ? 'award' : 'spark'} size={15} />{o.nombre}
            </button>
          )
        })}
      </div>
      {ocupado && <span className="muted" role="status">Leyendo el pronóstico…</span>}
      {!permitido && <span className="selector-modelo-nota"><Icon name="lock" size={13} />{nota}</span>}
      {error && <span className="selector-modelo-error" role="alert">{error}</span>}
    </div>
  )
}
