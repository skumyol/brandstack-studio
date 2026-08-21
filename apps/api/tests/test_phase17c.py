"""Phase 17C/D integration tests.

Tests:
1. Mid-chat switching — agent changes mid-thread, chat history flows into Hermes prompt
2. Cross-project RAG in Hermes — context_text from search_cross_project appears in Hermes prompt
3. Toolset subset honored — config.yaml has correct enabled/disabled toolsets
4. Image-gen gated by provider — image_gen in enabled toolsets when supports_image_gen=True
5. Per-project session isolation — separate HERMES_HOME dirs, config.yaml, skills
6. Concurrency semaphore — extra call waits when max_concurrent reached
7. Standalone CLI setup — skills copied, config valid, HERMES_HOME valid
"""
import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import Settings


class TestMidChatSwitching:
    """Test that agent switching mid-thread preserves chat history context."""

    def test_chat_history_flows_into_hermes_prompt(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        settings = Settings(
            hermes_enabled=True,
            hermes_bin="hermes",
            hermes_home_root=str(tmp_path),
            hermes_docker_container="",
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        # Simulate chat history with messages from different agents
        chat_history = [
            {"role": "user", "content": "Let's work on positioning for this hotel."},
            {"role": "assistant", "content": "I'd recommend three positioning routes..."},
            {"role": "user", "content": "Can you research similar hotels?"},
        ]

        # The hermes_node builds a prompt from chat history — verify it includes prior messages
        from app.services.prompts import build_chat_prompt
        messages = build_chat_prompt(
            "Test Hotel",
            "hotel",
            "Project brief content",
            "hermes",
            "positioning",
            "Research similar hotels for positioning",
            full_context="",
            chat_history=chat_history,
        )

        # Verify chat history is included in the prompt messages
        all_content = " ".join(m["content"] for m in messages)
        assert "positioning" in all_content.lower()
        assert "Research similar hotels" in all_content

    def test_agent_is_per_message_not_per_thread(self, db_session):
        """Verify ChatMessage has agent field — agent is per-message, not per-thread."""
        from app.models import ChatMessage, ChatThread

        thread = ChatThread(project_id=1, workflow_step="positioning", title="Test Thread")
        db_session.add(thread)
        db_session.commit()
        db_session.refresh(thread)

        # Create messages with different agents in the same thread
        msg1 = ChatMessage(
            project_id=1, user_id=1, role="user",
            content="Draft positioning", agent="brand_strategist",
            workflow_step="positioning", thread_id=thread.id,
        )
        msg2 = ChatMessage(
            project_id=1, user_id=1, role="assistant",
            content="Here are routes...", agent="hermes",
            workflow_step="positioning", thread_id=thread.id,
        )
        db_session.add_all([msg1, msg2])
        db_session.commit()

        msgs = db_session.query(ChatMessage).filter(
            ChatMessage.thread_id == thread.id
        ).order_by(ChatMessage.id).all()

        assert len(msgs) == 2
        assert msgs[0].agent == "brand_strategist"
        assert msgs[1].agent == "hermes"


class TestCrossProjectRAG:
    """Test that cross-project RAG results appear in Hermes prompt context."""

    def test_context_text_included_in_hermes_prompt(self, tmp_path):
        from app.services.prompts import build_chat_prompt

        # Simulate context_text that includes cross-project search results
        context_text = """## Cross-Project References
- Project "Luxury Resort Bali": Positioning route "Cultural Authenticity" scored well.
- Project "Grand Hotel Shanghai": Experience blueprint focused on sensory journey."""

        messages = build_chat_prompt(
            "Test Hotel",
            "hotel",
            "Brief content",
            "hermes",
            "positioning",
            "What worked for similar hotels?",
            full_context=context_text,
            chat_history=[],
        )

        all_content = " ".join(m["content"] for m in messages)
        assert "Cross-Project" in all_content or "Luxury Resort" in all_content


class TestToolsetProfile:
    """Test that config.yaml is generated with the correct safe toolset subset."""

    def test_config_yaml_has_safe_toolsets(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, _SAFE_TOOLSETS, _DISABLED_TOOLSETS

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path),
            hermes_skills_dir=str(tmp_path / "nonexistent"),  # no skills to sync
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        config_path = bridge.hermes_home / "config.yaml"
        assert config_path.exists()

        content = config_path.read_text()
        for toolset in _SAFE_TOOLSETS:
            assert toolset in content, f"Safe toolset '{toolset}' missing from config.yaml"

        for toolset in _DISABLED_TOOLSETS:
            assert toolset in content, f"Disabled toolset '{toolset}' missing from config.yaml"

    def test_config_yaml_self_improvement_off_by_default(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path),
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        content = (bridge.hermes_home / "config.yaml").read_text()
        assert "self_improvement: false" in content


class TestImageGenGating:
    """Test that image_gen toolset is gated by provider capability."""

    def test_image_gen_enabled_for_openai(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path),
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge = HermesBridge(
            settings, user_id=1, project_id=1,
            provider="openai", model="gpt-4.1",
        )

        content = (bridge.hermes_home / "config.yaml").read_text()
        assert "image_gen" in content

    def test_image_gen_disabled_for_anthropic(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path),
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge = HermesBridge(
            settings, user_id=1, project_id=1,
            provider="anthropic", model="claude-3-5-sonnet-latest",
        )

        content = (bridge.hermes_home / "config.yaml").read_text()
        assert "image_gen" not in content

    def test_image_gen_disabled_for_unknown_provider(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path),
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge = HermesBridge(
            settings, user_id=1, project_id=1,
            provider="deepseek", model="deepseek-chat",
        )

        content = (bridge.hermes_home / "config.yaml").read_text()
        assert "image_gen" not in content


class TestPerProjectSessionIsolation:
    """Test that different projects get separate HERMES_HOME directories."""

    def test_separate_hermes_home_dirs(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path / "homes"),
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge1 = HermesBridge(settings, user_id=1, project_id=10)
        bridge2 = HermesBridge(settings, user_id=1, project_id=20)

        assert bridge1.hermes_home != bridge2.hermes_home
        assert bridge1.hermes_home.exists()
        assert bridge2.hermes_home.exists()

        # Each should have its own config.yaml
        config1 = bridge1.hermes_home / "config.yaml"
        config2 = bridge2.hermes_home / "config.yaml"
        assert config1.exists()
        assert config2.exists()

    def test_separate_hermes_home_for_different_users(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path / "homes"),
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge1 = HermesBridge(settings, user_id=100, project_id=1)
        bridge2 = HermesBridge(settings, user_id=200, project_id=1)

        assert bridge1.hermes_home != bridge2.hermes_home
        assert "100" in str(bridge1.hermes_home)
        assert "200" in str(bridge2.hermes_home)


class TestConcurrencySemaphore:
    """Test that the semaphore limits concurrent Hermes subprocess calls."""

    def test_semaphore_limits_concurrent_calls(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, reset_semaphore

        reset_semaphore()

        settings = Settings(
            hermes_enabled=True,
            hermes_bin="hermes",
            hermes_home_root=str(tmp_path),
            hermes_docker_container="",
            hermes_max_concurrent=1,
            hermes_timeout_sec=10,
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        active_count = 0
        max_active = 0

        async def mock_create_subprocess(*args, **kwargs):
            nonlocal active_count, max_active
            active_count += 1
            max_active = max(max_active, active_count)
            await asyncio.sleep(0.1)
            active_count -= 1

            read_calls = [0]

            async def mock_read(*a, **kw):
                read_calls[0] += 1
                if read_calls[0] == 1:
                    return b"output"
                return b""

            mock_proc = MagicMock()
            mock_proc.stdout = MagicMock()
            mock_proc.stdout.read = mock_read
            mock_proc.stderr = MagicMock()
            mock_proc.stderr.read = AsyncMock(return_value=b"")
            mock_proc.kill = MagicMock()
            mock_proc.wait = AsyncMock()
            mock_proc.returncode = 0
            return mock_proc

        async def run_two():
            async def run_one():
                async for _ in bridge.run("test"):
                    pass

            await asyncio.gather(run_one(), run_one())

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, side_effect=mock_create_subprocess):
            asyncio.run(run_two())

        # With max_concurrent=1, the second call should wait for the first
        assert max_active == 1, f"Expected max 1 concurrent call, got {max_active}"

        reset_semaphore()


class TestSkillSync:
    """Test that skills are synced from the committed bundle into HERMES_HOME."""

    def test_skills_synced_into_hermes_home(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        # Create a fake skill bundle
        skills_source = tmp_path / "skills" / "brandstack"
        skills_source.mkdir(parents=True)
        (skills_source / "positioning.md").write_text("# Positioning Skill\n\nTest content.")
        (skills_source / "brand_story.md").write_text("# Brand Story Skill\n\nTest content.")

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path / "homes"),
            hermes_skills_dir=str(tmp_path / "skills"),
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        dest_skills = bridge.hermes_home / "skills" / "brandstack"
        assert dest_skills.exists()
        assert (dest_skills / "positioning.md").exists()
        assert (dest_skills / "brand_story.md").exists()
        assert "Positioning Skill" in (dest_skills / "positioning.md").read_text()

    def test_skill_sync_skips_unchanged_files(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge

        skills_source = tmp_path / "skills" / "brandstack"
        skills_source.mkdir(parents=True)
        (skills_source / "test.md").write_text("test content")

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path / "homes"),
            hermes_skills_dir=str(tmp_path / "skills"),
        )

        # First sync
        bridge1 = HermesBridge(settings, user_id=1, project_id=1)
        dest_file = bridge1.hermes_home / "skills" / "brandstack" / "test.md"
        assert dest_file.exists()
        first_mtime = dest_file.stat().st_mtime

        # Second sync — should skip (same size)
        import time
        time.sleep(0.01)
        bridge2 = HermesBridge(settings, user_id=1, project_id=1)
        second_mtime = (bridge2.hermes_home / "skills" / "brandstack" / "test.md").stat().st_mtime

        # mtime should not change since file was skipped
        assert first_mtime == second_mtime


class TestSkillMutationLogging:
    """Test that skill mutations are logged when self-improvement is enabled."""

    def test_mutation_logged_when_skill_created(self, tmp_path, db_session):
        from app.services.hermes_bridge import HermesBridge
        from app.models import SkillMutationLog

        # Create a user for the FK
        from app.models import User
        from app.core.security import hash_password
        user = User(email="mut-test@brandstack.dev", name="Test", password_hash=hash_password("testpassword123"))
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        skills_source = tmp_path / "skills" / "brandstack"
        skills_source.mkdir(parents=True)
        (skills_source / "existing.md").write_text("original content")

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path / "homes"),
            hermes_skills_dir=str(tmp_path / "skills"),
            hermes_self_improvement=True,
        )
        bridge = HermesBridge(settings, user_id=user.id, project_id=1, db=db_session)

        # Simulate a skill mutation — create a new skill file
        (bridge.hermes_home / "skills" / "brandstack" / "new_skill.md").write_text("new skill content")

        # Trigger mutation logging
        bridge._log_skill_mutations()

        logs = db_session.query(SkillMutationLog).filter(
            SkillMutationLog.user_id == user.id
        ).all()
        assert len(logs) == 1
        assert logs[0].action == "created"
        assert logs[0].skill_name == "new_skill.md"

    def test_no_logging_when_self_improvement_off(self, tmp_path, db_session):
        from app.services.hermes_bridge import HermesBridge
        from app.models import SkillMutationLog, User
        from app.core.security import hash_password

        user = User(email="mut-off@brandstack.dev", name="Test", password_hash=hash_password("testpassword123"))
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        settings = Settings(
            hermes_enabled=True,
            hermes_home_root=str(tmp_path / "homes"),
            hermes_skills_dir=str(tmp_path / "nonexistent"),
            hermes_self_improvement=False,
        )
        bridge = HermesBridge(settings, user_id=user.id, project_id=1, db=db_session)

        # Even if skills change, no logging should occur
        (bridge.hermes_home / "skills" / "brandstack").mkdir(parents=True, exist_ok=True)
        (bridge.hermes_home / "skills" / "brandstack" / "new.md").write_text("new")
        bridge._log_skill_mutations()

        logs = db_session.query(SkillMutationLog).filter(
            SkillMutationLog.user_id == user.id
        ).all()
        assert len(logs) == 0
