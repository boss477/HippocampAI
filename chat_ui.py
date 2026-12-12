"""Gradio Brain Chat UI with configurable BrainVault USB export and health monitoring."""

from __future__ import annotations

import os
from pathlib import Path

import gradio as gr

from brain_flow import process_message
from brainvault import ENV_VAULT_DIR, ENV_VAULT_PASSWORD
from export_to_usb import export_memories_to_usb
from usb_health import format_usb_health, get_usb_health_plot

USER_ID = os.getenv("HIPPOCAMP_USER_ID", "demo-user")
SESSION_ID = os.getenv("HIPPOCAMP_SESSION_ID", "default")
DEFAULT_VAULT_DIR = os.getenv(ENV_VAULT_DIR, str(Path.cwd() / "BrainVault"))


def check_usb_health(drive_path: str = DEFAULT_VAULT_DIR):
    target = drive_path or DEFAULT_VAULT_DIR
    return format_usb_health(target), get_usb_health_plot(target)


def respond(message: str, history):
    history = history or []
    result = process_message(USER_ID, SESSION_ID, message)
    assistant = result["assistant"]
    memories = result["used_memories"]
    memory_text = "\n\n".join(memories) if memories else "No memory used"

    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": assistant})
    return "", history, memory_text, history


def export_memory(vault_dir: str, password: str):
    resolved_password = (password or os.getenv(ENV_VAULT_PASSWORD, "")).strip()
    if not resolved_password:
        return f"Enter a vault passphrase (or set {ENV_VAULT_PASSWORD}) before exporting."
    path = export_memories_to_usb(
        USER_ID,
        SESSION_ID,
        password=resolved_password,
        vault_dir=vault_dir or DEFAULT_VAULT_DIR,
    )
    return f"Encrypted memory exported to:\n{path}"


with gr.Blocks(title="Brain Chat") as demo:
    gr.Markdown("# Brain Chat")
    gr.Markdown("HippocampAI + local/OpenAI LLM + Redis + encrypted BrainVault USB export")

    history_state = gr.State([])

    with gr.Row():
        with gr.Column(scale=3):
            chatbot = gr.Chatbot(height=450)
            msg = gr.Textbox(label="Message", placeholder="Ask something...")

        with gr.Column(scale=1):
            memory_panel = gr.Textbox(label="Used Memories", lines=10)
            vault_input = gr.Textbox(label="Vault Path / Drive", value=DEFAULT_VAULT_DIR)
            pass_input = gr.Textbox(
                label="Vault Passphrase",
                type="password",
                placeholder=f"Or set {ENV_VAULT_PASSWORD}",
            )
            export_btn = gr.Button("Export Memory to BrainVault")
            export_output = gr.Textbox(label="Export Status")

            usb_btn = gr.Button("Check USB Health / Refresh Graph")
            usb_output = gr.Textbox(label="USB Health", lines=8)
            usb_plot = gr.Plot(label="USB Health Graph")

    msg.submit(
        respond,
        inputs=[msg, history_state],
        outputs=[msg, chatbot, memory_panel, history_state],
    )

    export_btn.click(export_memory, inputs=[vault_input, pass_input], outputs=export_output)
    usb_btn.click(check_usb_health, inputs=[vault_input], outputs=[usb_output, usb_plot])


if __name__ == "__main__":
    demo.launch()
