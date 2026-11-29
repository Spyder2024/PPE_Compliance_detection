# Table 4: RTX 3050 Edge Hardware Benchmark (Model 1 — Universal YOLO26s)

Generated (UTC): `2026-11-29T06:15:13.500733+00:00` | GPU: `NVIDIA GeForce RTX 3050 6GB Laptop GPU` | Input: `640x640` | Warmup: `100` | Timed: `200` frames

| Runtime | Artifact | Mean Latency (ms) | P95 Latency (ms) | Throughput (FPS) | Peak VRAM (MB) | Status |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| PyTorch FP32 | `universal_best.pt` | 17.31 | 22.17 | 57.77 | 110.4 | ok |
| PyTorch FP16 | `universal_best.pt` | 20.39 | 26.03 | 49.05 | 71.3 | ok |
| ONNX Runtime (CUDA) | `universal_best.onnx` | — | — | — | — | skipped (CUDAExecutionProvider unavailable; available=['AzureExecutionProvider', 'CPUExecutionProvider']) |
| TensorRT FP16 | `universal_best.engine` | — | — | — | — | skipped/unavailable: ModuleNotFoundError: No module named 'tensorrt' |
