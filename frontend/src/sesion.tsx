import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, cerrarSesion, fijarToken, hayToken, iniciarSesion, renovarSesion, type Perfil } from './api';

interface ContextoSesion {
  perfil: Perfil | null;
  cargando: boolean;
  ingresar: (email: string, password: string) => Promise<void>;
  salir: () => Promise<void>;
  refrescar: () => Promise<void>;
  tiene: (scope: string) => boolean;
}

const Contexto = createContext<ContextoSesion | null>(null);

export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [perfil, setPerfil] = useState<Perfil | null>(null);
  const [cargando, setCargando] = useState(true);

  const cargarPerfil = useCallback(async () => {
    setPerfil(await api<Perfil>('/cuenta'));
  }, []);

  const refrescar = useCallback(async () => {
    try {
      const token = await renovarSesion();
      fijarToken(token.access_token);
      await cargarPerfil();
    } catch {
      fijarToken(null);
      setPerfil(null);
    }
  }, [cargarPerfil]);

  useEffect(() => {
    // Al abrir la app se intenta recuperar la sesión con la cookie de refresh.
    refrescar().finally(() => setCargando(false));
    // El access token dura 15 min: se renueva cada 12.
    const intervalo = window.setInterval(() => {
      if (hayToken()) void refrescar();
    }, 12 * 60 * 1000);
    return () => window.clearInterval(intervalo);
  }, [refrescar]);

  const ingresar = async (email: string, password: string) => {
    const token = await iniciarSesion(email, password);
    fijarToken(token.access_token);
    await cargarPerfil();
  };

  const salir = async () => {
    await cerrarSesion().catch(() => undefined);
    fijarToken(null);
    setPerfil(null);
  };

  const tiene = (scope: string) => perfil?.scopes.includes(scope) ?? false;

  return (
    <Contexto.Provider value={{ perfil, cargando, ingresar, salir, refrescar, tiene }}>{children}</Contexto.Provider>
  );
}

export function useSesion(): ContextoSesion {
  const valor = useContext(Contexto);
  if (!valor) throw new Error('useSesion fuera de ProveedorSesion');
  return valor;
}
