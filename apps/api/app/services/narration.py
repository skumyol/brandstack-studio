from app.services.model_router import ModelRouter
from app.services.model_routing import resolve_model


def fallback_narration(title: str, content: str) -> str:
    summary = " ".join(content.split())[:280].rstrip(" .")
    return f"{title} introduces the core idea for this part of the presentation. {summary}." if summary else f"{title} introduces the next part of the presentation."


def narration_failed(narration: str) -> bool:
    return not narration.strip() or "All providers failed" in narration or "No API key" in narration


async def generate_narration(db, user, title: str, content: str) -> str:
    prompt = [
        {"role": "system", "content": "Write a conversational narration for a client presentation slide in 2-3 concise sentences. Do not use markdown headings."},
        {"role": "user", "content": f"Slide title: {title}\nSlide content:\n{content[:5000]}"},
    ]
    router = ModelRouter(db, user)
    provider, model = resolve_model("auto", "auto", "presentation", list(router._get_all_keys().keys()))
    narration = await router.complete(provider, model, prompt, temperature=0.3)
    narration = "\n".join(line for line in narration.splitlines() if not line.startswith("--- Falling back"))
    if narration_failed(narration):
        return fallback_narration(title, content)
    return narration.strip()
