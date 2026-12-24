# Library

Effects of our own, each from a short source in [`samples/`](samples/). The sources are written with the words of [`kit.py`](kit.py); textures come from [`textures/`](textures/) through
`uzvfx generate`, and meshes from [`meshes.py`](meshes.py). Nothing here comes from another game or another library.

```powershell
zig build -j4                                        # uzvfx.exe
python -B -m library.build                           # all samples, to zig-out/library/<name>.uzvc
python -B -m library.build bonfire explosion         # only these
zig-out/bin/uzvfx.exe preview zig-out/library/bonfire.uzvc --out zig-out/library/bonfire.pictures
```

`zig-out/library/<name>/` is the folder form of the same effect. Which sample proves what, and what it cannot do yet: [the list of samples](../docs/analysis/niagara-coverage/02-samples.md).

## A new sample

1. Copy the file whose effect is nearest and change it. The name of the file is the name of the effect.
2. `uzvfx review` must pass without an error: seen, ends or closes its loop, stays inside its bounds. [`tests/test_library.py`](../tests/test_library.py) checks it for every file here.
3. `uzvfx export` and `uzvfx review --target niagara` must pass before the sample counts as done.

What we learned while making them:

- In a loop, something that is always there is two particles that take turns (`STAY`), not one that lives as long as the loop: the chance of the next one is another, and it jumps.
- The game camera decides, not the poster: sparks under 1.5 cm and halos under 5 cm are lost at 15 m.
- Several additive layers on the same place turn white. Take the brightness from one of them.
