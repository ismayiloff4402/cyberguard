"use client";

import { createContext, useContext } from "react";
import type { KeyedMutator } from "swr";
import { useApi } from "@/lib/api";
import type { Me } from "@/lib/types";

interface MeContextValue {
  me: Me | undefined;
  error: Error | undefined;
  isLoading: boolean;
  refresh: KeyedMutator<Me>;
}

const MeContext = createContext<MeContextValue | null>(null);

export function MeProvider({ children }: { children: React.ReactNode }) {
  const { data, error, isLoading, mutate } = useApi<Me>("/me");
  return <MeContext.Provider value={{ me: data, error, isLoading, refresh: mutate }}>{children}</MeContext.Provider>;
}

export function useMe(): MeContextValue {
  const ctx = useContext(MeContext);
  if (!ctx) throw new Error("useMe must be used inside MeProvider");
  return ctx;
}
