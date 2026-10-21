"""An upload-and-edit panel reusable in OpenGym or the standalone Qwen app."""
import logging
import secrets
from pathlib import Path
import gradio as gr
from qwen_backend import Editor, SIZES, history, installation_ready
from image_inputs import UPLOAD_EXTENSIONS, prepare_upload


def add_editor(before_edit=None, shared_library=False, jobs=None, job_response=None, engine=None,
               resolve_engine=None, prepare_engine=None):
    editor = engine if engine is not None else Editor()
    def ready():
        return editor.installed()
    saved = history()
    latest = Path(saved[0]) if saved else None
    latest_files = ([str(p) for p in (latest, latest.with_suffix(".meta"))
                     if p.is_file()] if latest else None)
    with gr.Row():
        with gr.Column(scale=5, min_width=310):
            gr.Markdown("### Give your image a new direction\nUpload a picture, then describe what should change. "
                        "Qwen keeps the first image as the canvas.")
            upload = gr.UploadButton("Choose photo · including iPhone HEIC", file_types=UPLOAD_EXTENSIONS,
                                     type="filepath", file_count="single")
            image = gr.Image(label="Image to edit", type="filepath", image_mode=None, format="png",
                             sources=["upload", "clipboard"], height=300, elem_id="edit-input")
            gr.Markdown("PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF and iPhone HEIC/HEIF. "
                        "Photos rotate automatically. For animations and multi-page files, the main/first image is used.")
            instruction = gr.Textbox(label="What would you like to change?", lines=4,
                placeholder="Make it a snowy winter morning. Keep the composition and the greenhouse unchanged.")
            with gr.Row():
                size = gr.Dropdown(list(SIZES), value="Standard · 1024", label="Output size",
                                   info="Keeps the shape of your first image.")
                steps = gr.Slider(10, 50, value=25, step=1, label="Steps", info="25 to start; 40 for more refinement.")
            create = gr.Button("Edit image", variant="primary", elem_id="edit-image")
            with gr.Accordion("More control", open=False):
                refs = gr.File(label="Additional reference images (optional, up to 9)",
                               file_count="multiple", file_types=UPLOAD_EXTENSIONS, type="filepath")
                gr.Markdown("Refer to your main picture as `<image1>`, then `<image2>`, `<image3>`, and so on. "
                            "For example: Put the chair from `<image2>` into the room in `<image1>`.")
                randomize = gr.Checkbox(True, label="New random seed each time")
                seed = gr.Number(value=42, precision=0, minimum=0, maximum=2**32-1, label="Seed")
                release = gr.Button("Release Qwen from memory", size="sm")
            gr.Examples([[p] for p in [
                "Change the scene to a snowy winter morning. Keep the subject and composition the same.",
                "Turn this image into a detailed watercolor painting. Preserve the composition.",
                "Change the lighting to a warm golden sunset. Keep everything else the same.",
                "Remove the background and make it transparent. Preserve the subject exactly.",
            ]], inputs=instruction, label="Try an edit", cache_examples=False)
            gr.Markdown("**Qwen-Image 2.1 · Local & offline**\n\nYour reference images stay on this computer. "
                        "The first edit loads the models; larger images take longer.")
        with gr.Column(scale=7, min_width=310):
            result = gr.Image(value=str(latest) if latest else None, label="Edited image", type="filepath", height=620, interactive=False,
                              buttons=["download", "fullscreen"], elem_id="edit-result")
            with gr.Row():
                use_result = gr.Button("Use result for another edit", size="sm")
                cancel = gr.Button("Stop edit", size="sm")
            status = gr.Textbox(label="Progress", interactive=False,
                               value=("Latest saved edit loaded. Ready when you are." if latest else "Ready when you are.")
                               if ready() else "Qwen installation is in progress. You can explore the editor now.")
            downloads = gr.File(value=latest_files, label="Download image & settings", file_count="multiple", interactive=False)
    with gr.Accordion("Recent edits", open=False, visible=not shared_library):
        recent = gr.Gallery(value=history(), columns=4, height=400, object_fit="contain", interactive=False,
                            label="Saved edits", buttons=["download", "fullscreen"])
        refresh = gr.Button("Refresh edits", size="sm")
        gr.Markdown("Images, settings and reference copies are saved inside **Qwen-Image**.")
    if shared_library:
        gr.Markdown("All MOSS creations and Qwen edits are together in **Recent images**, shared across your devices.")
    ready_timer = gr.Timer(15, active=not ready())

    def check_ready():
        if ready():
            return gr.update(value="Ready when you are."), gr.update(active=False)
        return gr.skip(), gr.skip()

    ready_timer.tick(check_ready, outputs=[status, ready_timer], queue=False, api_name=False)

    def preview(file):
        try:
            return prepare_upload(file)
        except ValueError as exc:
            raise gr.Error(str(exc)) from exc

    upload.upload(preview, upload, image, queue=False, api_name="prepare_image")
    image.upload(preview, image, image, queue=False, api_name=False)

    def edit(image, instruction, size, steps, refs, randomize, seed, progress=gr.Progress()):
        try:
            if not image:
                raise ValueError("Upload an image to edit first.")
            if not instruction or not instruction.strip():
                raise ValueError("Describe the change you want to make.")
            if not ready():
                raise ValueError("Qwen is still installing. Run Qwen-Image/Install.bat to finish or resume.")
            if before_edit:
                before_edit()
            chosen_seed = secrets.randbelow(2**32) if randomize else int(seed)
            path, files, metadata = editor.edit([image, *(refs or [])], instruction, SIZES[size], int(steps), chosen_seed, progress)
            return path, files, f"Saved · {metadata['width']} × {metadata['height']} · {metadata['seconds']:.1f} seconds · seed {chosen_seed}", chosen_seed, history()
        except (OSError, ValueError, RuntimeError) as exc:
            logging.exception("Image edit failed")
            raise gr.Error(str(exc)) from exc

    inputs = [image, instruction, size, steps, refs, randomize, seed]
    if jobs is None:
        create.click(edit, inputs, [result, downloads, status, seed, recent], api_name="edit_image",
                     concurrency_id="model", concurrency_limit=1, scroll_to_output=True)
        cancel.click(editor.cancel, outputs=status, queue=False, api_name=False)
        release.click(editor.unload, outputs=status, concurrency_id="model", api_name=False)
    else:
        def start_edit(image, instruction, size, steps, refs, randomize, seed, enqueue=False, on_complete=None, model=None):
            try:
                selected = resolve_engine(model) if resolve_engine else editor
                if not image or not Path(image).is_file():
                    raise ValueError("Upload an image to edit first.")
                if not instruction or not instruction.strip():
                    raise ValueError("Describe the change you want to make.")
                if not selected.installed():
                    raise ValueError("Finish the Qwen installation first.")
                if not 10 <= int(steps) <= 50 or len(refs or []) > 9:
                    raise ValueError("Use 10–50 steps and at most nine additional references.")
                # Queued edits retain their own normalized inputs if a gallery original is later deleted.
                prepared = [prepare_upload(path) for path in [image, *(refs or [])]]
                image, refs = prepared[0], prepared[1:]
                chosen_seed = secrets.randbelow(2**32) if randomize else int(seed)

                def work(context):
                    context.report(0, desc="Preparing Qwen Image…")
                    if prepare_engine:
                        prepare_engine(selected)
                    elif before_edit:
                        before_edit()
                    context.check()
                    path, files, metadata = selected.edit([image, *(refs or [])], instruction,
                        SIZES[size], int(steps), chosen_seed, context.report, preview=context.preview)
                    context.publish("Qwen Image", [path], files,
                        f"Saved · {metadata['width']} × {metadata['height']} · seed {chosen_seed}", chosen_seed)
                    if on_complete:
                        on_complete(path)

                submit = jobs.submit if enqueue else jobs.start
                return submit("Qwen Image", instruction.strip(), chosen_seed, work, selected.unload)
            except (OSError, ValueError, RuntimeError) as exc:
                raise gr.Error(str(exc)) from exc

        editor.submit_edit = start_edit
        editor.start_event = create.click(start_edit, inputs, job_response, api_name="edit_image",
                                          queue=False, show_progress="hidden")
        cancel.click(jobs.cancel, outputs=job_response, queue=False, api_name=False, show_progress="hidden")

        def release_idle():
            try:
                return jobs.when_idle(editor.unload)
            except RuntimeError as exc:
                raise gr.Error(str(exc)) from exc

        release.click(release_idle, outputs=status, queue=False, api_name=False)
        editor.controls = {"create": create, "release": release, "cancel": cancel, "status": status,
                           "result": result, "downloads": downloads, "seed": seed}
    use_result.click(lambda value: value if value else gr.skip(), result, image, queue=False, api_name=False)
    refresh.click(history, outputs=recent, queue=False, api_name=False)
    return editor
