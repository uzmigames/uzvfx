---
type: added
---
- `uzvfx review --target niagara --project <.uproject>` plays the exported effect in Unreal, in a scene equal to our review scene, and writes its sheet, the view from the game camera and five of the effect in a row. It fails when coverage or light of a frame is not what our renderer shows, beyond what other random numbers do; when a system does not end; and when the effect was exported from another state.
- `uzvfx preview`, `review` and `publish` fail when the render core reports an error. Before, it was only in the log, and the picture could be empty.
