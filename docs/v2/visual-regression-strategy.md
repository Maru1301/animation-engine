# Visual regression strategy

The visual contract is the pinned upstream program's native RGB output. Each run compares a clean external upstream checkout, a direct load of its byte-preserved import, and that import through the launcher's renderer creation. A separate fixed-clock test runs the original and adapted window loops for every artwork and compares the first two displayed frames, including desktop fitting. The test also exercises saving native surfaces from the adapter. [Verification code](../../reference_foundation/regression.py) · [Window tests](../../reference_foundation/tests/test_foundation.py)

## Comparison protocol

1. Check the upstream revision and cleanliness, its Git blob IDs, and all imported SHA-256 hashes. A Git checkout may convert LF to CRLF, so verification also checks the normalized upstream checkout bytes against the exact pinned blobs. The import itself is checked byte for byte.
2. Use the same Python process, SDL driver, native renderer defaults, fonts, blur backend, and source seeds. Capture native-size frames including the original HUD and author credit.
3. Run matched 30 FPS windows at chosen phases. Each window begins with fresh independent renderers and up to 18 non-exported draws for trail history. The matching frame histories make a native pixel check meaningful. Looping artworks include a window that crosses the original reset rule.
4. Compare every RGB byte before video encoding. On mismatch, report the artwork, timestamp, number of differing pixels, and maximum channel delta, and save the failing candidate frame. Review native PNGs, the reduced side-by-side rows, nearest-neighbor glyph crops, window motion, and decoded frames. The phase reports include raw RGB hashes and color distributions.
5. Encode the agreed original motion and decode it in full. The original and adapted paths have the same native pixels before compression, so one video per artwork records that shared motion. The PNGs and byte comparison are the pixel contract and JPEG or H.264 files serve visual review.
6. Measure draw time with the same native renderer settings and timestamp sequence. Rotate call order by sample and repeat, warm the renderer before sampling, and measure independently of that artwork's capture and encoder.

## Interpreting future changes

A different font file, SDL surface format, smoothing implementation, Gaussian availability, or frame history can alter pixels without a source regression. Compare same-environment runs first. For intentional cross-environment verification, keep separate approved baselines with the environment metadata, inspect contours and glow at native and reduced scale, and report changed-pixel fraction, channel deltas and where changes occur. Approval should set a tolerance for the observed difference in that specific environment. R1.1 uses exact equality.

For future component extraction, keep the pinned tree as the oracle and compare the extracted candidate from a separate source directory. Add candidate loading when the first extraction exists. Include the complete render path, representative loops with retained history, dense edge detail and highlight peaks. Every extraction still needs visual review alongside its comparison statistics. [Artwork baselines](reference-visual-baselines.md) · [Extraction roadmap](extraction-roadmap.md)
