# Render-core spike

Question: can the render core that UzPainter vendored from UzEngine draw effects, off screen? UzPainter uses it for compute only.
Answer: yes. Results in `docs/analysis/uzvfx-foundation/12-render-base.md`, F-036. Not product code.

```powershell
zig build -Doptimize=ReleaseFast          # reads E:/UzmiGames/UzPainter in place; -Dpainter=<path> for another checkout
.\zig-out\bin\spike.exe effect.hlsl out              # writes frame_0..5.png and spike.log
.\zig-out\bin\spike.exe effect.hlsl out --validate   # with the D3D12 debug layer
.\zig-out\bin\spike.exe effect.hlsl out --probe-shaders E:/UzmiGames/UzEngine/runtime/shaders/runtime
```

- The last command also compiles ten UzEngine post-process and image-lighting shaders.
- The core must be linked as a **static library**. With its sources compiled straight into the executable the process aborts while the
  DX12 device is created (Debug and ReleaseFast). The cause was not identified.
- `.zig-cache`, `zig-out` and `out` are generated and ignored by git; they take about 600 MB and can be deleted.
