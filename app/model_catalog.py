"""Curated local weights. A catalog click installs; it never changes app selections."""
CATALOG = [
    {"id":"moss-sft","label":"MOSS SFT","kind":"moss","size_gb":27.2,"roles":["text_to_image"]},
    {"id":"qwen-image","label":"Qwen Image 2.1","kind":"qwen-image","size_gb":17.3,"roles":["image_edit"]},
    {"id":"qwen-chat","label":"Qwen3.8 27B · Abliterated Q4","kind":"llm","size_gb":17.4,"roles":["chat"]},
    {"id":"qwen-tts","label":"Qwen3 TTS · 1.7B","kind":"tts","size_gb":13.6,"roles":["speech"]},
    {"id":"ace-step","label":"ACE-Step 1.5 Turbo","kind":"ace-step","size_gb":10.1,"roles":["music"]},
    {"id":"stable-small-sfx","label":"Stable Audio 3 · Small SFX","kind":"small-sfx","size_gb":3.5,
     "roles":["sound_effects"],"gated":"https://huggingface.co/stabilityai/stable-audio-3-small-sfx"},
    {"id":"stable-small-music","label":"Stable Audio 3 · Small Music","kind":"small-music","size_gb":3.5,
     "roles":["music"],"gated":"https://huggingface.co/stabilityai/stable-audio-3-small-music"},
    {"id":"stable-medium","label":"Stable Audio 3 · Medium","kind":"medium","size_gb":10.5,
     "roles":["music","sound_effects"],"gated":"https://huggingface.co/stabilityai/stable-audio-3-medium",
     "note":"Größer; auf dieser Windows/GPU-Kombination noch nicht geprüft."},
]
