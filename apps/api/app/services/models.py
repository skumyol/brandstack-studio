from app.schemas import ModelInfo

SUPPORTED_MODELS = [
    ModelInfo(provider="mock", model="mock-brandstack", label="Mock BrandStack", good_for=["local testing"]),
    ModelInfo(provider="openrouter", model="deepseek/deepseek-v4-pro-0813", label="DeepSeek V4 Pro 0813", good_for=["strategy", "reasoning", "drafting", "critique"]),
    ModelInfo(provider="openrouter", model="meta-llama/llama-3.3-70b-instruct:free", label="Llama 3.3 70B (free)", good_for=["testing"]),
    ModelInfo(provider="nvidia", model="mistralai/mistral-medium-3.5-128b", label="Mistral Medium 3.5 128B", good_for=["strategy", "drafting", "reasoning"]),
    ModelInfo(provider="nvidia", model="mistralai/mistral-large-3-675b-instruct-2512", label="Mistral Large 3 675B (multimodal)", good_for=["multimodal", "strategy", "vision", "pdf"]),
    ModelInfo(provider="openai", model="gpt-4.1", label="GPT-4.1", good_for=["strategy", "copy", "code"], supports_image_gen=True),
    ModelInfo(provider="openai", model="gpt-4.1-mini", label="GPT-4.1 Mini", good_for=["drafting"], supports_image_gen=True),
    ModelInfo(provider="anthropic", model="claude-3-5-sonnet-latest", label="Claude Sonnet", good_for=["strategy", "critique"]),
    ModelInfo(provider="deepseek", model="deepseek-chat", label="DeepSeek Chat", good_for=["drafting"]),
    ModelInfo(provider="deepseek", model="deepseek-reasoner", label="DeepSeek Reasoner", good_for=["reasoning"]),
    ModelInfo(provider="qwen", model="qwen-plus", label="Qwen Plus", good_for=["bilingual", "drafting"]),
    ModelInfo(provider="qwen", model="qwen-max", label="Qwen Max", good_for=["strategy", "bilingual"]),
]
