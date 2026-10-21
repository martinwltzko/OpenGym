"""Keep the successful installation transcript and remove this run's unused QA chats."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    directory = (ROOT.parent / "outputs" / "Qwen").resolve()
    checks = {
        "26dc96f4bb22453080589ae2f633c0fa": 0,
        "0a698338f19248ccad1b277de5915642": 6,
    }
    prompts = {"Mein Testwort lautet Sonnenblume. Bestätige es bitte in einem kurzen deutschen Satz.",
               "Wie lautete mein Testwort? Antworte nur mit dem Wort.",
               "Erkläre die Jahreszeiten ausführlich in mindestens 800 Wörtern."}
    for identifier, count in checks.items():
        meta = directory / f"{identifier}.meta"
        if not meta.exists():
            continue
        assert meta.resolve().parent == directory
        data = json.loads(meta.read_text(encoding="utf-8"))
        assert len(data["messages"]) == count
        assert all(m["content"] in prompts for m in data["messages"] if m["role"] == "user")
        for path in (meta, meta.with_suffix(".md")):
            assert path.resolve().parent == directory
            path.unlink(missing_ok=True)
    report = json.loads((ROOT / "logs" / "live-chat-check.json").read_text(encoding="utf-8"))
    meta = Path(report["conversation_meta"])
    assert meta.resolve().parent == directory
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["title"] = "Installationstest · Verlauf und Abbruch"
    meta.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Removed only this run's unused QA chats; the successful verification transcript is retained.")


if __name__ == "__main__":
    main()
