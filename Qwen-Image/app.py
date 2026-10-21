"""Standalone local image editor; OpenGym embeds the same panel."""
from local_paths import OUTPUT_DIR, ROOT, configure
configure()
import argparse
import gradio as gr
from qwen_ui import add_editor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=7861)
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    theme = gr.themes.Soft(primary_hue="green", secondary_hue="stone", neutral_hue="stone",
                           font=["Segoe UI", "Arial", "sans-serif"], font_mono=["Consolas", "monospace"])
    with gr.Blocks(title="Qwen Image Studio", analytics_enabled=False) as app:
        gr.Markdown("# Make it your own.\nQwen-Image 2.1 · Edit images on your computer.")
        add_editor()
    app.queue(default_concurrency_limit=1, max_size=4).launch(
        server_name="127.0.0.1", server_port=args.port, share=False, inbrowser=args.browser,
        theme=theme, allowed_paths=[str(OUTPUT_DIR), str(ROOT / "inputs"), str(ROOT / "cache" / "image-previews")],
        css=".gradio-container{max-width:1440px!important;margin:auto}footer{display:none!important}")


if __name__ == "__main__":
    main()
