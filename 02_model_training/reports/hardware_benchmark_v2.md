# Table 4: RTX 3050 Edge Hardware Benchmark (Model 1 — Universal YOLO26s)

Generated (UTC): `2026-12-01T23:38:36.444723+00:00` | GPU: `NVIDIA GeForce RTX 3050 6GB Laptop GPU` | Input: `640x640` | Warmup: `100` | Timed: `200` frames

| Runtime | Artifact | Mean Latency (ms) | P95 Latency (ms) | Throughput (FPS) | Peak VRAM (MB) | Status |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| PyTorch FP32 | `universal_v2_best.pt` | 15.75 | 20.72 | 63.50 | 110.4 | ok |
| PyTorch FP16 | `universal_v2_best.pt` | 17.62 | 22.53 | 56.76 | 71.3 | ok |
| ONNX Runtime (CUDA) | `universal_best.onnx` | — | — | — | — | skipped (CUDAExecutionProvider unavailable; available=['AzureExecutionProvider', 'CPUExecutionProvider']) |
| TensorRT FP16 | `universal_best.engine` | — | — | — | — | skipped/unavailable: ModuleNotFoundError: No module named 'tensorrt' |
