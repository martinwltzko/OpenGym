"""Check per-step preview files without changing the sampler's tensors or result."""
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import torch
from PIL import Image
from moss_preview import MossPreview

ROOT = Path(__file__).resolve().parent


def main():
    class Scheduler:
        config = SimpleNamespace(num_train_timesteps=1000)
        timesteps = [1000, 500]

        def step(self, prediction, timestep, sample, return_dict=False):
            return (sample - prediction * 0.1,)

    with tempfile.TemporaryDirectory(prefix="preview-check-", dir=ROOT / "cache") as temporary:
        scheduler = Scheduler()
        pipe = SimpleNamespace(scheduler=scheduler)
        frames = []
        previewer = MossPreview(pipe, temporary, lambda *values: frames.append(values))
        sample, prediction = torch.randn(1, 128, 4, 6), torch.randn(1, 128, 4, 6)
        unchanged = sample.clone()
        expected = scheduler.step(prediction, 1000, sample)[0]
        previewer.install()
        for timestep in scheduler.timesteps:
            result = scheduler.step(prediction, timestep, sample)[0]
            assert torch.equal(result, expected) and torch.equal(sample, unchanged)
        previewer.restore()
        assert len(frames) == 2 and [frame[1] for frame in frames] == [1, 2]
        for path, step, total, milliseconds in frames:
            with Image.open(path) as image:
                assert image.format == "JPEG" and image.size == (96, 64)
            assert total == 2
    report = {"passed": True, "frames": 2, "sampler_result_unchanged": True,
              "input_tensor_unchanged": True, "preview_milliseconds": [round(frame[3], 2) for frame in frames]}
    (ROOT / "logs" / "preview-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
