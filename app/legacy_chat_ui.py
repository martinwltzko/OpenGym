"""OpenGym's shared, polling chat tab; the server owns streaming generation."""
import gradio as gr
from llm_engine import MODEL_LABEL, MODEL_NAME, MODEL_QUANTIZATION


def add_chat(service, jobs, job_response, seen_job):
    current = service.snapshot()
    revision = gr.State("")
    selected = gr.Textbox(value=current["current"], visible=False, label="Conversation ID")
    gr.Markdown("### A little space to think.\nAsk, write, code or work through an idea. "
                "Your conversation follows you between phone and PC.")
    with gr.Row():
        conversation = gr.Dropdown(choices=current["choices"], value=current["current"],
                                   label="Conversation", scale=5, min_width=200, elem_id="chat-conversations")
        new = gr.Button("＋ New chat", scale=1, min_width=120)
    chatbot = gr.Chatbot(value=current["messages"], label=f"{MODEL_LABEL} · local chat", height=470,
        elem_id="chat-messages", buttons=["copy"], layout="bubble", allow_tags=False)
    detail = gr.Markdown(current["detail"])
    downloading = gr.Markdown(current["download_status"],
                              visible=not current["installed"])
    message = gr.Textbox(label="Your message", placeholder="What would you like to explore?", lines=3, max_lines=10,
                         elem_id="chat-input")
    with gr.Row():
        send = gr.Button("Send message", variant="primary", elem_id="chat-send")
        stop = gr.Button("Stop reply", interactive=False)
        export = gr.DownloadButton("Download conversation", value=current["export_file"],
                                   interactive=bool(current["export_file"]))
    with gr.Accordion("Chat settings", open=False):
        gr.Markdown(f"**{MODEL_NAME} · {MODEL_QUANTIZATION} · 16K context**. Older exchanges leave the model's context "
                    "when a conversation grows long; the full conversation stays saved.")
        with gr.Row():
            length = gr.Dropdown([("Short · 512 tokens", 512), ("Standard · 1024 tokens", 1024),
                                  ("Long · 2048 tokens", 2048), ("Extended · 4096 tokens", 4096)],
                                 value=1024, label="Maximum reply length")
            temperature = gr.Slider(0, 1.5, value=0.7, step=0.1, label="Creativity")
        release = gr.Button("Release chat model from memory", size="sm")

    outputs = [chatbot, conversation, selected, detail, revision, send, stop, new, release, downloading, export]

    def sync(previous):
        state = jobs.snapshot()
        chat = service.snapshot()
        view_revision = f"{chat['revision']}:{state['id']}:{state['active']}"
        changed = previous != view_revision
        values = [gr.skip()] * 5
        if changed:
            values = [chat["messages"], gr.update(choices=chat["choices"], value=chat["current"], interactive=not state["active"]),
                      chat["current"], chat["detail"], view_revision]
        else:
            values[1] = gr.update(interactive=not state["active"])
        values.extend([gr.update(interactive=not state["active"] and chat["installed"]),
                       gr.update(interactive=state["active"]), gr.update(interactive=not state["active"]),
                       gr.update(interactive=not state["active"]),
                       gr.update(value=chat["download_status"], visible=not chat["installed"]),
                       (gr.update(interactive=False) if state["active"] else
                        gr.update(value=chat["export_file"], interactive=bool(chat["export_file"]))) if changed else gr.skip()])
        return values

    def submit(text, conversation_id, max_tokens, creativity):
        try:
            result = service.send(text, conversation_id, max_tokens, creativity)
            return "", result
        except (ValueError, RuntimeError) as exc:
            raise gr.Error(str(exc)) from exc

    def create_chat():
        try:
            service.new()
        except (ValueError, RuntimeError) as exc:
            raise gr.Error(str(exc)) from exc

    def select_chat(conversation_id):
        try:
            service.select(conversation_id)
        except (ValueError, RuntimeError) as exc:
            raise gr.Error(str(exc)) from exc

    def release_chat():
        try:
            jobs.when_idle(service.engine.unload)
        except RuntimeError as exc:
            raise gr.Error(str(exc)) from exc

    events = []
    for trigger in (send.click, message.submit):
        event = trigger(submit, [message, selected, length, temperature], [message, job_response],
                        queue=False, api_name="chat_send" if not events else False, show_progress="hidden")
        event.then(sync, revision, outputs, queue=False, api_name=False, show_progress="hidden")
        events.append(event)
    new.click(create_chat, queue=False, api_name="chat_new", show_progress="hidden").then(
        sync, revision, outputs, queue=False, api_name=False)
    conversation.input(select_chat, conversation, queue=False, api_name="chat_select", show_progress="hidden").then(
        sync, revision, outputs, queue=False, api_name=False)
    stop.click(jobs.cancel, seen_job, job_response, queue=False, api_name=False, show_progress="hidden")
    release.click(release_chat, queue=False, api_name=False)
    def clear_conversation():
        try:
            service.new()
        except (ValueError, RuntimeError) as exc:
            gr.Warning(str(exc))
        # The component's built-in clear action must never clear only one client.
        return sync(None)
    chatbot.clear(clear_conversation, outputs=outputs, queue=False, api_name=False, show_progress="hidden")
    gr.Button(visible=False).click(service.snapshot, outputs=job_response, queue=False, api_name="chat_state")
    gr.Timer(0.5).tick(sync, revision, outputs, queue=False, api_name=False, show_progress="hidden")
    return {"sync": sync, "revision": revision, "outputs": outputs, "events": events}
