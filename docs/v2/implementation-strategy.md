# V2 implementation strategy

| Path | Decision | Technical and artistic tradeoff |
| --- | --- | --- |
| A · Deep V1 refactor | Defer | V1 offers good absolute-time geometry and regression infrastructure. Its point-finish and glyph output are tightly joined, while this experiment needs an independently chosen cell aspect, owner-aware outlines, and several presentation layers. Changing those in place would broaden the first artwork's scope. |
| B · Independent prototype | Select | An original scene can author a new bouquet silhouette, bloom, title composition, lighting response, and compact cells together. It provides early visual comparisons while keeping implementation and regression isolated. |
| C · Reference-derived prototype | Defer | Preserving a working borrowed renderer is a valid option under explicit authorization. It would start from a proven look and make it harder to evaluate what is reusable for independently authored compositions. The selected experiment tests an original bouquet and independent code. |

The owner confirmed full permission from the reference author. R0 also reviewed the root terms and all nine artwork-level terms. The study retains attribution to **@dwcminh.ascii**, uses the previously authorized reproduced media as comparisons, and does not incorporate reference source in R1. The published terms reserve uses including commercial distribution, and the Duo character rights are separate. [Pinned terms](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/LICENSE.txt) · [Duo terms](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/DUO-OWL/LICENSE.txt) · [Source inventory](../../captures/reference-analysis/inventory.tsv)

R1 uses the installed Python, NumPy, Pillow, Pygame for optional playback, and FFmpeg for export. V1 components used in the project comparison are the archived renders and evidence only.
