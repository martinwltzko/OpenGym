"""Check flat outputs, complete .meta records and lossless legacy migration."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import output_store


def main():
    original_root, original_outputs = output_store.ROOT, output_store.OUTPUT_ROOT
    try:
        with tempfile.TemporaryDirectory(prefix="output-check-", dir=ROOT / "cache") as temporary:
            output_store.ROOT = Path(temporary)
            output_store.OUTPUT_ROOT = Path(temporary) / "outputs"
            source = Path(temporary) / "source.png"
            Image.new("RGB", (19, 13), (60, 100, 140)).save(source)
            parameters = {"prompt": "A test image", "seed": 42, "steps": 4}
            workflow = {"sampler": {"class_type": "KSampler", "inputs": {"seed": 42}}}
            for model in ("MOSS", "Qwen-Image"):
                image, meta = map(Path, output_store.publish_image(source, model, parameters, workflow))
                assert image.parent == output_store.OUTPUT_ROOT / model
                assert image.with_suffix(".meta") == meta
                record = json.loads(meta.read_text(encoding="utf-8"))
                assert record["parameters"] == parameters and record["workflow"] == workflow
                with Image.open(image) as saved, Image.open(source) as original:
                    assert saved.tobytes() == original.tobytes()
                    assert json.loads(saved.info["opengym_meta"]) == record
                assert {p.suffix for p in image.parent.iterdir()} == {".png", ".meta"}
                assert not any(p.is_dir() for p in image.parent.iterdir())
            legacy = Path(temporary) / "Qwen-Image" / "outputs" / "legacy-run"
            legacy.mkdir(parents=True)
            original_hashes = []
            for name in ("01.png", "02.png"):
                content = source.read_bytes()
                (legacy / name).write_bytes(content)
                original_hashes.append(hashlib.sha256(content).hexdigest())
            (legacy / "parameters.json").write_text(json.dumps(parameters), encoding="utf-8")
            (legacy / "workflow.json").write_text(json.dumps(workflow), encoding="utf-8")
            result = output_store.migrate_legacy()
            assert result["images_migrated"] == 2
            for old, new in result["mapping"].items():
                assert not Path(old).exists()
                assert hashlib.sha256(Path(new).read_bytes()).hexdigest() in original_hashes
                meta = json.loads(Path(new).with_suffix(".meta").read_text(encoding="utf-8"))
                assert meta["parameters"] == parameters and meta["workflow"] == workflow
                assert set(meta["legacy_documents"]) == {"parameters.json", "workflow.json"}
            assert not legacy.exists()
            assert output_store.migrate_legacy()["images_migrated"] == 0
    finally:
        output_store.ROOT, output_store.OUTPUT_ROOT = original_root, original_outputs
    report = {"passed": True, "flat_model_directories": True, "one_meta_per_image": True,
              "parameters_and_workflow_bundled": True, "png_metadata_embedded": True,
              "migration_preserves_original_png_bytes": True, "migration_repeat_safe": True}
    (ROOT / "logs" / "output-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
