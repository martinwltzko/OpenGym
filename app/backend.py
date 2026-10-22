"""OpenGym: local chat and image models in one shared interface."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app
from local_paths import MODEL_DIR, OUTPUT_DIR, ROOT, configure

configure()

import argparse
import json
import logging
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(ROOT.parents[1] / "app" / "models" / "moss_source"))
import gradio as gr
import torch
from gradio_app import is_model_bundle
from gradio_presets import fit_size
from app.gallery import snapshot
from app.models.registry import ModelRegistry
from app.jobs import StudioJobs, BusyError, status_html, status_text

models = ModelRegistry()
runner = models.binding("text_to_image")
jobs = StudioJobs(ROOT / "logs" / "generation-state.json")
editor = None
QWEN_ROOT = ROOT.parents[1] / "inference/Qwen-Image"
LLM_ROOT = ROOT.parents[1] / "inference/LLM"
sys.path.insert(0, str(LLM_ROOT))
from app.chat import ChatService
voice = models.binding("speech")


def release_images():
    models.unload(except_ids=(models.spec("chat")["id"],))


def prepare_engine(engine):
    models.unload(except_ids=tuple(key for key, value in models.engines.items() if value is engine))


from app.privacy import get_vault
private_vault=get_vault(ROOT.parents[1])
chat = ChatService(jobs, release_images, engine=models.binding("chat"),
    engine_factory=lambda identity: models.engine("chat", identity), prepare_engine=prepare_engine,privacy=private_vault)
from app.orchestration import TitleOrchestrator
orchestration = TitleOrchestrator(models, chat)
chat.on_reply = orchestration.schedule
from app.coding import CodingService
coding = CodingService(jobs, chat, release_images)


def release_models(force=False):
    coding.unload()
    models.unload(force=force)


from app.audio import AudioService
audio = AudioService(models, jobs, release_models)
from app.settings import Settings
settings = Settings(sys.modules[__name__])
from app.plugins import PluginManager
plugins = PluginManager(sys.modules[__name__])
from app.privacy.service import PrivacyService
privacy=PrivacyService(sys.modules[__name__],private_vault)
privacy.start()
from app.chat_requests import ConversationRequests
chat.requests = ConversationRequests(chat, models, prepare_engine)


def before_edit():
    models.unload(except_ids=(models.spec("image_edit")["id"],))

SIZES = {"Draft · 512": 512**2, "Medium · 768": 768**2, "Full · 1024": 1024**2}
MEMORY = {"Low memory · recommended for 12 GB": "sequential",
          "Component offload · needs more VRAM": "model"}
PROMPTS = [
    "A tiny glass greenhouse in a mossy forest, glowing warmly at dusk, ferns and wildflowers, delicate architectural details, cinematic photography.",
    'A minimalist cream and forest-green poster with the words "MAKE SOMETHING" in large, perfectly readable letters, bold editorial typography, a small botanical illustration.',
    "An astronaut resting beside a quiet lake on an alien planet, two moons, soft lavender sky, painterly science fiction illustration, wide cinematic composition.",
]


def dimensions(size, ratio):
    w, h = fit_size(SIZES[size], ratio)
    return f"{w} × {h} pixels"


def generate(prompt, size, ratio, steps, cfg, seed, randomize, count, negative, memory, enqueue=False, model=None):
    selected = models.engine("text_to_image", model)
    spec = models.spec("text_to_image", model)
    label = "MOSS" if spec["id"] == "moss-sft" else spec["label"]
    if not selected.installed():
        raise gr.Error("The model download is incomplete. Use Settings > Models to finish it.")
    width, height = fit_size(SIZES[size], ratio)
    base_seed = secrets.randbelow(2**32) if randomize else int(seed)
    try:
        config = dict(prompt=prompt.strip(), negative_prompt=negative.strip(),
            width=width, height=height, steps=int(steps), cfg=float(cfg),
            seed=base_seed, num_images=1, offload=MEMORY[memory])
        selected.validate(config)
        if not 1 <= int(count) <= 4:
            raise ValueError("Create between one and four images.")

        def work(context):
            context.report(0, desc="Releasing chat model from memory…")
            prepare_engine(selected)
            all_images, downloads = [], []
            for index in range(int(count)):
                context.check()

                def report(value, desc="Working…", **_):
                    if isinstance(value, (tuple, list)):
                        fraction = 0.1 + 0.8 * value[0] / max(1, value[1])
                    else:
                        fraction = {"Loading model": 0.01, "Encoding prompt": 0.05,
                                    "Decoding image": 0.92, "Saving images and parameters": 0.98,
                                    "Complete": 1.0}.get(desc, float(value))
                    context.report((index + fraction) / int(count), desc=f"Image {index + 1}/{int(count)} · {desc}")

                paths, metadata, message = selected.generate(
                    dict(config, seed=(base_seed + index) % 2**32), report, preview=context.preview)
                all_images.extend(paths)
                downloads.extend([*paths, metadata])
                context.publish(label, all_images, downloads, message, base_seed)

        submit = jobs.submit if enqueue else jobs.start
        return submit(label, config["prompt"], base_seed, work, selected.unload)
    except (ValueError, RuntimeError) as exc:
        logging.exception("Generation failed")
        raise gr.Error(str(exc)) from exc


CSS = """
.gradio-container {max-width: 1440px !important; width: 100% !important; min-width: 0 !important; margin: auto;}
.gradio-container .main {width: 100% !important; min-width: 0 !important; padding: clamp(12px, 3vw, 32px) !important;}
.tabs {min-width: 0 !important; max-width: 100%;}
#masthead {padding: 22px 0 12px; border-bottom: 1px solid #d8dfd4; margin-bottom: 14px;}
#masthead .eyebrow {font: 600 11px/1.5 ui-monospace,monospace; letter-spacing: .2em; color: #5d7951;}
#masthead h1 {font-size: clamp(30px,4vw,48px); letter-spacing: -.04em; line-height: 1.15; margin: 8px 0;}
#masthead p {color: #64705f; margin: 0 0 8px;}
#create {min-height: 52px; font-size: 17px;}
#edit-image {min-height: 52px; font-size: 17px;}
#chat-send {min-height: 48px; font-size: 16px;}
#chat-messages {min-width: 0;}
#chat-messages pre {max-width: 100%; overflow-x: auto;}
#chat-messages .message {overflow-wrap: anywhere; min-width: 0;}
.shared-job {padding: 16px 18px; border: 1px solid #7d9b70; border-radius: 14px; margin: 8px 0;}
.shared-job p {margin: 8px 0; overflow-wrap: anywhere;}
.shared-job progress {display: block; width: 100%; height: 14px; accent-color: #5d9650; margin: 8px 0;}
.shared-job small {display: block; opacity: .8; overflow-wrap: anywhere;}
.dark #masthead p {color: #b8c8ae;}
.dark #masthead .eyebrow {color: #a8c896;}
@media (max-width: 640px) {
  #masthead {padding-top: 12px;}
  #masthead h1 {font-size: 32px;}
  #chat-messages {height: 420px !important;}
  #chat-input textarea {font-size: 16px !important;}
  #edit-result {height: 400px !important; min-height: 240px !important;}
  #moss-gallery {height: 400px !important; min-height: 240px !important;}
  #shared-library {height: 530px !important;}
  #shared-library .grid-container {grid-template-columns: repeat(2, minmax(0, 1fr)) !important;}
  #shared-library .grid-wrap {height: 480px !important;}
  #edit-input {height: 260px !important; min-height: 220px !important;}
  #live-preview {height: 280px !important;}
  #edit-result .image-container, #edit-input .image-container {height: 100% !important;}
  button {min-height: 44px; touch-action: manipulation;}
  .gr-accordion {overflow: hidden !important;}
  .tab-nav {overflow-x: auto; flex-wrap: nowrap;}
}
footer {display:none !important;}
"""


def build_app():
    global editor
    theme = gr.themes.Soft(primary_hue="green", secondary_hue="stone", neutral_hue="stone",
                           font=["Segoe UI", "Arial", "sans-serif"],
                           font_mono=["Consolas", "monospace"])
    with gr.Blocks(title="OpenGym", analytics_enabled=False) as app:
        gr.HTML('<header id="masthead"><div class="eyebrow">YOUR LOCAL AI PLAYGROUND</div>'
                '<h1>OpenGym</h1><p>A place for ideas. Chat, create and reimagine — on your own PC.</p></header>')
        with gr.Row():
            gr.Markdown("**Qwen Chat · MOSS · Qwen Image** · Local & offline")
            device = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CUDA unavailable"
            gr.Markdown(f"**{device}**")
        phone_file = ROOT / "phone-access.json"
        if phone_file.is_file():
            phone_url = json.loads(phone_file.read_text(encoding="utf-8-sig")).get("url")
            if phone_url:
                gr.Markdown(f"[Open on your phone ↗]({phone_url}/phone)")
        downloading = gr.Markdown(
            "**Model download in progress.** You can explore the controls now. Image creation will be available when installation finishes.",
            visible=not is_model_bundle(MODEL_DIR),
        )
        gr.Timer(15).tick(lambda: gr.update(visible=not is_model_bundle(MODEL_DIR)),
                          outputs=downloading, queue=False, api_name=False)
        shared_status = gr.HTML(status_html(jobs.snapshot()), elem_id="shared-generation")
        cancel_job = gr.Button("Stop current request · all devices", interactive=False, visible=False, elem_id="cancel-generation")
        live_preview = gr.Image(label="Live preview · updates after each step", interactive=False,
            visible=False, height=360, elem_id="live-preview", buttons=["fullscreen"])
        job_response = gr.JSON(visible=False)
        seen_job = gr.State(None)
        result_revisions = gr.State({})
        with gr.Tabs():
            with gr.Tab("Chat"):
                from app.legacy_chat_ui import add_chat
                chat_panel = add_chat(chat, jobs, job_response, seen_job)
            with gr.Tab("Create"):
                with gr.Row():
                    with gr.Column(scale=5, min_width=310):
                        prompt = gr.Textbox(label="Your idea", lines=6,
                            placeholder="A quiet mountain cabin at sunrise, a lake reflecting the golden sky, atmospheric photography…")
                        with gr.Row():
                            size = gr.Dropdown(list(SIZES), value="Draft · 512", label="Image size")
                            ratio = gr.Dropdown(["1:1", "3:2", "2:3", "16:9", "9:16", "4:3", "3:4"],
                                                value="1:1", label="Shape")
                        dims = gr.Markdown("512 × 512 pixels")
                        create = gr.Button("Create image", variant="primary", elem_id="create")
                        gr.Markdown("Start at 512 for a quick preview. Use 1024 for final images. "
                                    "The model loads on your first generation; CPU offloading adds time.")
                        with gr.Accordion("Fine-tune your image", open=False):
                            steps = gr.Slider(1, 100, value=50, step=1, label="Steps", info="50 recommended; fewer steps are faster.")
                            cfg = gr.Slider(1, 8, value=3, step=0.1, label="Prompt guidance")
                            negative = gr.Textbox(label="Negative prompt", value="", lines=2,
                                                   placeholder="Optional: describe what to avoid")
                            with gr.Row():
                                randomize = gr.Checkbox(True, label="New random seed each time")
                                seed = gr.Number(value=42, precision=0, minimum=0, maximum=2**32-1, label="Seed")
                            count = gr.Slider(1, 4, value=1, step=1, label="Number of images", info="Created one at a time to save memory.")
                            memory = gr.Dropdown(list(MEMORY), value=next(iter(MEMORY)), label="Memory mode")
                            release = gr.Button("Release model from memory", size="sm")
                        gr.Examples([[p] for p in PROMPTS], inputs=prompt, label="Try an idea", cache_examples=False)
                    with gr.Column(scale=7, min_width=310):
                        gallery = gr.Gallery(label="Your images", columns=1, height=620, elem_id="moss-gallery",
                                             object_fit="contain", buttons=["download", "fullscreen"],
                                             interactive=False, preview=True)
                        status = gr.Textbox(label="Progress", value="Ready when you are.", interactive=False)
                        stop_moss = gr.Button("Stop generation", interactive=False)
                        downloads = gr.File(label="Download images & settings", file_count="multiple", interactive=False)
            with gr.Tab("Edit image"):
                from app.legacy_qwen_ui import add_editor
                editor = add_editor(before_edit=before_edit, shared_library=True,
                                    jobs=jobs, job_response=job_response, engine=models.binding("image_edit"),
                                    resolve_engine=lambda identity: models.engine("image_edit", identity),
                                    prepare_engine=prepare_engine)
            with gr.Tab("Recent images") as library_tab:
                gr.Markdown("### Your shared image library\nEverything created with MOSS and Qwen Image, "
                            "on your phone or computer. The originals stay on this PC.")
                initial_images, initial_summary, _, _ = snapshot()
                library_page = gr.State(1)
                library_revision = gr.State("")
                library_summary = gr.Markdown(initial_summary)
                recent = gr.Gallery(value=initial_images, label="MOSS & Qwen Image", columns=4,
                                    height=650, object_fit="contain", buttons=["download", "fullscreen"],
                                    interactive=False, elem_id="shared-library", preview=False)
                with gr.Row():
                    previous_page = gr.Button("← Newer images", size="sm")
                    refresh = gr.Button("Refresh gallery", size="sm")
                    next_page = gr.Button("Older images →", size="sm")
                gr.Markdown("Browse every saved image, 24 per page. Download the original from its preview. "
                            "Images and their .meta files stay in **outputs/MOSS** and **outputs/Qwen-Image**.")
        library_outputs = [recent, library_summary, library_page, library_revision]

        def poll_library(page, revision):
            current = snapshot(page)
            return current if current[3] != revision else [gr.skip()] * 4

        gr.Timer(5).tick(poll_library, [library_page, library_revision], library_outputs,
                         queue=False, api_name=False, show_progress="hidden")
        app.load(snapshot, library_page, library_outputs, queue=False, api_name="image_library")
        library_tab.select(snapshot, library_page, library_outputs, queue=False, api_name=False)
        refresh.click(snapshot, library_page, library_outputs, queue=False, api_name=False)
        previous_page.click(lambda page: snapshot(page - 1), library_page, library_outputs, queue=False, api_name=False)
        next_page.click(lambda page: snapshot(page + 1), library_page, library_outputs, queue=False, api_name=False)
        for field in (size, ratio):
            field.change(dimensions, [size, ratio], dims, queue=False, api_name=False)
        start_event = create.click(generate, [prompt, size, ratio, steps, cfg, seed, randomize, count, negative, memory],
                     job_response, api_name="generate", queue=False, show_progress="hidden")

        panels = {"MOSS": {"create": create, "release": release, "cancel": stop_moss, "status": status,
                           "result": gallery, "downloads": downloads, "seed": seed}}
        if editor is not None:
            panels["Qwen Image"] = editor.controls
        sync_outputs = [shared_status, cancel_job, seen_job, result_revisions, live_preview]
        for panel in panels.values():
            sync_outputs.extend(panel[key] for key in ("create", "release", "cancel", "status", "result", "downloads", "seed"))

        def sync_generation(revisions):
            state = jobs.snapshot()
            revisions = dict(revisions or {})
            values = [status_html(state), gr.update(interactive=state["active"], visible=state["active"]), state["id"], revisions]
            preview = state.get("preview")
            if preview and state["active"] and Path(preview["image_path"]).is_file():
                if revisions.get("preview") != preview["revision"]:
                    values.append(gr.update(value=preview["image_path"], visible=True,
                        label=f"Live preview · step {preview['step']}/{preview['total']} · final image will be sharper"))
                    revisions["preview"] = preview["revision"]
                else:
                    values.append(gr.skip())
            else:
                values.append(gr.update(value=None, visible=False))
                revisions.pop("preview", None)
            for model, panel in panels.items():
                values.extend([gr.update(interactive=not state["active"]), gr.update(interactive=not state["active"]),
                               gr.update(interactive=state["active"]), status_text(state)])
                saved = state["results"].get(model)
                if saved and revisions.get(model) != saved["revision"]:
                    images = [path for path in saved["images"] if Path(path).is_file()]
                    files = [path for path in saved["files"] if Path(path).is_file()]
                    values.extend([images if model == "MOSS" else (images[0] if images else None), files, saved["seed"]])
                    revisions[model] = saved["revision"]
                else:
                    values.extend([gr.skip()] * 3)
            return values

        gr.Timer(1).tick(sync_generation, result_revisions, sync_outputs,
                         queue=False, api_name=False, show_progress="hidden")
        app.load(sync_generation, result_revisions, sync_outputs, queue=False, api_name=False)
        app.load(chat_panel["sync"], chat_panel["revision"], chat_panel["outputs"], queue=False, api_name=False)
        for event in chat_panel["events"]:
            event.then(sync_generation, result_revisions, sync_outputs, queue=False, api_name=False)
        start_event.then(sync_generation, result_revisions, sync_outputs, queue=False, api_name=False)
        if editor is not None:
            editor.start_event.then(sync_generation, result_revisions, sync_outputs, queue=False, api_name=False)
        for button, api_name in ((cancel_job, "cancel_generation"), (stop_moss, False)):
            button.click(jobs.cancel, seen_job, job_response, queue=False, api_name=api_name,
                         show_progress="hidden").then(sync_generation, result_revisions, sync_outputs,
                                                       queue=False, api_name=False)
        gr.Button(visible=False).click(jobs.snapshot, outputs=job_response, queue=False, api_name="generation_status")
        def guarded_release():
            try:
                return jobs.when_idle(lambda: release_models(force=True))
            except BusyError as exc:
                raise gr.Error(str(exc)) from exc

        release.click(guarded_release, outputs=status, queue=False, api_name=False)
    return app.queue(default_concurrency_limit=1, max_size=4), theme


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--owner-pid", type=int)
    args = parser.parse_args()
    if args.owner_pid:
        from process_lifetime import follow_parent
        follow_parent(args.owner_pid)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    app, theme = build_app()
    app.launch(server_name="127.0.0.1", server_port=args.port, share=False, prevent_thread_lock=True,
               inbrowser=args.browser, theme=theme, css=CSS,
               allowed_paths=[str(ROOT.parents[1] / "outputs"), str(QWEN_ROOT / "inputs"),
                              str(QWEN_ROOT / "cache" / "image-previews"),
                              str(QWEN_ROOT / "cache" / "live-previews")], show_error=True)
    from app.api import router
    app.server_app.include_router(router(sys.modules[__name__]))
    jobs.enable_idle_release(release_models)
    app.block_thread()


if __name__ == "__main__":
    main()
