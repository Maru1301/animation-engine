# V2-R0 architecture reset

`v1-archive` points to `a28fc6f5f83cb39b3d90f800391196e8239d1063`, the clean V1 implementation following M8.6-R. The V2 development branch is `engine-v2`. Existing V1 sources, tests, documentation, and captures remain available in the branch history and on main.

R0 reviews all nine pieces at [the pinned reference revision](https://github.com/dwcminh/ascii-art/tree/be7ed4f59ac7ddd52b300139ce182c2d853de380) and uses `0cb94c5` and `61b9917` as the M8.5 and M8.6 artwork comparisons. Existing reproduced native stills and decoded motion are the reference record. The new contact sheet indexes them in one place. [M8.R research](../reference-analysis/overview.md) · [R0 reference sheet](../../captures/v2/r0/reference-gallery.jpg)

The architecture decision is local to the artwork. Finite parametric shells can yield useful petal normals and directional boundaries at compact cells. Point-depth visibility is a reasonable first prototype. Analytical ray or image-based composition remains a legitimate independent strategy when it expresses a scene better. The R1 programme can choose its own arrays, shader response, depth ownership, atlas, and camera. It can output frame images and export without adopting V1 contracts. [Implementation strategy](implementation-strategy.md) · [Reference pipelines](../reference-analysis/rendering-pipelines.md)
