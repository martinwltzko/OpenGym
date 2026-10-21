"""Check the shared archive, including images beyond the former 40-image limit."""
import json
import tempfile
from pathlib import Path
from PIL import Image
import image_library


def main():
    original_root = image_library.ROOT
    cache = original_root / "cache"
    cache.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="library-check-", dir=cache) as temporary:
            image_library.ROOT = Path(temporary) / "MOSS"
            moss = image_library.ROOT.parent / "outputs" / "MOSS"
            qwen = image_library.ROOT.parent / "outputs" / "Qwen-Image"
            moss.mkdir(parents=True)
            qwen.mkdir(parents=True)
            for index in range(53):
                folder = moss if index % 2 else qwen
                Image.new("RGB", (8, 8), (index, 100, 80)).save(folder / f"image-{index:03}.png")
            staging = qwen / "edits"
            staging.mkdir()
            Image.new("RGB", (8, 8)).save(staging / "unfinished.png")
            pages = [image_library.snapshot(page) for page in (1, 2, 3)]
            images = [path for page in pages for path, _ in page[0]]
            assert len(images) == len(set(images)) == 53
            assert [len(page[0]) for page in pages] == [24, 24, 5]
            assert "26 MOSS" in pages[0][1] and "27 Qwen Image" in pages[0][1]
            assert image_library.snapshot(999)[2] == 3 and image_library.snapshot(0)[2] == 1
            first_client = image_library.snapshot()
            second_client = image_library.snapshot()
            assert first_client == second_client
            Path(images[0]).unlink()
            assert image_library.snapshot()[3] != first_client[3]
            assert "52 saved images" in image_library.snapshot()[1]
    finally:
        image_library.ROOT = original_root
    record = {"passed": True, "images_checked": 53, "both_models": True,
              "pagination": [24, 24, 5], "independent_clients_agree": True,
              "deletion_detected": True, "staging_excluded": True}
    (original_root / "logs" / "library-check.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
