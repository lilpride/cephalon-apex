//! Offline zero-latency Warframe damage, armor-cap, crit-tier & Monte Carlo TTK simulator
//! Compiles to native Rust and wasm32-unknown-unknown via `wasm-pack`.

use serde::{Deserialize, Serialize};
use wasm_bindgen::prelude::*;

/// Post-Jade Shadows NPC armor DR (capped at 2700 = 90% DR for standard enemies).
#[wasm_bindgen]
pub fn enemy_armor_dr(net_armor: f64) -> f64 {
    if net_armor <= 0.0 {
        0.0
    } else if net_armor <= 2700.0 {
        0.90 * (net_armor / 2700.0).sqrt()
    } else {
        net_armor / (net_armor + 300.0)
    }
}

/// Exact expected critical multiplier across arbitrary crit tiers.
#[wasm_bindgen]
pub fn expected_crit_mult(crit_chance: f64, crit_damage: f64) -> f64 {
    if crit_chance <= 0.0 {
        return 1.0;
    }
    let low_tier = crit_chance.floor();
    let high_prob = crit_chance - low_tier;
    let low_mult = 1.0 + low_tier * (crit_damage - 1.0);
    let high_mult = 1.0 + (low_tier + 1.0) * (crit_damage - 1.0);
    (1.0 - high_prob) * low_mult + high_prob * high_mult
}

#[derive(Debug, Clone, Deserialize)]
pub struct MonteCarloInput {
    pub base_damage: f64,
    pub base_bucket_mult: f64,
    pub gunco_mult: f64,
    pub elem_mult: f64,
    pub multishot: f64,
    pub fire_rate: f64,
    pub crit_chance: f64,
    pub crit_damage: f64,
    pub status_chance: f64,
    pub slash_weight: f64,
    pub viral_weight: f64,
    pub corrosive_weight: f64,
    pub heat_weight: f64,
    pub hunter_munitions: bool,
    pub faction_mult: f64,
    pub enemy_health: f64,
    pub enemy_armor: f64,
    pub max_corrosive_stacks: u32,
    pub trials: u32,
    pub seed: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct MonteCarloResult {
    pub trials: u32,
    pub mean_ttk_sec: f64,
    pub p50_ttk_sec: f64,
    pub p95_ttk_sec: f64,
    pub mean_shots_to_kill: f64,
    pub avg_final_viral_stacks: f64,
    pub avg_final_corrosive_stacks: f64,
}

struct XorShift64 {
    state: u64,
}

impl XorShift64 {
    fn new(seed: u64) -> Self {
        Self {
            state: if seed == 0 { 0x9E37_79B9_7F4A_7C15 } else { seed },
        }
    }

    #[inline]
    fn next_u64(&mut self) -> u64 {
        let mut x = self.state;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.state = x;
        x.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }

    #[inline]
    fn next_f64(&mut self) -> f64 {
        ((self.next_u64() >> 11) as f64) * (1.0 / ((1u64 << 53) as f64))
    }
}

fn viral_mult(stacks: u32) -> f64 {
    if stacks == 0 {
        1.0
    } else {
        2.0 + 0.25 * (stacks.min(10) - 1) as f64
    }
}

fn corrosive_strip(stacks: u32, max_stacks: u32) -> f64 {
    let s = stacks.min(max_stacks.min(14));
    if s == 0 {
        0.0
    } else if s >= 14 {
        1.0
    } else {
        (0.26 + 0.06 * (s - 1) as f64).min(1.0)
    }
}

pub fn run_monte_carlo_ttk(cfg: &MonteCarloInput) -> MonteCarloResult {
    let trials = cfg.trials.clamp(10, 50_000);
    let mut rng = XorShift64::new(cfg.seed);
    let mut ttks: Vec<f64> = Vec::with_capacity(trials as usize);
    let mut total_shots: f64 = 0.0;
    let mut total_viral: f64 = 0.0;
    let mut total_corr: f64 = 0.0;

    let dt = 1.0 / cfg.fire_rate.max(0.1);

    for _ in 0..trials {
        let mut hp = cfg.enemy_health;
        let mut viral_stacks: u32 = 0;
        let mut corr_stacks: u32 = 0;
        let mut heat_active = false;
        let mut slash_dps_pool: f64 = 0.0;
        let mut heat_dps_pool: f64 = 0.0;
        let mut shots: u32 = 0;

        while hp > 0.0 && shots < 5000 {
            shots += 1;
            let pellets_base = cfg.multishot.floor() as u32;
            let extra_pellet = if rng.next_f64() < (cfg.multishot - pellets_base as f64) { 1 } else { 0 };
            let pellets = pellets_base + extra_pellet;

            let corr_s = corrosive_strip(corr_stacks, cfg.max_corrosive_stacks);
            let heat_s = if heat_active { 0.50 } else { 0.0 };
            let eff_armor = cfg.enemy_armor * (1.0 - corr_s) * (1.0 - heat_s);
            let dr = enemy_armor_dr(eff_armor);
            let v_mult = viral_mult(viral_stacks);

            for _ in 0..pellets {
                // Roll crit tier
                let low_t = cfg.crit_chance.floor();
                let tier = if rng.next_f64() < (cfg.crit_chance - low_t) {
                    low_t + 1.0
                } else {
                    low_t
                };
                let c_mult = 1.0 + tier * (cfg.crit_damage - 1.0);

                let direct = cfg.base_damage
                    * cfg.base_bucket_mult
                    * cfg.gunco_mult
                    * cfg.elem_mult
                    * c_mult
                    * cfg.faction_mult
                    * (1.0 - dr)
                    * v_mult;
                hp -= direct;

                // Roll status procs (supports >100% status chance)
                let guaranteed_procs = cfg.status_chance.floor() as u32;
                let extra_proc = if rng.next_f64() < (cfg.status_chance - guaranteed_procs as f64) { 1 } else { 0 };
                for _ in 0..(guaranteed_procs + extra_proc) {
                    let r = rng.next_f64();
                    if r < cfg.viral_weight {
                        viral_stacks = (viral_stacks + 1).min(10);
                    } else if r < cfg.viral_weight + cfg.corrosive_weight {
                        corr_stacks = (corr_stacks + 1).min(cfg.max_corrosive_stacks.min(14));
                    } else if r < cfg.viral_weight + cfg.corrosive_weight + cfg.slash_weight {
                        let tick = 0.35
                            * cfg.base_damage
                            * cfg.base_bucket_mult
                            * cfg.gunco_mult
                            * c_mult
                            * cfg.faction_mult
                            * cfg.faction_mult;
                        slash_dps_pool += tick;
                    } else if r < cfg.viral_weight + cfg.corrosive_weight + cfg.slash_weight + cfg.heat_weight {
                        heat_active = true;
                        let tick = 0.50
                            * cfg.base_damage
                            * cfg.base_bucket_mult
                            * cfg.gunco_mult
                            * c_mult
                            * cfg.faction_mult
                            * cfg.faction_mult;
                        heat_dps_pool += tick;
                    }
                }

                // Hunter Munitions 30% bleed on any crit
                if cfg.hunter_munitions && tier >= 1.0 && rng.next_f64() < 0.30 {
                    let tick = 0.35
                        * cfg.base_damage
                        * cfg.base_bucket_mult
                        * cfg.gunco_mult
                        * c_mult
                        * cfg.faction_mult
                        * cfg.faction_mult;
                    slash_dps_pool += tick;
                }
            }

            // Apply DoT damage over dt (Slash bypasses armor; Heat mitigated by armor)
            let dot_damage = (slash_dps_pool * v_mult + heat_dps_pool * (1.0 - dr) * v_mult) * dt;
            hp -= dot_damage;
        }

        ttks.push(shots as f64 * dt);
        total_shots += shots as f64;
        total_viral += viral_stacks as f64;
        total_corr += corr_stacks as f64;
    }

    ttks.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = ttks.len() as f64;
    let mean_ttk = ttks.iter().sum::<f64>() / n;
    let p50 = ttks[(ttks.len() / 2).min(ttks.len() - 1)];
    let p95 = ttks[((ttks.len() as f64 * 0.95) as usize).min(ttks.len() - 1)];

    MonteCarloResult {
        trials,
        mean_ttk_sec: (mean_ttk * 1000.0).round() / 1000.0,
        p50_ttk_sec: (p50 * 1000.0).round() / 1000.0,
        p95_ttk_sec: (p95 * 1000.0).round() / 1000.0,
        mean_shots_to_kill: (total_shots / n * 100.0).round() / 100.0,
        avg_final_viral_stacks: (total_viral / n * 100.0).round() / 100.0,
        avg_final_corrosive_stacks: (total_corr / n * 100.0).round() / 100.0,
    }
}

/// WASM-exported JSON entrypoint for zero-latency browser Monte Carlo TTK simulation.
#[wasm_bindgen]
pub fn simulate_monte_carlo_json(input_json: &str) -> String {
    match serde_json::from_str::<MonteCarloInput>(input_json) {
        Ok(cfg) => {
            let res = run_monte_carlo_ttk(&cfg);
            serde_json::to_string(&res).unwrap_or_else(|e| format!("{{\"error\":\"{}\"}}", e))
        }
        Err(e) => format!("{{\"error\":\"{}\"}}", e),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn verifies_armor_cap_and_crit_tiers() {
        assert!((enemy_armor_dr(2700.0) - 0.90).abs() < 1e-9);
        assert!((expected_crit_mult(1.5, 4.0) - 5.5).abs() < 1e-9);
    }

    #[test]
    fn verifies_monte_carlo_ttk_simulation() {
        let cfg = MonteCarloInput {
            base_damage: 100.0,
            base_bucket_mult: 4.6,
            gunco_mult: 4.2,
            elem_mult: 2.2,
            multishot: 3.3,
            fire_rate: 10.0,
            crit_chance: 1.2,
            crit_damage: 4.4,
            status_chance: 0.7,
            slash_weight: 0.25,
            viral_weight: 0.35,
            corrosive_weight: 0.0,
            heat_weight: 0.25,
            hunter_munitions: true,
            faction_mult: 1.55,
            enemy_health: 145_000.0,
            enemy_armor: 2700.0,
            max_corrosive_stacks: 10,
            trials: 500,
            seed: 42,
        };
        let res = run_monte_carlo_ttk(&cfg);
        assert!(res.mean_ttk_sec > 0.0 && res.mean_ttk_sec < 5.0);
        assert!(res.p95_ttk_sec >= res.p50_ttk_sec);
    }
}
