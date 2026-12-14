// Modo de la app. `api` (por defecto): sesión, estaciones, predicciones y cargas vienen del
// backend FastAPI. `demo`: todo en el navegador (auth simulada y resultados del notebook); lo usan
// las pruebas E2E y sirve para mostrar la interfaz sin levantar el backend.
export const MODO_API = import.meta.env.VITE_MODO !== 'demo'
