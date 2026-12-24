# Origin of Dear ImGui

| Field | Value |
|---|---|
| Upstream | https://github.com/ocornut/imgui |
| Release | `v1.93.1` |
| Commit | `1ddd7ee13d12cf2663ca175141e38398fab39711` |
| Retrieved | 2026-12-24 |
| Licence | MIT (`LICENSE.txt`) |
| Distribution role | the preview window only; `uzvfx.exe` does not contain it |
| Selected files | the core and the Windows backend; it is drawn by our own layer (`src/view/gui.cpp`), so no renderer backend |

Every file is byte-equal to that of the release. `imgui_impl_win32.*` stand in `backends/` there. `MANIFEST.json` records the SHA-256 of each file.
