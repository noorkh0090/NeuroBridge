# Original offline motion fixture

NeuroBridge generated these 90-frame, 30 FPS clips from original OpenCV
drawings under the repository's MIT license. The 1280 × 720
`motion_reference.avi` shows a moving disk over a fixed perspective grid.
`motion_input.avi` is the same sequence reduced to 640 × 360 with OpenCV
`INTER_AREA`. Both are stored losslessly with FFV1 and contain no audio.

Eight black or white blocks at the upper left encode the zero-based frame
number, least-significant bit first. In the high-resolution clips, sample
row 36 and columns `41 + 30 × bit` for bits 0–7. In the input clip,
divide those coordinates by two and round down. A mean channel value
greater than 128 denotes a set bit.
