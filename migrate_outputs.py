"""One-time migration to OpenWeights/outputs, without rewriting legacy PNGs."""
import json
from pathlib import Path
from output_store import ROOT, migrate_legacy, model_directory


def main():
    report = migrate_legacy()
    legacy = ROOT / "LLM" / "chats"
    destination = model_directory("Qwen")
    conversations = 0
    for source in legacy.glob("*.json"):
        if source.name == "index.json":
            continue
        data = json.loads(source.read_text(encoding="utf-8"))
        if data.get("id") != source.stem:
            raise RuntimeError("Unexpected legacy conversation name.")
        target = destination / f"{source.stem}.meta"
        if target.exists():
            raise RuntimeError("A conversation with this name already exists.")
        data["schema"] = "opengym.chat.v1"
        if not data.get("messages"):
            data["model"] = "Qwen3.8-27B"
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        markdown = [f"# {data['title']}\n\nModel: {data['model']}\n"]
        for message in data.get("messages", []):
            markdown.append(f"\n## {message['role'].title()}\n\n{message['content']}\n")
        target.with_suffix(".md").write_text("".join(markdown), encoding="utf-8")
        assert json.loads(target.read_text(encoding="utf-8"))["messages"] == data["messages"]
        source.unlink()
        conversations += 1
    old_index = legacy / "index.json"
    if old_index.exists():
        index = ROOT / "LLM" / "cache" / "chat-index.json"
        if not index.exists():
            index.write_bytes(old_index.read_bytes())
        old_index.unlink()
    if legacy.exists() and not any(legacy.iterdir()):
        legacy.rmdir()
    report["conversations_migrated"] = conversations
    (ROOT / "MOSS" / "logs" / "output-migration.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
