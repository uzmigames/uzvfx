---
type: added
---
- `uzvfx generate` simulates smoke and fire on the GPU from a JSON source, and writes a sheet with heat, cover and movement and one with the light on it.
- Material layers `smoke_book`, `fire_book`, `burn` and `rim`; layers can give light of their own (`glow`) and say where smoke faces (`bump`). Inputs of the type `book` take all channels of a flipbook.
- A light with `on_smoke: false` leaves lit smoke alone.
- Explosion, bonfire, smoke column, frost burst, poison cloud and dust devil are made with simulated pictures.
