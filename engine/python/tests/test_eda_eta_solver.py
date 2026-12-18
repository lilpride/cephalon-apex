"""Tests for EDA & ETA Wiki Ingestor (`archimedea_ingestor.py`) and Weekly Loadout Solver (`eda_eta_solver.py`).

All SQLite databases are created inside pytest `tmp_path` so tests never touch or contend
with `data/db/warframe_master.sqlite`.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from wf_helper.db.master_schema import open_master_db
from wf_helper.ingest.archimedea_ingestor import (
    classify_modifier,
    ingest_archimedea_modifiers,
)
from wf_helper.sim.eda_eta_solver import (
    ArchimedeaWeekRequest,
    solve_archimedea_week,
)

REPO_RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw"


@pytest.fixture(scope="module")
def populated_archimedea_db(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, int]]:
    """Ingest live/cached Warframe Wiki EDA & ETA tables into an isolated tmp_path SQLite DB."""
    db_dir = tmp_path_factory.mktemp("eda_eta_db")
    db_path = db_dir / "test_master.sqlite"
    counts = ingest_archimedea_modifiers(
        db_path=db_path,
        raw_dir=REPO_RAW_DIR,
        force_download=False,
    )

    # Seed realistic `warframes_full`, `weapons_full`, and `showcase_builds` rows for DB-backed lookups
    conn = open_master_db(db_path)
    try:
        conn.executemany(
            """
            INSERT OR REPLACE INTO warframes_full(
                name, is_prime, health_r30, shield_r30, armor, energy_r30,
                survivability_archetype, ability_reliance, energy_hunger,
                playstyle_tags_json, eda_eta_tags_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("Dante", 0, 300, 370, 145, 270, "overguard", "high", "high", '["caster_heavy","overguard"]', '["overguard","status_immune"]'),
                ("Revenant Prime", 1, 370, 820, 135, 215, "invulnerable", "low", "low", '["weapon_platform"]', '["invulnerable","status_immune"]'),
                ("Lavos Prime", 1, 740, 370, 675, 0, "health_tank", "hybrid", "none", '["health_tank","no_energy"]', '["no_energy","status_immune","health_tank"]'),
                ("Hildryn Prime", 1, 290, 1780, 315, 0, "shield_tank", "hybrid", "none", '["shield_tank","no_energy"]', '["no_energy","armor_strip"]'),
                ("Rhino Prime", 1, 370, 455, 290, 150, "overguard", "low", "low", '["weapon_platform"]', '["overguard","archgun_heavy_focus"]'),
                ("Banshee Prime", 1, 370, 370, 135, 265, "shield_gate", "high", "high", '["caster_heavy"]', '["shield_gate","toxin_vulnerable"]'),
                ("Mesa Prime", 1, 465, 270, 105, 190, "shield_gate", "high", "high", '["exalted_weapon"]', '["channeling_ability","stationary"]'),
                ("Wisp Prime", 1, 370, 270, 210, 300, "self_heal", "hybrid", "medium", '["weapon_platform","self_heal"]', '["airborne","defense_protector"]'),
            ],
        )

        conn.executemany(
            """
            INSERT OR REPLACE INTO weapons_full(
                name, slot, weapon_class, shot_type, is_prime, is_adversary, is_incarnon, is_battery,
                ammo_max, crit_chance, crit_multiplier, status_chance, total_damage, base_damage_json,
                eda_eta_tags_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("Torid", "Primary", "Rifle", "Beam", 0, 0, 1, 0, 540, 0.35, 3.0, 0.38, 180.0, '{"toxin": 180.0}', '["incarnon","chaining_beam"]'),
                ("Burston Prime", "Primary", "Rifle", "Hit-Scan", 1, 0, 1, 0, 540, 0.32, 2.8, 0.30, 120.0, '{"slash": 60, "puncture": 40, "impact": 20}', '["incarnon","precision_weakpoint"]'),
                ("Fulmin Prime", "Primary", "Rifle", "Projectile", 1, 0, 0, 1, 0, 0.34, 2.4, 0.16, 500.0, '{"electricity": 400, "impact": 100}', '["battery","infinite_ammo"]'),
                ("Kuva Bramma", "Primary", "Bow", "AoE", 0, 1, 0, 0, 5, 0.35, 2.1, 0.21, 839.0, '{"blast": 600, "impact": 239}', '["ammo_hungry","radial_aoe","non_weakpoint_aoe"]'),
                ("Laetum", "Secondary", "Pistol", "Projectile", 0, 0, 1, 0, 240, 0.22, 2.2, 0.22, 320.0, '{"radiation": 160, "puncture": 160}', '["incarnon","precision_weakpoint"]'),
                ("Tenet Cycron", "Secondary", "Pistol", "Beam", 0, 1, 0, 1, 0, 0.20, 2.0, 0.40, 25.0, '{"heat": 25}', '["battery","chaining_beam","primer"]'),
                ("Stug", "Secondary", "Pistol", "AoE", 0, 0, 0, 0, 210, 0.05, 1.5, 0.10, 75.0, '{"corrosive": 75}', '["low_kpm"]'),
                ("Glaive Prime", "Melee", "Glaive", "Melee", 1, 0, 0, 0, 0, 0.32, 2.4, 0.30, 328.0, '{"slash": 230, "impact": 98}', '["heavy_attack_melee","raw_crit_physical"]'),
                ("Magistar", "Melee", "Hammer", "Melee", 0, 0, 1, 0, 0, 0.36, 2.6, 0.20, 340.0, '{"impact": 270, "slash": 70}', '["incarnon","heavy_slam"]'),
                ("Nami Solo", "Melee", "Machete", "Melee", 0, 0, 1, 0, 0, 0.28, 2.4, 0.34, 290.0, '{"slash": 200, "puncture": 90}', '["incarnon","combo_melee"]'),
            ],
        )

        conn.executemany(
            """
            INSERT OR REPLACE INTO showcase_builds(
                build_id, entity_type, entity_name, archetype, title, tier_rank,
                forma_count, mod_slots_json, arcanes_json, helminth_json,
                archon_shards_json, computed_metrics_json, playstyle_guide
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "wf:revenant_prime:eda_eta",
                    "warframe",
                    "Revenant Prime",
                    "eda_eta",
                    "Immortal Mesmer Roar EDA/ETA Carry",
                    "S+",
                    4,
                    '["Blind Rage","Transient Fortitude","Narrow Minded","Primed Continuity","Mesmer Shield","Rolling Guard","Equilibrium","Augur Secrets"]',
                    '["Molt Augmented","Arcane Energize"]',
                    '{"ability":"Roar","replaces":"Danse Macabre"}',
                    '["5x Crimson Tauforged Ability Strength"]',
                    '{"ehp": 999999, "ability_strength": 3.4}',
                    "Maintain Mesmer Skin charges and Roar for effortless weapon carry.",
                ),
                (
                    "wep:burston_prime:eda_eta",
                    "primary",
                    "Burston Prime",
                    "eda_eta",
                    "Incarnon Weakpoint Shredder (EDA/ETA)",
                    "S+",
                    5,
                    '["Galvanized Chamber","Galvanized Aptitude","Critical Delay","Vital Sense","Gilded Truth","Primed Cryo Rounds","Malignant Force","Hellfire"]',
                    '["Primary Deadhead"]',
                    "{}",
                    "[]",
                    '{"sustained_dps": 4800000}',
                    "Charge Incarnon on headshots and delete weakpoints even under Sealed Armor.",
                ),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    return db_path, counts


def test_wiki_ingestion_populates_all_eda_eta_categories(
    populated_archimedea_db: tuple[Path, dict[str, int]],
) -> None:
    """Verify real Wiki parsing extracts Personal Modifiers, EDA/ETA Deviations, Risk Variables, and Peely Pix."""
    db_path, counts = populated_archimedea_db

    assert counts["personal_modifiers"] >= 25
    assert counts["eda_deviations"] >= 18
    assert counts["eda_risk_variables"] >= 15
    assert counts["eta_deviations"] >= 12
    assert counts["eta_risk_variables"] >= 20
    assert counts["eta_peely_pix"] >= 20
    assert counts["total"] >= 115

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM archimedea_modifiers").fetchall()
        assert len(rows) == counts["total"]

        names = {r["name"] for r in rows}
        required_names = {
            "Ammo Deficit",
            "Powerless",
            "Energy Exhaustion",
            "Gear Embargo",
            "Transference Distortion",
            "Knifestep Syndrome",
            "Abbreviated Abilities",
            "Fractured Armor",
            "Constricted",
            "Secondary Wounds",
            "Untreatable",
            "Sealed Armor",
            "Damage Link",
            "Heavy Warfare",
            "Toxic Tank",
            "Hold Your Breath",
            "Dense Fog",
            "Vampyric Liminus",
            "Bolstered Belligerents",
            "Adaptive Aberrations",
            "Hostile Regeneration",
            "Thick Ice",
            "Vamp Rock",
            "Thermian Plating",
            "Fortified Foes",
            "Miasmite Swarm",
            "Myopic Munitions",
            "Breathless",
            "Argon Combo #2",
        }
        missing = required_names - names
        assert not missing, f"Missing expected Wiki modifiers: {missing}"

        # Ensure clean mwparserfromhell parsing (no leaked MediaWiki templates or wikilinks)
        for r in rows:
            assert 1.0 <= float(r["severity_weight"]) <= 3.0
            for field_name in ("name", "effect_text", "notes"):
                text = str(r[field_name])
                assert "{{" not in text and "}}" not in text, f"Leaked template in {r['modifier_id']}.{field_name}: {text}"
                assert "[[" not in text and "]]" not in text, f"Leaked wikilink in {r['modifier_id']}.{field_name}: {text}"
            tips = json.loads(r["counter_tips_json"])
            assert isinstance(tips, list) and len(tips) >= 1
    finally:
        conn.close()


def test_ingestion_is_idempotent(tmp_path: Path) -> None:
    """Running ingest_archimedea_modifiers twice on the same DB produces identical row counts without duplicates."""
    db_path = tmp_path / "idempotent.sqlite"
    first = ingest_archimedea_modifiers(db_path=db_path, raw_dir=REPO_RAW_DIR, force_download=False)
    second = ingest_archimedea_modifiers(db_path=db_path, raw_dir=REPO_RAW_DIR, force_download=False)
    assert first == second

    conn = sqlite3.connect(str(db_path))
    try:
        total_rows = conn.execute("SELECT COUNT(*) FROM archimedea_modifiers").fetchone()[0]
        assert total_rows == first["total"]
    finally:
        conn.close()


def test_eda_scenario_ammo_deficit_sealed_armor_powerless_vampyric_liminus(
    populated_archimedea_db: tuple[Path, dict[str, int]],
) -> None:
    """EDA week with Ammo Deficit, Powerless, Sealed Armor, and Vampyric Liminus."""
    db_path, _ = populated_archimedea_db
    req = ArchimedeaWeekRequest(
        mode="EDA",
        warframes=["Banshee Prime", "Lavos Prime", "Dante"],
        primaries=["Kuva Bramma", "Torid", "Burston Prime"],
        secondaries=["Stug", "Tenet Cycron", "Laetum"],
        melees=["Skana", "Nami Solo", "Glaive Prime"],
        personal_modifiers=["Ammo Deficit", "Powerless", "Energy Exhaustion", "Transference Distortion"],
        deviations=["Sealed Armor", "Damage Link"],
        risk_variables=["Vampyric Liminus", "Bolstered Belligerents"],
        mission_types=["Exterminate", "Disruption", "Assassination"],
        allow_one_flex_slot=True,
    )
    res = solve_archimedea_week(db_path, req)

    assert res["mode"] == "EDA"
    assert res["recommended_peely_pix"] == []  # Peely Pix are ETA-only

    # Primary: Burston Prime (Incarnon + precision weakpoint) must beat Torid (chaining penalized by Sealed Armor)
    # and crush Kuva Bramma (ammo-hungry + non-weakpoint AoE)
    primaries = res["ranked_candidates"]["primaries"]
    assert primaries[0]["name"] == "Burston Prime"
    assert primaries[-1]["name"] == "Kuva Bramma"
    assert primaries[0]["score"] > primaries[1]["score"] > primaries[2]["score"]
    assert primaries[0]["recommended_build"] is not None
    assert primaries[0]["recommended_build"]["build_id"] == "wep:burston_prime:eda_eta"

    # Secondary: Laetum (Incarnon weakpoint + Secondary Fortifier vs Bolstered Belligerents) must win over Stug
    secondaries = res["ranked_candidates"]["secondaries"]
    assert secondaries[0]["name"] == "Laetum"
    assert secondaries[-1]["name"] == "Stug"

    # Warframe: Lavos Prime (no energy + high EHP during Powerless + no Overguard weakness vs Vampyric Liminus)
    # must decisively beat Banshee Prime (shield-gate caster wrecked by Powerless + Energy Exhaustion)
    warframes = res["ranked_candidates"]["warframes"]
    assert warframes[0]["name"] == "Lavos Prime"
    assert warframes[-1]["name"] == "Banshee Prime"

    # Verify transparent +/- reason deltas exist for active modifiers
    bramma_reasons = " | ".join(primaries[-1]["reasons"])
    assert "[Ammo Deficit]" in bramma_reasons
    assert "[Sealed Armor]" in bramma_reasons
    assert "-" in bramma_reasons

    # Verify Vampyric Liminus explicitly penalized Dante's Overguard
    dante_entry = next(w for w in warframes if w["name"] == "Dante")
    assert any("[Vampyric Liminus]" in r and r.startswith("-") for r in dante_entry["reasons"])

    # Verify checklist is deduplicated and excludes Peely Pix in EDA mode
    checklist = res["modifier_counter_checklist"]
    assert len(checklist) >= 5
    tips_lower = [c["tip"].lower() for c in checklist]
    assert len(tips_lower) == len(set(tips_lower))
    assert not any("peely pix" in c["category"].lower() for c in checklist)
    assert any("secondary fortifier" in t for t in tips_lower)


def test_eta_scenario_toxic_tank_hold_your_breath_dense_fog_heavy_warfare(
    populated_archimedea_db: tuple[Path, dict[str, int]],
) -> None:
    """ETA week with Toxin hazards + Heavy Warfare triggers Breathless & Wakeup Call Peely Pix."""
    db_path, _ = populated_archimedea_db
    req = ArchimedeaWeekRequest(
        mode="ETA",
        warframes=["Banshee Prime", "Rhino Prime", "Revenant Prime"],
        primaries=["Kuva Bramma", "Fulmin Prime", "Torid"],
        secondaries=["Stug", "Tenet Cycron", "Laetum"],
        melees=["Skana", "Magistar", "Glaive Prime"],
        personal_modifiers=["Ammo Deficit", "Abbreviated Abilities", "Knifestep Syndrome", "Gear Embargo"],
        deviations=["Hold Your Breath", "Toxic Tank", "Vamp Rock"],
        risk_variables=["Dense Fog", "Heavy Warfare", "Miasmite Swarm"],
        mission_types=["Hell-Scrub", "Defense", "Assassination"],
        allow_one_flex_slot=True,
    )
    res = solve_archimedea_week(db_path, req)

    assert res["mode"] == "ETA"
    assert "Scaldra" in res["faction_focus"]

    # Revenant Prime or Rhino Prime (immune to Toxin + Heavy Warfare Archgun buff) must beat Banshee Prime
    warframes = res["ranked_candidates"]["warframes"]
    assert warframes[0]["name"] in {"Revenant Prime", "Rhino Prime"}
    assert warframes[-1]["name"] == "Banshee Prime"

    # Peely Pix recommendations MUST include Breathless (Toxin/Gas immunity) and Wakeup Call (Thermian RPG for Heavy Warfare)
    pix_names = [p["name"] for p in res["recommended_peely_pix"]]
    assert 1 <= len(pix_names) <= 3
    assert "Breathless" in pix_names
    assert "Wakeup Call" in pix_names

    # Checklist must call out Archgun prep for Heavy Warfare and Breathless for Toxin hazards
    all_tips = " ".join(c["tip"].lower() for c in res["modifier_counter_checklist"])
    assert "archgun" in all_tips or "mausolon" in all_tips
    assert "breathless" in all_tips


def test_eta_peely_pix_respects_transference_distortion_and_defense_vamp_rock(
    populated_archimedea_db: tuple[Path, dict[str, int]],
) -> None:
    """Under Transference Distortion, Vintage Tech is penalized while Burgerfest/Argon Combo #2/Slippery Customer shine."""
    db_path, _ = populated_archimedea_db
    req = ArchimedeaWeekRequest(
        mode="ETA",
        warframes=["Lavos Prime", "Dante", "Wisp Prime"],
        primaries=["Burston Prime", "Fulmin Prime", "Torid"],
        secondaries=["Laetum", "Tenet Cycron", "Stug"],
        melees=["Glaive Prime", "Magistar", "Nami Solo"],
        personal_modifiers=["Transference Distortion", "Ammo Deficit", "Energy Exhaustion"],
        deviations=["Sealed Armor", "Vamp Rock", "Noise Suppression"],
        risk_variables=["Heavy Warfare"],
        mission_types=["Exterminate", "Defense", "Assassination"],
        allow_one_flex_slot=True,
    )
    res = solve_archimedea_week(db_path, req)
    pix_names = [p["name"] for p in res["recommended_peely_pix"]]
    assert "Vintage Tech" not in pix_names
    assert any(n in pix_names for n in ("Argon Combo #2", "Burgerfest", "Wakeup Call"))


def test_flex_slot_replaces_weak_warframe_when_roll_is_poor(
    populated_archimedea_db: tuple[Path, dict[str, int]],
) -> None:
    """When all 3 rolled Warframes are fragile/poorly matched and weapons are strong, 1-Flex-Slot swaps Warframe."""
    db_path, _ = populated_archimedea_db
    req = ArchimedeaWeekRequest(
        mode="ETA",
        warframes=["Banshee Prime", "Limbo", "Loki"],
        primaries=["Burston Prime", "Torid", "Fulmin Prime"],
        secondaries=["Laetum", "Tenet Cycron", "Dual Toxocyst"],
        melees=["Glaive Prime", "Magistar", "Nami Solo"],
        personal_modifiers=["Knifestep Syndrome", "Fractured Armor"],
        deviations=["Toxic Tank", "Hold Your Breath"],
        risk_variables=["Dense Fog"],
        mission_types=["Hell-Scrub", "Assassination"],
        allow_one_flex_slot=True,
    )
    res = solve_archimedea_week(db_path, req)
    flex = res["flex_slot_recommendation"]

    assert flex["enabled"] is True
    assert flex["strategy"] == "replace_warframe"
    assert flex["target"] == "Warframe"
    assert flex["replacement"] in {"Dante", "Revenant Prime", "Lavos Prime", "Wisp Prime", "Rhino Prime", "Kullervo"}
    assert flex["estimated_gain"] > 15.0


def test_flex_slot_disables_harsh_personal_modifier_when_loadout_is_already_meta(
    populated_archimedea_db: tuple[Path, dict[str, int]],
) -> None:
    """When all 4 rolled slots already contain S+ carries, 1-Flex-Slot disables the harshest Personal Modifier."""
    db_path, _ = populated_archimedea_db
    req = ArchimedeaWeekRequest(
        mode="EDA",
        warframes=["Revenant Prime", "Dante", "Wisp Prime"],
        primaries=["Burston Prime", "Torid", "Phenmor"],
        secondaries=["Laetum", "Dual Toxocyst", "Furis"],
        melees=["Glaive Prime", "Magistar", "Nami Solo"],
        personal_modifiers=["Powerless", "Transference Distortion", "Energy Exhaustion", "Ammo Deficit"],
        deviations=["Sealed Armor"],
        risk_variables=["Bolstered Belligerents"],
        mission_types=["Exterminate", "Disruption", "Assassination"],
        allow_one_flex_slot=True,
    )
    res = solve_archimedea_week(db_path, req)
    flex = res["flex_slot_recommendation"]

    assert flex["enabled"] is True
    assert flex["strategy"] == "disable_personal_modifier"
    assert flex["target"] in {"Powerless", "Transference Distortion", "Energy Exhaustion"}
    assert flex["replacement"] is None
    assert flex["estimated_gain"] > 10.0


def test_flex_slot_disabled_returns_full_8_of_8(
    populated_archimedea_db: tuple[Path, dict[str, int]],
) -> None:
    """Setting allow_one_flex_slot=False locks in the full 8/8 restricted loadout."""
    db_path, _ = populated_archimedea_db
    req = ArchimedeaWeekRequest(
        mode="EDA",
        warframes=["Banshee Prime", "Limbo", "Loki"],
        primaries=["Torid", "Burston Prime", "Kuva Bramma"],
        secondaries=["Laetum", "Stug", "Tenet Cycron"],
        melees=["Glaive Prime", "Skana", "Nami Solo"],
        personal_modifiers=["Powerless"],
        deviations=["Sealed Armor"],
        risk_variables=["Hostile Regeneration"],
        mission_types=["Exterminate"],
        allow_one_flex_slot=False,
    )
    res = solve_archimedea_week(db_path, req)
    flex = res["flex_slot_recommendation"]

    assert flex["enabled"] is False
    assert flex["strategy"] == "full_8_of_8"
    assert flex["estimated_gain"] == 0.0


def test_graceful_handling_of_unknown_items_and_custom_modifiers(tmp_path: Path) -> None:
    """Solver never crashes on an empty DB, unknown custom weapon/frame names, or historical modifiers."""
    empty_db = tmp_path / "empty_master.sqlite"
    open_master_db(empty_db).close()

    req = ArchimedeaWeekRequest(
        mode="EDA",
        warframes=["Unknown Frame Prime", "BrandNewFrame", "TennoProto"],
        primaries=["Kuva Prototype Cannon", "MK1-Mystery", "Custom Rifle"],
        secondaries=["Tenet Mystery Pistol", "Sidearm X", "Sidearm Y"],
        melees=["Custom Glaive", "Mystery Blade", "Heavy Stick"],
        personal_modifiers=["Exposure Curse", "Brand New Energy Drain Hazard"],
        deviations=["Custom Weakpoint Shield"],
        risk_variables=["Overguard Overdrive"],
        mission_types=["Assassination"],
        allow_one_flex_slot=True,
    )
    res = solve_archimedea_week(empty_db, req)

    assert res["best_restricted_loadout"]["warframe"]["found_in_db"] is False
    assert res["best_restricted_loadout"]["primary"]["name"] == "Kuva Prototype Cannon"
    assert len(res["ranked_candidates"]["warframes"]) == 3
    assert len(res["modifier_counter_checklist"]) >= 3

    # Verify fallback keyword classifier works cleanly on unseen modifiers
    cls = classify_modifier("Mystery Toxin Fog", "risk_variable", "Inflicts heavy Toxin damage over time")
    assert "toxin_vulnerable" in cls.penalizes_tags
    assert "overguard" in cls.favors_tags
    assert 1.0 <= cls.severity_weight <= 3.0
