"""Aggregated statistics of the effects of a local Path of Exile 2 install: the measured quality reference of UzVFX.

Reads the game through Assets3D/Tools/poe2-viewer (read-only study tool) and writes only counts, percentiles and the
frequency of generic technique names. No texture, mesh, curve, file path or parameter value of the game is written:
nothing of the game may enter this repository.

    E:/UzmiGames/Assets3D/Tools/poe2-viewer/.venv/Scripts/python tools/research/poe2_fx_survey.py --out <file.json>
"""
import argparse
import collections
import json
import os
import random
import re
import struct
import sys

GROUPS = {  # what is measured apart; cosmetic skins (microtransactions) are left out of the first three
    "player_and_shared_spells": lambda p: p.startswith("metadata/effects/spells/") and "/monsters_effects/" not in p,
    "monster_spells": lambda p: p.startswith(("metadata/effects/spells/monsters_effects/", "metadata/particles/monster_effects/")),
    "environment": lambda p: p.startswith(("metadata/effects/environment/", "metadata/particles/enviro_effects/", "metadata/terrain/")),
    "cosmetic": lambda p: p.startswith("metadata/effects/microtransactions/"),
}


def pct(values, points=(10, 25, 50, 75, 90, 95, 99)):
    v = sorted(values)
    if not v:
        return {}
    out = {f"p{q}": v[min(len(v) - 1, int(len(v) * q / 100))] for q in points}
    return {"n": len(v), "mean": round(sum(v) / len(v), 3), **{k: round(x, 3) for k, x in out.items()}, "max": round(v[-1], 3)}


def share(counter, total=None, top=25):
    named = collections.Counter()
    for k, n in counter.items():
        named["unset" if k is None else str(k)] += n
    total = total or sum(named.values()) or 1
    return {k: round(100 * n / total, 1) for k, n in named.most_common(top)}


def stem(graph):
    return graph.rsplit("/", 1)[-1].rsplit(".", 1)[0]


def coverage(sets, steps=(10, 20, 30, 40, 60, 80, 120, 160, 240)):
    """Share of the emitters or passes written entirely with the N most used modules: how large a vocabulary has to be."""
    order = [k for k, _ in collections.Counter(x for s in sets for x in s).most_common()]
    rank = {k: i for i, k in enumerate(order)}
    worst = [max((rank[x] for x in s), default=-1) for s in sets]
    return {"distinct": len(order), "fully_covered_%_by_top": {str(n): round(100 * sum(w < n for w in worst) / max(1, len(worst)), 1) for n in steps}}


def dds_size(data):
    """(width, height, DXGI format or FourCC) of a DDS header, or None (a link or another container)."""
    if data[:4] != b"DDS ":
        return None
    h, w = struct.unpack_from("<II", data, 12)
    fourcc = data[84:88]
    return w, h, struct.unpack_from("<I", data, 128)[0] if fourcc == b"DX10" else fourcc.decode("latin1")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--viewer", default=r"E:/UzmiGames/Assets3D/Tools/poe2-viewer")
    ap.add_argument("--game", default=r"E:/SteamLibrary/steamapps/common/Path of Exile 2")
    ap.add_argument("--textures", type=int, default=1500, help="textures sampled per group for their size")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    sys.path.insert(0, a.viewer)
    from poe2view.bundles import GameFS
    from poe2view.effects import _split, parse_epk, parse_trl
    from poe2view.formats import parse_mat, text

    fs, rnd = GameFS(a.game, os.path.join(a.viewer, "cache")), random.Random(1)
    mats = {}

    def mat(path):
        path = (path or "").lower()
        if path not in mats:
            try:
                mats[path] = parse_mat(text(fs.read(path)))
            except (FileNotFoundError, ValueError, KeyError):
                mats[path] = None
        return mats[path]

    report = {"source": "Path of Exile 2, local install, aggregated", "files": {
        e: sum(p.endswith("." + e) for p in fs.paths) for e in ("pet", "trl", "epk", "fxgraph", "mat", "fmt", "dds")}, "groups": {}}
    for group, member in GROUPS.items():
        pets = [p for p in fs.paths if p.endswith(".pet") and member(p)]
        c = collections.defaultdict(collections.Counter)
        v = collections.defaultdict(list)
        failed, used_textures, texture_users = 0, collections.Counter(), collections.defaultdict(set)
        mesh_users, update_sets, layer_sets = collections.defaultdict(set), [], []
        for p in pets:
            try:
                _, blocks, js = _split(text(fs.read(p)))
            except Exception:
                failed += 1
                continue
            gpu = (js or {}).get("gpu_emitters", [])
            c["file"]["gpu" if gpu and not blocks else "cpu" if blocks and not gpu else "mixed" if gpu else "empty"] += 1
            v["emitters_per_effect"].append(len(blocks) + len(gpu))
            if not gpu:
                continue
            v["gpu_emitters_per_effect"].append(len(gpu))
            alive, passes_of_effect, roles = 0, 0, set()
            for e in gpu:
                n = e.get("particles_count") or 0
                alive += n
                v["particles_per_emitter"].append(n)
                v["particle_life_s"].append(e.get("particle_duration_max") or 0)
                v["emitter_life_s"].append(e.get("emitter_duration_max") or 0)
                passes = e.get("render_passes", [])
                passes_of_effect += len(passes)
                v["render_passes_per_emitter"].append(len(passes))
                kind = "mesh" if e.get("particle_mesh") else "sprite"
                c["emitter_kind"][kind] += 1
                if kind == "mesh":
                    mesh_users[e["particle_mesh"].lower()].add(p)
                    v["particles_per_mesh_emitter"].append(n)
                else:
                    v["particles_per_sprite_emitter"].append(n)
                c["continuous"][bool(e.get("is_continuous"))] += 1
                c["culling_priority"][e.get("culling_prio")] += 1
                c["group_size>1 (ribbon/chain/group)"][(e.get("group_size") or 1) > 1] += 1
                um = mat(e.get("update_material"))
                if um:
                    names = {stem(g) for g in um["graphs"]}
                    v["update_modules_per_emitter"].append(len(um["graphs"]))
                    c["update_modules"].update(names)
                    update_sets.append(names)
                    c["_update_n"]["n"] += 1
                for rp in passes:
                    c["facing"][rp.get("face_lock")] += 1
                    rm = mat(rp.get("render_material"))
                    if not rm:
                        continue
                    names = {stem(g) for g in rm["graphs"]}
                    v["material_layers_per_pass"].append(len(rm["graphs"]))
                    paths = {t["path"].lower() for t in rm["textures"]}
                    v["textures_per_pass"].append(len(paths))
                    for t in paths:
                        used_textures[t] += 1
                        texture_users[t].add(p)
                    c["material_layers"].update(names)
                    layer_sets.append(names)
                    c["_render_n"]["n"] += 1
                    low = " ".join(names).lower()
                    for tech, rx in {
                        "flipbook": r"flipbook|atlas|animatedtexture|spritesheet|framebl", "distortion_uv": r"distort|flowmap|flow_|uvnoise|warp",
                        "refraction": r"refract|shimmer|heat", "dissolve_erosion": r"dissolv|erod|erosion|threshold|alphaclip|cutout",
                        "scroll_uv": r"scroll|pan|uvtransl", "soft_particle": r"soft|depthfade|contactfade|depth_", "fresnel": r"fresnel|rim",
                        "motion_vectors": r"motionvec|mvec|opticalflow", "six_point_light": r"6pt|6point", "colour_ramp": r"lookupcolor|gradient|ramp|blackbody",
                        "luminance_alpha": r"luminance", "over_life": r"lifetime|overlife",
                        "parallax": r"parallax", "vertex_displacement": r"displacement|vtxoffset|wpo"}.items():
                        if re.search(rx, low):
                            c["technique"][tech] += 1
                            roles.add(tech)
            v["particles_per_effect"].append(alive)
            v["render_passes_per_effect"].append(passes_of_effect)
            v["techniques_per_effect"].append(len(roles))
        sizes, formats = collections.Counter(), collections.Counter()
        names = sorted(used_textures)
        for t in rnd.sample(names, min(a.textures, len(names))):
            try:
                s = dds_size(fs.read(t))
            except (FileNotFoundError, ValueError):
                continue
            if s:
                sizes[f"{max(s[0], s[1])}"] += 1
                formats[s[2]] += 1
        report["groups"][group] = {
            "effects": len(pets), "failed": failed, "distributions": {k: pct(x) for k, x in sorted(v.items())},
            "file_kind_%": share(c["file"]), "emitter_kind_%": share(c["emitter_kind"]), "continuous_%": share(c["continuous"]),
            "culling_priority_%": share(c["culling_priority"]), "grouped_particles_%": share(c["group_size>1 (ribbon/chain/group)"]),
            "facing_%": share(c["facing"]), "technique_%_of_passes": share(c["technique"], c["_render_n"]["n"]),
            "top_update_modules_%_of_emitters": share(c["update_modules"], c["_update_n"]["n"], 60),
            "top_material_layers_%_of_passes": share(c["material_layers"], c["_render_n"]["n"], 70),
            "update_vocabulary": coverage(update_sets), "material_vocabulary": coverage(layer_sets),
            "meshes": {"distinct": len(mesh_users), "used_by_effects": pct([len(x) for x in mesh_users.values()])},
            "textures": {"distinct": len(used_textures), "used_by_effects": pct([len(x) for x in texture_users.values()]),
                         "longest_side_%": share(sizes), "dxgi_format_%": share(formats)}}
        print(group, len(pets), "effects,", failed, "failed", flush=True)

    skills = collections.defaultdict(collections.Counter)   # anatomy of a player skill: the files of its folder
    for p in fs.paths:
        if p.startswith("metadata/effects/spells/") and p.count("/") > 3:
            name, ext = p.split("/")[3], p.rsplit(".", 1)[-1]
            if name not in ("monsters_effects", "ascendancy_classes", "supports", "npc") and ext in ("pet", "trl", "epk", "mat", "ao", "fmt", "sm"):
                skills[name][ext] += 1
    full = [s for s in skills.values() if s["pet"]]
    report["player_skill_folder"] = {"skills": len(full), **{e: pct([s[e] for s in full]) for e in ("pet", "trl", "epk", "ao", "mat", "fmt")}}
    trails, packs = [], []
    for p in rnd.sample([p for p in fs.paths if p.endswith(".trl")], 1500):
        trails.append(len(parse_trl(text(fs.read(p)))["trails"]))
    for p in rnd.sample([p for p in fs.paths if p.endswith(".epk")], 1500):
        packs.append(len(parse_epk(text(fs.read(p)))["effects"]))
    report["trails_per_trl"], report["effects_per_epk"] = pct(trails), pct(packs)
    with open(a.out, "w", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
