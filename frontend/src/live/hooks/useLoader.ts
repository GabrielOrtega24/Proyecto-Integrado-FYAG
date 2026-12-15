import { useEffect, useState } from "react";

interface LoaderState<T> {
  data: T | null;
  loading: boolean;
  error: string;
}

/**
 * Carga asíncrona mínima para las secciones de la ficha de obra: guarda el
 * resultado, expone el error sin romper el resto de la pantalla y permite
 * reintentar. `key` identifica el recurso (por ejemplo, el id de la obra).
 */
export default function useLoader<T>(load: () => Promise<T>, key: string) {
  const [state, setState] = useState<LoaderState<T>>({ data: null, loading: true, error: "" });
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    setState((current) => ({ ...current, loading: true, error: "" }));
    void load()
      .then((data) => {
        if (active) setState({ data, loading: false, error: "" });
      })
      .catch((reason: Error) => {
        if (active) setState((current) => ({ ...current, loading: false, error: reason.message }));
      });
    return () => {
      active = false;
    };
    // `load` se recrea en cada render; la identidad del recurso es `key`.
  }, [key, revision]);

  return { ...state, retry: () => setRevision((value) => value + 1) };
}
