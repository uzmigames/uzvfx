// Fades where the surface meets the solid scene, so that no hard cut shows. `distance` in centimetres.
void SoftDepth(inout Layer l, float distance) {
    l.fade *= saturate((l.scene_depth - l.view_depth) / max(distance, 0.01));
}
