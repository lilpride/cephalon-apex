import { useCallback, useEffect, useState } from "react";

export interface SyncedSeTarget {
  weeklySeTarget: number;
  currentSe: number;
  featuredRewardName: string;
  featuredRewardCost: number;
  allWeeklyCapMaxCost: number;
  updatedUtc: string;
}

export const SE_TARGET_STORAGE_KEY = "cephalon_apex_se_target_v1";
export const SE_TARGET_UPDATED_EVENT = "wf-se-target-updated";

const DEFAULT_SE_TARGET: SyncedSeTarget = {
  weeklySeTarget: 170,
  currentSe: 200,
  featuredRewardName: "30,000 Endo",
  featuredRewardCost: 150,
  allWeeklyCapMaxCost: 920,
  updatedUtc: "",
};

export function loadSyncedSeTarget(): SyncedSeTarget {
  if (typeof window === "undefined") return { ...DEFAULT_SE_TARGET };
  try {
    const raw = window.localStorage.getItem(SE_TARGET_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_SE_TARGET };
    const parsed = JSON.parse(raw) as Partial<SyncedSeTarget>;
    return {
      weeklySeTarget:
        typeof parsed.weeklySeTarget === "number" && Number.isFinite(parsed.weeklySeTarget) && parsed.weeklySeTarget >= 0
          ? Math.round(parsed.weeklySeTarget)
          : DEFAULT_SE_TARGET.weeklySeTarget,
      currentSe:
        typeof parsed.currentSe === "number" && Number.isFinite(parsed.currentSe) && parsed.currentSe >= 0
          ? Math.round(parsed.currentSe)
          : DEFAULT_SE_TARGET.currentSe,
      featuredRewardName:
        typeof parsed.featuredRewardName === "string" && parsed.featuredRewardName
          ? parsed.featuredRewardName
          : DEFAULT_SE_TARGET.featuredRewardName,
      featuredRewardCost:
        typeof parsed.featuredRewardCost === "number" && Number.isFinite(parsed.featuredRewardCost)
          ? Math.round(parsed.featuredRewardCost)
          : DEFAULT_SE_TARGET.featuredRewardCost,
      allWeeklyCapMaxCost:
        typeof parsed.allWeeklyCapMaxCost === "number" && Number.isFinite(parsed.allWeeklyCapMaxCost)
          ? Math.round(parsed.allWeeklyCapMaxCost)
          : DEFAULT_SE_TARGET.allWeeklyCapMaxCost,
      updatedUtc: typeof parsed.updatedUtc === "string" ? parsed.updatedUtc : "",
    };
  } catch {
    return { ...DEFAULT_SE_TARGET };
  }
}

export function saveSyncedSeTarget(partial: Partial<SyncedSeTarget>): SyncedSeTarget {
  const prev = loadSyncedSeTarget();
  const next: SyncedSeTarget = {
    ...prev,
    ...partial,
    updatedUtc: new Date().toISOString(),
  };
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(SE_TARGET_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
    window.dispatchEvent(new CustomEvent<SyncedSeTarget>(SE_TARGET_UPDATED_EVENT, { detail: next }));
  }
  return next;
}

export function useSyncedSeTarget() {
  const [seTarget, setSeTarget] = useState<SyncedSeTarget>(() => loadSyncedSeTarget());

  useEffect(() => {
    const sync = () => setSeTarget(loadSyncedSeTarget());
    window.addEventListener(SE_TARGET_UPDATED_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(SE_TARGET_UPDATED_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const update = useCallback((partial: Partial<SyncedSeTarget>) => {
    const saved = saveSyncedSeTarget(partial);
    setSeTarget(saved);
    return saved;
  }, []);

  return { seTarget, update };
}
