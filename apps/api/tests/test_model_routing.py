import pytest
from app.services.model_routing import (
    resolve_model,
    get_step_category,
    STEP_CATEGORIES,
    MODEL_TIERS,
    PROVIDER_PRIORITY,
    CATEGORY_TIER,
)


class TestStepCategories:
    def test_all_workflow_steps_have_categories(self):
        workflow_steps = [
            "intake", "context_analysis", "audience", "brand_opportunity",
            "positioning", "brand_story", "pillars", "naming",
            "experience_blueprint", "design_sensory_cues", "visual_identity_brief",
            "deck_outline", "critique", "client_review", "client_email",
            "final_handover", "brainstorm",
        ]
        for step in workflow_steps:
            assert step in STEP_CATEGORIES, f"Missing category for step: {step}"

    def test_get_step_category_default(self):
        assert get_step_category("unknown_step") == "strategy"

    def test_extraction_steps(self):
        assert get_step_category("intake") == "extraction"
        assert get_step_category("context_analysis") == "extraction"
        assert get_step_category("client_review") == "extraction"
        assert get_step_category("final_handover") == "extraction"

    def test_strategy_steps(self):
        assert get_step_category("brand_opportunity") == "strategy"
        assert get_step_category("positioning") == "strategy"
        assert get_step_category("naming") == "strategy"

    def test_creative_step(self):
        assert get_step_category("brainstorm") == "creative"

    def test_critique_step(self):
        assert get_step_category("critique") == "critique"

    def test_structured_steps(self):
        assert get_step_category("deck_outline") == "structured"
        assert get_step_category("client_email") == "structured"


class TestResolveModel:
    def test_explicit_provider_and_model_passes_through(self):
        p, m = resolve_model("openai", "gpt-4.1", "intake", ["openai"])
        assert p == "openai"
        assert m == "gpt-4.1"

    def test_mock_passes_through(self):
        p, m = resolve_model("mock", "mock-brandstack", "intake", [])
        assert p == "mock"
        assert m == "mock-brandstack"

    def test_auto_provider_strategy_step(self):
        """Strategy steps should prefer openai, then anthropic, then nvidia."""
        p, m = resolve_model("auto", "auto", "brand_opportunity", ["nvidia", "openai"])
        assert p == "openai"
        assert m == MODEL_TIERS["openai"]["strong"]

    def test_auto_provider_critique_step(self):
        """Critique steps should prefer anthropic."""
        p, m = resolve_model("auto", "auto", "critique", ["nvidia", "anthropic", "openai"])
        assert p == "anthropic"
        assert m == MODEL_TIERS["anthropic"]["strong"]

    def test_auto_provider_extraction_step(self):
        """Extraction steps should prefer deepseek (economy tier)."""
        p, m = resolve_model("auto", "auto", "intake", ["deepseek", "openai", "nvidia"])
        assert p == "deepseek"
        assert m == MODEL_TIERS["deepseek"]["economy"]

    def test_auto_provider_falls_back_to_first_available(self):
        """If no preferred providers available, use first available."""
        p, m = resolve_model("auto", "auto", "brand_opportunity", ["qwen"])
        assert p == "qwen"
        assert m == MODEL_TIERS["qwen"]["strong"]

    def test_auto_provider_no_providers_returns_mock(self):
        p, m = resolve_model("auto", "auto", "intake", [])
        assert p == "mock"

    def test_auto_model_with_explicit_provider(self):
        """Provider is explicit, model is auto — should pick right tier."""
        p, m = resolve_model("nvidia", "auto", "intake", ["nvidia"])
        assert p == "nvidia"
        assert m == MODEL_TIERS["nvidia"]["economy"]

    def test_auto_model_strategy_uses_strong_tier(self):
        p, m = resolve_model("nvidia", "auto", "positioning", ["nvidia"])
        assert p == "nvidia"
        assert m == MODEL_TIERS["nvidia"]["strong"]

    def test_auto_model_creative_uses_strong_tier(self):
        p, m = resolve_model("nvidia", "auto", "brainstorm", ["nvidia"])
        assert p == "nvidia"
        assert m == MODEL_TIERS["nvidia"]["strong"]

    def test_auto_model_structured_uses_strong_tier(self):
        p, m = resolve_model("deepseek", "auto", "deck_outline", ["deepseek"])
        assert p == "deepseek"
        assert m == MODEL_TIERS["deepseek"]["strong"]

    def test_auto_model_extraction_uses_economy_tier(self):
        p, m = resolve_model("openai", "auto", "client_review", ["openai"])
        assert p == "openai"
        assert m == MODEL_TIERS["openai"]["economy"]

    def test_openrouter_single_model_both_tiers(self):
        """OpenRouter has same model for both tiers — should work."""
        p, m = resolve_model("openrouter", "auto", "positioning", ["openrouter"])
        assert p == "openrouter"
        assert m == "meta-llama/llama-3.3-70b-instruct:free"


class TestProviderPriority:
    def test_strategy_prefers_openai(self):
        assert PROVIDER_PRIORITY["strategy"][0] == "openai"

    def test_critique_prefers_anthropic(self):
        assert PROVIDER_PRIORITY["critique"][0] == "anthropic"

    def test_extraction_prefers_deepseek(self):
        assert PROVIDER_PRIORITY["extraction"][0] == "deepseek"

    def test_creative_prefers_nvidia(self):
        assert PROVIDER_PRIORITY["creative"][0] == "nvidia"


class TestCategoryTier:
    def test_extraction_uses_economy(self):
        assert CATEGORY_TIER["extraction"] == "economy"

    def test_strategy_uses_strong(self):
        assert CATEGORY_TIER["strategy"] == "strong"

    def test_critique_uses_strong(self):
        assert CATEGORY_TIER["critique"] == "strong"

    def test_creative_uses_strong(self):
        assert CATEGORY_TIER["creative"] == "strong"

    def test_structured_uses_strong(self):
        assert CATEGORY_TIER["structured"] == "strong"
