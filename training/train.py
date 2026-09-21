from pathlib import Path
from ultralytics import YOLO


def main():
    # Resolve absolute path to data.yaml located in the project root
    root_dir = Path(__file__).resolve().parent.parent
    data_yaml_path = root_dir / "data.yaml"

    if not data_yaml_path.exists():
        raise FileNotFoundError(f"data.yaml not found at {data_yaml_path}")

    # Initialize the Ultralytics edge-optimized YOLO26 nano model
    print("Loading edge-optimized YOLO26 nano model (yolo26n.pt)...")
    model = YOLO("yolo26n.pt")

    # Execute training directly on the local dataset (no dummy data)
    print("Starting training on NVIDIA RTX 3050 (device=0)...")
    results = model.train(
        data=str(data_yaml_path),   # Points to root data.yaml
        epochs=100,
        imgsz=640,
        device=0,                  # Forces execution on local NVIDIA RTX 3050
        batch=8,                   # Optimized batch size to prevent VRAM overflow on 4GB GPUs
        workers=2,                 # Data loading workers
        project="ppe_compliance",  # Directory where training runs will be saved
        name="yolo26_local_run",
        plots=True,                # Generates loss and mAP graphs for documentation
        save=True                  # Saves best.pt automatically
    )

    print("Training run completed.")
    return results


if __name__ == "__main__":
    main()