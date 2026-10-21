"""Language-specific voice previews, cached centrally and generated in model-sized batches."""
import json
import threading
from pathlib import Path
from app.paths import OUTPUTS, PROJECT
from app.voice_contacts import contacts

LANGUAGE_CODES = {"Deutsch":"German", "Englisch":"English", "Chinesisch":"Chinese", "Japanisch":"Japanese",
    "Koreanisch":"Korean", "Französisch":"French", "Spanisch":"Spanish", "Italienisch":"Italian",
    "Portugiesisch":"Portuguese", "Russisch":"Russian"}
TEXTS = {
    "German":"Hallo! Dies ist eine Hörprobe meiner Stimme. Ich wünsche dir einen schönen Tag.",
    "English":"Hello! This is a preview of my voice. I hope you have a wonderful day.",
    "Chinese":"你好！这是我的声音试听。祝你今天过得愉快。",
    "Japanese":"こんにちは。これは私の声のサンプルです。素敵な一日をお過ごしください。",
    "Korean":"안녕하세요. 제 목소리 미리 듣기입니다. 오늘도 좋은 하루 보내세요.",
    "French":"Bonjour ! Voici un aperçu de ma voix. Je vous souhaite une très belle journée.",
    "Spanish":"¡Hola! Esta es una muestra de mi voz. Te deseo un día maravilloso.",
    "Italian":"Ciao! Questo è un esempio della mia voce. Ti auguro una splendida giornata.",
    "Portuguese":"Olá! Esta é uma amostra da minha voz. Desejo um ótimo dia para você.",
    "Russian":"Здравствуйте! Это образец моего голоса. Желаю вам прекрасного дня."
}


class VoicePreviews:
    def __init__(self, studio):
        self.studio = studio

    @staticmethod
    def catalog(items=None):
        items = contacts() if items is None else items
        by_id = {c["id"]:c for c in items}
        available = {c["id"]:{} for c in items}
        for meta in sorted((OUTPUTS / "TTS").glob("*.meta")):
            try:
                record = json.loads(meta.read_text(encoding="utf-8"))
                if not record.get("is_preview") or not meta.with_suffix(".wav").is_file():
                    continue
                identity = record.get("contact_id") or ("preset-"+record["speaker"] if record.get("speaker") else record.get("profile_id"))
                language = record.get("language")
                contact = by_id.get(identity)
                if not contact or language not in TEXTS:
                    continue
                if record.get("preview_fingerprint"):
                    if record["preview_fingerprint"] != contact["fingerprint"]:
                        continue
                elif contact["mode"] == "clone":
                    reference = PROJECT / "inference/TTS" / "voices" / (identity+".wav")
                    if (record.get("reference_text") != contact["config"]["transcript"]
                            or meta.stat().st_mtime < reference.stat().st_mtime):
                        continue
                available[identity][language] = {"file":meta.with_suffix(".wav").name,
                    "duration":record["duration"],"text":record["text"]}
            except (ValueError, OSError, KeyError, TypeError):
                continue
        return available

    def prepare(self, identity=None):
        def admitted():
            items = contacts()
            if identity:
                items = [c for c in items if c["id"] == identity]
                if not items:
                    raise ValueError("Stimmenprofil nicht verfügbar.")
            cached = self.catalog(items)
            requests = []
            # Keep all generations for one model together so it loads only once.
            for contact in sorted(items, key=lambda c:c["mode"]):
                for label in contact["languages"]:
                    language = LANGUAGE_CODES[label]
                    if language in cached[contact["id"]]:
                        continue
                    request = {"mode":contact["mode"],"speaker":contact["speaker"] or "Ryan", "language":language,
                        "text":TEXTS[language],"instruct":"","is_preview":True,"contact_id":contact["id"],
                        "contact_name":contact["name"],"preview_fingerprint":contact["fingerprint"]}
                    if contact["mode"] == "clone":
                        request.update(reference=str(PROJECT/"inference/TTS"/"voices"/(contact["id"]+".wav")),
                            reference_text=contact["config"]["transcript"],profile_id=contact["id"],profile_name=contact["name"])
                    requests.append(request)
            if not requests:
                return {"ready":True,"missing":0}
            def work(context):
                self.studio.release_models()
                result = self.studio.voice.generate({"mode":requests[0]["mode"],"preview_items":requests}, context)
                for clip in result["clips"]:
                    metadata = clip["metadata"]
                    if metadata.get("profile_id") and metadata["language"] == "German":
                        from app.voice_contacts import patch_profile
                        patch_profile(metadata["profile_id"],preview_file=Path(clip["path"]).name)
                context.publish("Qwen3 TTS", [], [c["path"] for c in result["clips"]], "Sprach-Hörproben gespeichert.", 0)
            job = self.studio.jobs.start("Qwen3 TTS", f"{len(requests)} Sprach-Hörproben", 0, work,
                self.studio.voice.unload, kind="audio")
            return {"ready":False,"missing":len(requests),"job":job}
        return self.studio.jobs.when_idle(admitted)
