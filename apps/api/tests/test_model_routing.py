import pytest
from app.services.model_routing import (
    resolve_model,
    get_step_category,
    STEP_CATEGORIES,
    MODEL_TIERS,
    CATEGORY_PROVIDER_PRIORITY,
    CATEGORY_TIER,
    DEFAULT_ROUTING_POLICY,
    provider_priority,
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
        assert m == MODEL_TIERS["openrouter"]["strong"] == MODEL_TIERS["openrouter"]["economy"]


ALL_KEYS = ["openrouter", "openai", "anthropic", "nvidia", "deepseek", "qwen"]


class TestCategoryPriority:
    """Best-first lists used by the "category" routing policy."""

    def test_strategy_prefers_openai(self):
        assert CATEGORY_PROVIDER_PRIORITY["strategy"][0] == "openai"

    def test_critique_prefers_anthropic(self):
        assert CATEGORY_PROVIDER_PRIORITY["critique"][0] == "anthropic"

    def test_extraction_prefers_deepseek(self):
        assert CATEGORY_PROVIDER_PRIORITY["extraction"][0] == "deepseek"

    def test_creative_prefers_nvidia(self):
        assert CATEGORY_PROVIDER_PRIORITY["creative"][0] == "nvidia"

    def test_structured_prefers_openai(self):
        assert CATEGORY_PROVIDER_PRIORITY["structured"][0] == "openai"


class TestRoutingPolicy:
    def test_default_policy_is_openrouter_first(self):
        assert DEFAULT_ROUTING_POLICY == "openrouter_first"

    def test_settings_default_matches(self):
        from app.core.config import Settings
        assert Settings().model_routing_policy == "openrouter_first"

    @pytest.mark.parametrize("category", list(CATEGORY_PROVIDER_PRIORITY))
    def test_openrouter_first_puts_openrouter_first_once(self, category):
        order = provider_priority(category, "openrouter_first")
        assert order[0] == "openrouter"
        assert order.count("openrouter") == 1
        assert order[1:] == [p for p in CATEGORY_PROVIDER_PRIORITY[category] if p != "openrouter"]

    @pytest.mark.parametrize("category", list(CATEGORY_PROVIDER_PRIORITY))
    def test_category_policy_uses_category_order(self, category):
        assert provider_priority(category, "category") == CATEGORY_PROVIDER_PRIORITY[category]

    def test_unknown_policy_falls_back_to_default(self):
        assert provider_priority("strategy", "bogus") == provider_priority("strategy", "openrouter_first")

    def test_unknown_category_uses_strategy(self):
        assert provider_priority("presentation", "category") == CATEGORY_PROVIDER_PRIORITY["strategy"]

    @pytest.mark.parametrize("step,expected", [
        ("positioning", "openai"),
        ("critique", "anthropic"),
        ("intake", "deepseek"),
        ("brainstorm", "nvidia"),
        ("deck_outline", "openai"),
    ])
    def test_category_policy_resolves_specialist_with_all_keys(self, step, expected):
        p, _ = resolve_model("auto", "auto", step, ALL_KEYS, policy="category")
        assert p == expected

    @pytest.mark.parametrize("step", ["positioning", "critique", "intake", "brainstorm", "deck_outline"])
    def test_openrouter_first_resolves_openrouter_with_all_keys(self, step):
        p, m = resolve_model("auto", "auto", step, ALL_KEYS, policy="openrouter_first")
        assert p == "openrouter"
        assert m == MODEL_TIERS["openrouter"]["strong"]

    def test_openrouter_first_without_openrouter_key_uses_category_order(self):
        p, _ = resolve_model("auto", "auto", "critique", ["nvidia", "anthropic", "openai"], policy="openrouter_first")
        assert p == "anthropic"

    def test_policy_read_from_settings(self, monkeypatch):
        from app.core.config import get_settings
        monkeypatch.setattr(get_settings(), "model_routing_policy", "category")
        p, _ = resolve_model("auto", "auto", "critique", ALL_KEYS)
        assert p == "anthropic"
        monkeypatch.setattr(get_settings(), "model_routing_policy", "openrouter_first")
        p, _ = resolve_model("auto", "auto", "critique", ALL_KEYS)
        assert p == "openrouter"

    def test_explicit_choice_ignores_policy(self):
        assert resolve_model("deepseek", "deepseek-chat", "critique", ALL_KEYS, policy="openrouter_first") == ("deepseek", "deepseek-chat")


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


class TestFastTier:
    """Quick follow-ups use a fast model; deliverables keep the strong tier."""

    def test_classify_turn(self):
        from app.services.model_routing import classify_turn
        for msg in ("Thanks!", "Got it.", "ok, shorter please", "谢谢", "明白了"):
            assert classify_turn(msg) == "quick", msg
        for msg in ("Why is route B stronger?", "Which name do you prefer?", "Write the full brand story", "Develop 3 positioning routes", "Red-team it", "Draft the client email",
                    "Which pillars overlap or lack proof? Tighten them.", "Run the seven naming tests and rank the names.",
                    "Suggest real typeface pairings and a palette with HEX values."):
            assert classify_turn(msg) == "deliverable", msg
        assert classify_turn("word " * 26) == "deliverable"

    @pytest.mark.parametrize("message", [
        "Which names have pronunciation risks?",
        "Which names have pronunciation or meaning risks in our target languages?",
        "Any cultural risks?", "Is this claim supported?", "What is missing?",
        "Why?", "Why not?", "B or C?", "Thanks, but which is stronger?",
        "这些名字有哪些发音风险？", "哪個定位更有說服力？", "", "   ",
    ])
    def test_analysis_and_ambiguous_followups_keep_step_tier(self, message):
        from app.services.model_routing import classify_turn
        turn = classify_turn(message, has_history=True)
        assert turn == "deliverable"
        assert resolve_model("auto", "auto", "naming", ["openrouter"], turn=turn) == (
            "openrouter", MODEL_TIERS["openrouter"]["strong"],
        )

    def test_first_message_in_thread_is_never_quick(self):
        from app.services.model_routing import classify_turn
        assert classify_turn("Why is route B stronger?", has_history=False) == "deliverable"

    def test_quick_turn_uses_fast_model_on_openrouter(self):
        from app.services.model_routing import MODEL_TIERS, resolve_model
        quick = resolve_model("auto", "auto", "positioning", ["openrouter"], turn="quick")
        full = resolve_model("auto", "auto", "positioning", ["openrouter"])
        assert quick == ("openrouter", MODEL_TIERS["openrouter"]["fast"])
        assert full[1] != quick[1]

    def test_explicit_model_is_respected_for_quick_turns(self):
        from app.services.model_routing import resolve_model
        assert resolve_model("openrouter", "qwen/qwen3.7-plus", "positioning", ["openrouter"], turn="quick") == ("openrouter", "qwen/qwen3.7-plus")
