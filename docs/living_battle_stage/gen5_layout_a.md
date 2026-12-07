# Gen 5 battle layout A

Owner decisions:
- 2026-12-06: copy battle.gif / Black 2 positioning exactly, with the HUD laid out around it.
  - Option A: the GIF's 4:3 composition fills the left 256 px; the command menus use the right
    86 px of the 16:9 canvas. Mock: https://pxl.cl/wg5bC
- The HUD buttons will be redesigned later (they "look ugly"). This pass changes positions only.
- Keep the authentic Platinum pixel-art healthboxes, fonts and the BW2 translucent text strip.

Replaces, for the resting view, the adaptive rest framing, the rest zoom, the occlusion solver
(branch gen5-fix/occlusion) and the BW corner framing (branch gen5-fix/framing2). Their
test-suite additions may be reused.

Reference: battle.gif frames in /tmp/dz/keep/ref/fNNNN.png (GIF frame k = f{k+1:04d}.png).
- Command menu: frames 456-520.
- Settle swoop: frames 444-458.
- Wide send-out shot: frames 346-444.
Contract: include/battle/battle_gen5_layout.h.
