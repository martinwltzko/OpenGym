"""Cheap FLUX.2 latent RGB previews; the original sampler and final VAE stay intact."""
import time
from pathlib import Path
import torch
from PIL import Image

# FLUX.2 preview coefficients from the installed ComfyUI latent_formats.py
# (Comfy-Org/ComfyUI, 3b4c0b0e457cf0a51cf3038e0a6750d8f96ce251).
FACTORS = [
    [.0058,.0113,.0073],[.0495,.0443,.0836],[-.0099,.0096,.0644],[.2144,.3009,.3652],
    [.0166,-.0039,-.0054],[.0157,.0103,-.0160],[-.0398,.0902,-.0235],[-.0052,.0095,.0109],
    [-.3527,-.2712,-.1666],[-.0301,-.0356,-.0180],[-.0107,.0078,.0013],[.0746,.0090,-.0941],
    [.0156,.0169,.0070],[-.0034,-.0040,-.0114],[.0032,.0181,.0080],[-.0939,-.0008,.0186],
    [.0018,.0043,.0104],[.0284,.0056,-.0127],[-.0024,-.0022,-.0030],[.1207,-.0026,.0065],
    [.0128,.0101,.0142],[.0137,-.0072,-.0007],[.0095,.0092,-.0059],[.0000,-.0077,-.0049],
    [-.0465,-.0204,-.0312],[.0095,.0012,-.0066],[.0290,-.0034,.0025],[.0220,.0169,-.0048],
    [-.0332,-.0457,-.0468],[-.0085,.0389,.0609],[-.0076,.0003,-.0043],[-.0111,-.0460,-.0614]]
BIAS = [-.0329, -.0718, -.0851]


class MossPreview:
    def __init__(self, pipe, directory, emit, encrypt=None):
        self.scheduler = pipe.scheduler
        self.original_step = self.scheduler.step
        self.directory, self.emit = Path(directory), emit
        self.directory.mkdir(parents=True, exist_ok=True)
        self.step = 0
        self.encrypt=encrypt

    def install(self):
        def step(model_output, timestep, sample, *args, **kwargs):
            result = self.original_step(model_output, timestep, sample, *args, **kwargs)
            started = time.perf_counter()
            # A flow velocity predicts x0 = xt - sigma * velocity.
            denoised = sample[:1].float() - (timestep / self.scheduler.config.num_train_timesteps) * model_output[:1].float()
            b, c, h, w = denoised.shape
            unpacked = denoised.reshape(b, c // 4, 2, 2, h, w).permute(0, 1, 4, 2, 5, 3)
            unpacked = unpacked.reshape(b, c // 4, h * 2, w * 2)[0].movedim(0, -1)
            factors = torch.tensor(FACTORS, dtype=unpacked.dtype, device=unpacked.device)
            bias = torch.tensor(BIAS, dtype=unpacked.dtype, device=unpacked.device)
            pixels = ((unpacked @ factors + bias + 1) * 127.5).clamp(0, 255).to(device="cpu", dtype=torch.uint8)
            image = Image.fromarray(pixels.numpy())
            image = image.resize((image.width * 8, image.height * 8), Image.Resampling.BILINEAR)
            image.thumbnail((512, 512), Image.Resampling.BILINEAR)
            self.step += 1
            path = self.directory / f"{self.step:04d}.jpg"
            if self.encrypt:
                import io
                buffer=io.BytesIO();image.save(buffer,format='JPEG',quality=80)
                path.write_bytes(self.encrypt(buffer.getvalue()))
            else:image.save(path, quality=80)
            self.emit(str(path), self.step, len(self.scheduler.timesteps), (time.perf_counter() - started) * 1000)
            return result
        self.scheduler.step = step

    def restore(self):
        self.scheduler.step = self.original_step
