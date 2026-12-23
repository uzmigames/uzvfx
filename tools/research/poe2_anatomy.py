"""Anatomy of Path of Exile 2 effects by kind of effect: how a projectile, a slam, a slash or a torch is composed.

Second half of the measured reference of UzVFX (the first is poe2_fx_survey.py, whose readers and rules it follows): it
writes only counts, shares and percentiles. No file name, texture, mesh, curve or parameter value of the game is written.

    E:/UzmiGames/Assets3D/Tools/poe2-viewer/.venv/Scripts/python tools/research/poe2_anatomy.py --out <file.json>
"""
import argparse
import collections
import json
import os
import re
import sys

from poe2_fx_survey import pct, share

SPELLS, ENVIRONMENT = "metadata/effects/spells/", ("metadata/effects/environment/", "metadata/particles/enviro_effects/", "metadata/terrain/")
KINDS = {  # by the name of the skill folder; the first match wins, folders that match none are counted apart
    "slash_and_strike": r"slash|strike|lacerate|cyclone|eviscerate|claws|stab|whirl|combo|jab|palm|blades?$|perforate|reap",
    "slam": r"slam|earthshatter|hammer|sunder|fissure|aftershock|anvil|leap|stampede|jaggedshockwave",
    "beam_and_channel": r"beam|_arc$|tendrils|incinerate|flamebreath|electricspit|link|manadrain|siphon|rod",
    "storm_and_ground": r"storm|rain|tornado|volcano|wall|grd_zones|ground|zone|domain|vortex|field|eye_of|consecrate",
    "nova_and_explosion": r"nova|blast|burst|explo|comet|bomb|detonat|erupt|hexblast|grenade|conviction|snap|discharge",
    "projectile": r"ball|bolt|frostbolt|spark|arrow|shot|spear|darts|shard|volley|salvo|throw|orb|magma|knives|fusillade",
    "aura_and_buff": r"aura|herald|buff|mantra|banner|reservation|archon|charge|surge|infusion|warcr|armour|shield",
}
ENV = {
    "fire_and_embers": r"fire|torch|brazier|candle|ember|flame|lava|magma", "smoke_fog_dust": r"smoke|fog|mist|dust|sand|ash|steam|cloud",
    "water": r"water|rain|splash|drip|wave|river|ocean|foam", "magic": r"portal|shrine|glyph|rune|ritual|altar|magic|energy|breach",
}
PHASES = {
    "cast_or_charge": r"cast|charge|start|activate|windup|channel|muzzle|onact|buildup", "travel": r"proj|travel|flight|trail|missile",
    "impact": r"impact|hit|explo|slam|shatter|detonat|burst|land", "persist": r"loop|idle|aoe|grd|ground|aura|buff|zone|pulse", "end": r"end|death|remove|fade|expire|dissip",
}
BLEND = {
    "Additive": "additive", "Addablend": "additive_with_cover", "PremultipliedAlphaBlend": "additive_with_cover", "DownScaledAddablend": "additive_with_cover",
    "AlphaBlend": "alpha", "AlphaBlendNoGI": "alpha", "DownScaledAlphaBlend": "alpha", "ForegroundAlphaBlend": "alpha", "NoZWriteAlphaBlend": "alpha",
    "Shimmer": "distortion_or_blur", "AlphaTest": "solid", "AlphaTestNoGI": "solid", "AlphaTestWithShadow": "solid", "Opaque": "solid",
    "OpaqueNoShadow": "solid", "GBufferSurfaces": "solid", "Multiplicitive": "darken", "MultiplicitiveBlend": "darken", "Subtractive": "darken",
}


def average(curve):
    points = (curve or {}).get("points") or []
    return sum(p.get("value") or 0 for p in points) / len(points) if points else 0


def alive(e):
    """Particles an emitter keeps alive, by its own counting rule; None when the rule is an expression."""
    kind = e.get("count_type")
    if e.get("particles_count"):
        return e["particles_count"], "fixed"
    if e.get("particles_count_max"):
        return ((e.get("particles_count_min") or 0) + e["particles_count_max"]) / 2, "random range"
    if e.get("particles_per_second"):
        return average(e["particles_per_second"]) * ((e.get("particle_duration_min") or 0) + (e.get("particle_duration_max") or 0)) / 2, "rate"
    return None, "expression" if kind == "Expression" else "unknown"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--viewer", default=r"E:/UzmiGames/Assets3D/Tools/poe2-viewer")
    ap.add_argument("--game", default=r"E:/SteamLibrary/steamapps/common/Path of Exile 2")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    sys.path.insert(0, a.viewer)
    from poe2view.bundles import GameFS
    from poe2view.effects import _split
    from poe2view.formats import parse_mat, text
    fs = GameFS(a.game, os.path.join(a.viewer, "cache"))
    mats, graphs = {}, {}

    def mat(path):
        path = (path or "").lower()
        if path not in mats:
            try:
                mats[path] = parse_mat(text(fs.read(path)))
            except (FileNotFoundError, ValueError, KeyError):
                mats[path] = None
        return mats[path]

    def blend(material):
        """The first graph of the material that overrides the blend mode decides it."""
        for g in material["graphs"]:
            g = g.lower()
            if g not in graphs:
                try:
                    found = re.search(r'"overriden_blend_mode"\s*:\s*"(\w+)"', text(fs.read(g)))
                except (FileNotFoundError, ValueError):
                    found = None
                graphs[g] = found.group(1) if found else None
            if graphs[g]:
                return graphs[g]
        return None

    def kind_of(path):
        if path.startswith(SPELLS):
            folder = path[len(SPELLS):].split("/")[0]
            if folder in ("monsters_effects", "ascendancy_classes", "supports", "npc", "mana_void", "hit_and_blood"):
                return None
            return next((k for k, rx in KINDS.items() if re.search(rx, folder)), "other_spells")
        if path.startswith(ENVIRONMENT):
            name = path.rsplit("/", 1)[-1]
            return "env_" + next((k for k, rx in ENV.items() if re.search(rx, name)), "other")
        return None

    files = collections.defaultdict(list)
    for p in fs.paths:
        if p.endswith(".pet"):
            k = kind_of(p)
            if k:
                files[k].append(p)
    files["all_player_spells"] = [p for k, v in files.items() if not k.startswith("env_") for p in v]
    files["all_environment"] = [p for k, v in files.items() if k.startswith("env_") for p in v]

    report = {"source": "Path of Exile 2, local install, aggregated", "kinds": {}}
    for kind, paths in sorted(files.items()):
        c, v, skills = collections.defaultdict(collections.Counter), collections.defaultdict(list), collections.Counter()
        for p in paths:
            try:
                js = _split(text(fs.read(p)))[2]
            except Exception:
                continue
            gpu = (js or {}).get("gpu_emitters", [])
            if not gpu:
                continue
            skills[p.split("/")[3]] += 1
            name = p.rsplit("/", 1)[-1]
            for phase, rx in PHASES.items():
                c["phase"][phase] += bool(re.search(rx, name))
            c["n"]["effects"] += 1
            v["emitters_per_effect"].append(len(gpu))
            total, blends = 0, set()
            for e in gpu:
                n, rule = alive(e)
                c["count_rule"][rule] += 1
                if n is not None:
                    v["particles_per_emitter"].append(n)
                    total += n
                c["emitter"]["mesh" if e.get("particle_mesh") else "sprite"] += 1
                c["emitter_loop"][bool(e.get("is_continuous"))] += 1
                v["particle_life_s"].append(e.get("particle_duration_max") or 0)
                for rp in e.get("render_passes", []):
                    m = mat(rp.get("render_material"))
                    if not m or not m["graphs"]:
                        continue
                    b = BLEND.get(blend(m), "not_declared")
                    c["blend"][b] += 1
                    c["n"]["passes"] += 1
                    blends.add(b)
            v["particles_per_effect"].append(total)
            for b in blends:
                c["effects_with_blend"][b] += 1
            c["effects_with_blend"]["alpha_and_additive_together"] += bool(blends & {"alpha", "additive_with_cover"} and blends & {"additive", "additive_with_cover"})
        n = c["n"]["effects"]
        if not n:
            continue
        report["kinds"][kind] = {
            "effects": n, "folders": len(skills), "effects_per_folder": pct(list(skills.values()), (50, 90)),
            **{k: pct(x, (25, 50, 75, 90, 99)) for k, x in sorted(v.items())},
            "count_rule_%": share(c["count_rule"]), "emitter_%": share(c["emitter"]), "continuous_%": share(c["emitter_loop"]),
            "blend_%_of_passes": share(c["blend"]), "effects_with_blend_%": share(c["effects_with_blend"], n), "phase_words_%_of_effects": share(c["phase"], n)}
    with open(a.out, "w", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    for k, r in report["kinds"].items():
        b = r["blend_%_of_passes"]
        print(f"{k:22} n={r['effects']:5} fold={r['folders']:4} f/fold={r['effects_per_folder']['p50']:>3} em={r['emitters_per_effect']['p50']}/{r['emitters_per_effect']['p90']} "
              f"part={r['particles_per_effect']['p50']:.0f}/{r['particles_per_effect']['p90']:.0f} p/em={r['particles_per_emitter']['p50']:.0f}/{r['particles_per_emitter']['p75']:.0f}/{r['particles_per_emitter']['p90']:.0f} life={r['particle_life_s']['p50']}/{r['particle_life_s']['p90']} "
              f"mesh={r['emitter_%'].get('mesh', 0)} add={b.get('additive', 0)} addcov={b.get('additive_with_cover', 0)} alpha={b.get('alpha', 0)} dist={b.get('distortion_or_blur', 0)} solid={b.get('solid', 0)} nd={b.get('not_declared', 0)}")


if __name__ == "__main__":
    main()
