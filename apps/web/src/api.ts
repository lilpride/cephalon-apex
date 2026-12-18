/**
 * Dual-mode client for Cephalon Apex:
 *  - Automatically detects local PC FastAPI daemon (`/api/health` probe with 900ms timeout).
 *  - Falls back seamlessly to 100% standalone browser execution via `offlineEngine.ts`
 *    (Zero backend server required — works on Laptop, iPhone, Android, GitHub Pages, AirDrop).
 *  - Lazy-loads compiled Rust/WASM Monte Carlo TTK simulator in both modes.
 */

import { handleOfflineGet, handleOfflinePost, handleOfflinePut } from "./offlineEngine";

export type RuntimeMode = "pc_daemon" | "standalone_offline";

const API_BASE = "";

let detectedMode: RuntimeMode | null = null;
let probePromise: Promise<RuntimeMode> | null = null;

async function probeDaemon(): Promise<RuntimeMode> {
  if (typeof window !== "undefined" && window.location.protocol === "file:") {
    detectedMode = "standalone_offline";
    return detectedMode;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 900);
  try {
    const res = await fetch(`${API_BASE}/api/health`, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    const contentType = res.headers.get("content-type") || "";
    if (res.ok && contentType.includes("application/json")) {
      const json = (await res.json()) as { status?: string; mode?: string };
      if (json && json.status === "ok" && json.mode !== "standalone_offline") {
        detectedMode = "pc_daemon";
        return detectedMode;
      }
    }
  } catch {
    // Timeout or connection refused -> standalone offline mode
  } finally {
    clearTimeout(timer);
  }

  detectedMode = "standalone_offline";
  return detectedMode;
}

export function getRuntimeMode(): RuntimeMode {
  return detectedMode ?? "standalone_offline";
}

export async function detectRuntimeMode(forceReprobe = false): Promise<RuntimeMode> {
  if (detectedMode && !forceReprobe) {
    return detectedMode;
  }
  if (!probePromise || forceReprobe) {
    probePromise = probeDaemon();
  }
  return probePromise;
}

export async function apiGet<T>(path: string): Promise<T> {
  const mode = await detectRuntimeMode();
  if (mode === "pc_daemon") {
    try {
      const res = await fetch(`${API_BASE}${path}`);
      if (res.ok) {
        const ct = res.headers.get("content-type") || "";
        if (ct.includes("application/json")) {
          const data = (await res.json()) as T;
          if (path === "/api/health" && data && typeof data === "object" && !("mode" in data)) {
            return { ...(data as Record<string, unknown>), mode: "pc_daemon" } as T;
          }
          return data;
        }
      }
      if (res.status !== 404 && res.status !== 405 && res.status < 500) {
        throw new Error(`HTTP ${res.status}: ${await res.text()}`);
      }
    } catch (err) {
      if (err instanceof Error && err.message.startsWith("HTTP 4")) {
        throw err;
      }
      // Network failure or missing endpoint on daemon -> fall back cleanly to offlineEngine
    }
  }
  return (await handleOfflineGet(path)) as T;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const mode = await detectRuntimeMode();
  if (mode === "pc_daemon") {
    try {
      const res = await fetch(`${API_BASE}${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (res.ok) {
        return (await res.json()) as T;
      }
      if (res.status !== 404 && res.status !== 405 && res.status < 500) {
        throw new Error(`HTTP ${res.status}: ${await res.text()}`);
      }
    } catch (err) {
      if (err instanceof Error && err.message.startsWith("HTTP 4")) {
        throw err;
      }
      // Fall back to offlineEngine (e.g. if daemon doesn't expose /api/calc/melee yet or disconnected)
    }
  }
  return (await handleOfflinePost(path, body)) as T;
}

export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  const mode = await detectRuntimeMode();
  if (mode === "pc_daemon") {
    try {
      const res = await fetch(`${API_BASE}${path}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (res.ok) {
        return (await res.json()) as T;
      }
      if (res.status !== 404 && res.status !== 405 && res.status < 500) {
        throw new Error(`HTTP ${res.status}: ${await res.text()}`);
      }
    } catch (err) {
      if (err instanceof Error && err.message.startsWith("HTTP 4")) {
        throw err;
      }
    }
  }
  return (await handleOfflinePut(path, body)) as T;
}

export interface WasmMonteCarloInput {
  base_damage: number;
  base_bucket_mult: number;
  gunco_mult: number;
  elem_mult: number;
  multishot: number;
  fire_rate: number;
  crit_chance: number;
  crit_damage: number;
  status_chance: number;
  slash_weight: number;
  viral_weight: number;
  corrosive_weight: number;
  heat_weight: number;
  hunter_munitions: boolean;
  faction_mult: number;
  enemy_health: number;
  enemy_armor: number;
  max_corrosive_stacks: number;
  trials: number;
  seed: number;
}

export interface WasmMonteCarloResult {
  trials: number;
  mean_ttk_sec: number;
  p50_ttk_sec: number;
  p95_ttk_sec: number;
  mean_shots_to_kill: number;
  avg_final_viral_stacks: number;
  avg_final_corrosive_stacks: number;
  elapsed_ms?: number;
}

let wasmReady: Promise<typeof import("./wasm/wf_damage_sim")> | null = null;

export async function runWasmMonteCarlo(input: WasmMonteCarloInput): Promise<WasmMonteCarloResult> {
  if (!wasmReady) {
    wasmReady = (async () => {
      const mod = await import("./wasm/wf_damage_sim");
      await mod.default();
      return mod;
    })();
  }
  const mod = await wasmReady;
  const t0 = performance.now();
  const raw = mod.simulate_monte_carlo_json(JSON.stringify(input));
  const parsed = JSON.parse(raw) as WasmMonteCarloResult & { error?: string };
  if (parsed.error) {
    throw new Error(parsed.error);
  }
  parsed.elapsed_ms = Math.round((performance.now() - t0) * 100) / 100;
  return parsed;
}
