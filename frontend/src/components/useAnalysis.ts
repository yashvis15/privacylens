import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { Analysis, Meta } from "../types";

export function useMeta() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.meta().then(setMeta).catch((e: Error) => setError(e.message));
  }, []);
  return { meta, error };
}

export function useAnalysis(id: string | undefined) {
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    if (!id) return;
    try {
      setAnalysis(await api.analysis(id));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);
  useEffect(() => {
    reload();
  }, [reload]);
  return { analysis, setAnalysis, error, reload };
}
