# Design: phase1e_review-and-gates

How an effect is reviewed in Unreal, and what was measured. Sections have the numbers of the items in `tasks.md`.

## 1.1 The scene

`targets/niagara/scene.py` builds the scene of `shaders/review/scene.hlsl` inside the whole editor, off screen, and saves nothing: the floor half dark and half light, the figure, one sun without shadow, and a
sky with two halves. A test reads both files and compares floor, figure, sun and sky, so that one cannot change without the other.

- **Light.** The sun has `SUN * pi`, because Unreal divides by pi. The sky is Unreal's grey cube, which gives back 0.7713 of its number on a white floor (measured). Without an effect the linear light of the two scenes is 0.9%
  apart, as the mean over all pixels.
- **Two pictures of each moment.** The linear light, three floats a pixel, is for the comparison. The one for the eye is an `RTF_RGBA8` target with gamma 2.2; `RTF_RGBA8_SRGB` applies the gamma twice. The settings of
  the exposure do nothing in a capture, so a tint of 1.5 gives the light floor the grey of our picture. The vignette is off.
- **Editing any property of a render target cuts it to 2048 pixels.** The size is set last.
- **A material is missing until it is compiled**, and it is compiled when it is seen for the first time. All frames are taken again and again until two takes are identical, byte for byte.
  With particles on the GPU they never are: it keeps its particles in another order each time. The light of a frame then differs by two hundredths of a percent, and up to 0.06% of the picture is another. These effects get four takes;
  in the measured one every material was there in the second.
- **Unreal learns some frames later how many particles the GPU has.** A system that was taken to its end in one frame was still "active" then. The last ten steps are taken one in each frame.
- A system shows nothing before its first step. A game does that step in the frame in which it starts the system, so the first frame of an event counts as step 1.

## Lit materials

The first pictures had black smoke. Three causes, one after the other:

1. The light renderer of Niagara does not light translucent materials unless `bAffectsTranslucency` is set. The plan sets it when a material of the effect is lit and can be seen through.
2. Unreal keeps the light for translucency in a grid of 64 x 64 x 64. At the distance of our cameras a block is about 75 cm wide, and 93% of the light of a small fire was lost. The mode "Surface ForwardShading" lights each pixel.
3. A flat sprite is lit by one normal. Smoke is now as round as a ball, and a ribbon as a tube (`shaders/review/round_normal.hlsl`, the same text on both sides), with the shading model `Subsurface`, which lets light around and
   through thin smoke. Our renderer has the formula of that model.

`tests/fixtures/lit.py` has every kind of lit material and nothing random. Coverage is 0.4% and light 5% of the fullest frame apart at most.

A ribbon had one random number for each particle in Unreal, so its texture was stretched unevenly. What is random in the material of a ribbon is now one number for the emitter.

## 1.2 Not through `PreviewNiagaraSystemWithOptions`

Epic's preview has no floor, no light and no bloom (F-020), and its camera is its own. Our scene measures the same frames from the same camera as our renderer, so the numbers can be compared.

## 1.3 The tolerance

For each of the 16 frames: the share of the picture that the effect changes, and the light that it adds. The bounds are not compared: the exporter fixes them to the declared box, and the places of the particles were compared with
our simulator step by step (`evidence/niagara-conformance.json`).

A fixed tolerance was tried on paper first and does not work. Five puffs at random places cover 0.0645 of the picture in one engine and 0.0543 in the other, and the light in one frame was 40% apart, with nothing wrong. A limit
wide enough for that sees no missing emitter. So our renderer draws the effect eight more times with other random numbers, and a frame of Unreal must be in the range of the nine, widened by its own width on both sides and by 8%
of the fullest frame. The 8% are measured on the effect without chance: 5% at most, with room for other shapes and materials.

The repetitions are one drawing with 128 shots, not one for each. A drawing keeps its picture until the device goes, and the core has room for 256 render targets; when they are used up it only writes an error to its log
and draws nothing. That made every effect "never seen" once. Any error of the core now fails the operation, and a native test draws the repetitions.

What this does not see:

- **Half the flames and half the smoke in the brazier.** The light on the floor makes up most of both numbers. The mean picture by blocks of 32 to 96 pixels was tried too, with nine sets of random numbers against six broken
  effects: none was beyond the range of chance. The read-back of the export compares the rate, so it is found there.
- **Particles smaller than a pixel.** Niagara widens them to one pixel (`PixelCoverageMode`, on by default), which keeps sparks from flickering in the game, and our renderer does not. In the conformance effect, seen from more than 30 m,
  the last frame has 1.5 times our coverage and 2.4 times our light. That effect is for the places of particles and is not reviewed.

## 1.5 and 1.6 Broken on purpose

- In our renderer, `tests/test_review.py`: never seen, never ending, outside its bounds, three kinds of jump at the seam of a loop. What fails here is not taken to Unreal.
- In Unreal, `targets/niagara/tests/review_proof.py`: the changed effect is exported with the mark of the good one, so that only the pictures and the state of the system can tell. The results are in `evidence/niagara-review.json`.
