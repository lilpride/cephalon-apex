import { useCallback, useEffect, useState } from "react";

export type NetworkPreference = "online" | "offline";

export const NETWORK_MODE_STORAGE_KEY = "cephalon_apex_net_mode_v1";
export const NETWORK_MODE_CHANGED_EVENT = "wf-network-mode-changed";

export function getNetworkPreference(): NetworkPreference {
  if (typeof window === "undefined") return "offline";
  try {
    const saved = window.localStorage.getItem(NETWORK_MODE_STORAGE_KEY);
    if (saved === "online" || saved === "offline") {
      return saved;
    }
    if (window.location.protocol === "file:") return "offline";
    return typeof navigator !== "undefined" && navigator.onLine === false ? "offline" : "online";
  } catch {
    return "offline";
  }
}

export function setNetworkPreference(pref: NetworkPreference): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(NETWORK_MODE_STORAGE_KEY, pref);
  } catch {
    // Ignore storage quota / private mode restrictions
  }
  window.dispatchEvent(new CustomEvent<NetworkPreference>(NETWORK_MODE_CHANGED_EVENT, { detail: pref }));
}

export function isOnlineAllowed(): boolean {
  return getNetworkPreference() === "online";
}

export function useNetworkMode() {
  const [mode, setModeState] = useState<NetworkPreference>(() => getNetworkPreference());

  useEffect(() => {
    const onChange = () => setModeState(getNetworkPreference());
    window.addEventListener(NETWORK_MODE_CHANGED_EVENT, onChange);
    window.addEventListener("storage", onChange);
    return () => {
      window.removeEventListener(NETWORK_MODE_CHANGED_EVENT, onChange);
      window.removeEventListener("storage", onChange);
    };
  }, []);

  const setMode = useCallback((next: NetworkPreference) => {
    setNetworkPreference(next);
    setModeState(next);
  }, []);

  const toggle = useCallback(() => {
    const next: NetworkPreference = getNetworkPreference() === "online" ? "offline" : "online";
    setNetworkPreference(next);
    setModeState(next);
  }, []);

  return {
    mode,
    isOnline: mode === "online",
    setMode,
    toggle,
  };
}
