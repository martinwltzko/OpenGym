"""Native inference entry point. Runs exclusively in a provider's private Python."""
import json
import os
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from app.model_files import installation_manifest


def report(progress, description):
    message = "OPENGYM_EVENT " + json.dumps({"progress": progress, "description": description}) + "\n"
    os.write(sys.stdout.fileno(), message.encode("utf-8"))


def stable(spec, params):
    import torch
    from stable_audio_3.model import StableAudioModel
    from stable_audio_3.loading_utils import load_diffusion_cond
    weights = ROOT / spec["settings"]["weights"]
    config = json.loads((weights / "model_config.json").read_text(encoding="utf-8"))
    # Keep the official model type, resolve only its text encoder to local weights.
    for item in config["model"]["conditioning"]["configs"]:
        if item["type"] == "t5gemma":
            item["config"]["model_path"] = str(weights / "t5gemma-b-b-ul2")
            item["config"].pop("repo_id", None)
            item["config"].pop("subfolder", None)
    report(.03, "Stable Audio wird geladen …")
    model = load_diffusion_cond(config, str(weights / "model.safetensors"), device="cuda", model_half=True)
    model.use_lora = False
    model.lora_names = []
    pipeline = StableAudioModel(model, config, "cuda", True)
    report(.15, "Audio wird erzeugt …")

    def callback(*args, **kwargs):
        info = args[0] if args and isinstance(args[0], dict) else kwargs
        step = int(info.get("i", info.get("step", 0)))
        report(min(.88, .15 + .7*(step+1)/params["steps"]), f"Audio · Schritt {step+1}/{params['steps']}")
    with torch.inference_mode():
        audio = pipeline.generate(prompt=params["prompt"], duration=params["duration"], steps=params["steps"],
            seed=params["seed"], sample_size=int((params["duration"]+6)*config["sample_rate"]),
            chunked_decode=True, callback=callback)
    return audio[0].float().cpu().transpose(0, 1).numpy(), config["sample_rate"]


def ace(spec, params):
    import torch
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music
    settings = spec["settings"]
    weights = ROOT / settings["weights"]
    os.environ["ACESTEP_CHECKPOINTS_DIR"] = str(weights)
    report(.03, "ACE-Step wird geladen …")
    dit = AceStepHandler()
    message, success = dit.initialize_service(project_root=str(ROOT / settings["package"]),
        config_path=settings["diffusion_model"], device="cuda", use_flash_attention=False,
        compile_model=False, offload_to_cpu=True, offload_dit_to_cpu=False, quantization=None)
    if not success:
        raise RuntimeError(message)
    llm = LLMHandler()
    planner = params["planner"]
    if planner:
        report(.1, "Musikplaner wird geladen …")
        message, success = llm.initialize(checkpoint_dir=str(weights), lm_model_path=settings["language_model"],
            backend="pt", device="cuda", offload_to_cpu=True)
        if not success:
            raise RuntimeError(message)
    request = GenerationParams(caption=params["prompt"], lyrics="[Instrumental]" if params["instrumental"] else params["lyrics"],
        instrumental=params["instrumental"], duration=params["duration"], bpm=params["bpm"],
        vocal_language=params["language"], inference_steps=params["steps"], seed=params["seed"],
        thinking=planner, use_cot_metas=planner, use_cot_caption=False, use_cot_language=False)
    configuration = GenerationConfig(batch_size=1, audio_format="wav", use_random_seed=False, seeds=[params["seed"]])

    def progress(value, desc="Musik wird erzeugt …", **_):
        report(min(.92, .15 + .75*float(value)), desc)
    result = generate_music(dit, llm, request, configuration, save_dir=None, progress=progress)
    if not result.success or not result.audios:
        raise RuntimeError(str(result.error))
    item = result.audios[0]
    return item["tensor"].float().cpu().transpose(0, 1).numpy(), item["sample_rate"]


def main():
    request = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    spec, params = request["provider"], request["parameters"]
    sys.path.insert(0, str(ROOT / spec["settings"]["package"] / "source"))
    import numpy as np
    import soundfile as sf
    import torch
    torch.set_num_threads(4)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA ist für diese Audiomodelle erforderlich.")
    started = time.monotonic()
    implementations = {"stable_audio": stable, "ace_step": ace}
    audio, rate = implementations[spec["settings"]["family"]](spec, params)
    audio = audio[:int(params["duration"]*rate)]
    if not np.isfinite(audio).all() or not audio.size or float(np.max(np.abs(audio))) < 1e-7:
        raise RuntimeError("Das Modell lieferte kein gültiges Audiosignal.")
    peak = float(np.max(np.abs(audio)))
    if peak > 1:
        audio = audio / peak
    directory = ROOT / "outputs" / spec["settings"]["output"]
    directory.mkdir(parents=True, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    path = directory / (name + ".wav")
    temporary = directory / (name + ".wav.tmp")
    report(.96, "Audio wird gespeichert …")
    try:
        sf.write(temporary, audio, rate, format="WAV", subtype="PCM_16")
        meta = {"provider": {"id": spec["id"], "label": spec["label"], "adapter": spec["adapter"]},
            "parameters": params, "duration": len(audio)/rate, "sample_rate": rate,
            "channels": audio.shape[1], "generation_seconds": round(time.monotonic()-started, 2),
            "weights": spec["settings"]["weights"]}
        manifest = installation_manifest(ROOT / spec["settings"]["weights"])
        if manifest.is_file():
            lock = json.loads(manifest.read_text(encoding="utf-8"))
            meta["revision"] = lock.get("revision")
        path.with_suffix(".meta").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    print("OPENGYM_RESULT " + json.dumps({"files": [str(path), str(path.with_suffix('.meta'))]}), flush=True)


if __name__ == "__main__":
    main()
