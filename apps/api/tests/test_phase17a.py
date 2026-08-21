import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.config import Settings


class TestHermesBridge:
    def test_disabled_raises_error(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, HermesDisabledError
        settings = Settings(hermes_enabled=False, hermes_home_root=str(tmp_path))
        bridge = HermesBridge(settings, user_id=1, project_id=1)
        with pytest.raises(HermesDisabledError):
            asyncio.run(
                bridge.run("test prompt").__anext__()
            )

    def test_direct_mode_command(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = Settings(
            hermes_enabled=True,
            hermes_bin="hermes",
            hermes_home_root=str(tmp_path),
            hermes_docker_container="",
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)
        cmd = bridge._build_command("test prompt")
        assert cmd == ["hermes", "-z", "test prompt"]

    def test_docker_mode_command(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = Settings(
            hermes_enabled=True,
            hermes_bin="hermes",
            hermes_home_root=str(tmp_path),
            hermes_docker_container="hermes-sidecar",
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)
        cmd = bridge._build_command("test prompt")
        assert cmd == ["docker", "exec", "hermes-sidecar", "hermes", "-z", "test prompt"]

    def test_hermes_home_creation(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = Settings(hermes_home_root=str(tmp_path / "homes"))
        bridge = HermesBridge(settings, user_id=42, project_id=7)
        assert bridge.hermes_home.exists()
        assert bridge.hermes_home == tmp_path / "homes" / "42" / "7"

    def test_build_env_includes_hermes_home(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = Settings(hermes_home_root=str(tmp_path / "homes"))
        bridge = HermesBridge(settings, user_id=1, project_id=1)
        env = bridge._build_env()
        assert "HERMES_HOME" in env
        assert str(tmp_path / "homes" / "1" / "1") in env["HERMES_HOME"]

    def test_timeout_handling(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, HermesTimeoutError

        settings = Settings(
            hermes_enabled=True,
            hermes_bin="hermes",
            hermes_home_root=str(tmp_path),
            hermes_timeout_sec=0,
            hermes_skills_dir=str(tmp_path / "nonexistent"),
        )
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        async def slow_read(*args, **kwargs):
            await asyncio.sleep(10)
            return b""

        mock_proc = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.stdout.read = slow_read
        mock_proc.stderr = MagicMock()
        mock_proc.stderr.read = AsyncMock(return_value=b"")
        mock_proc.kill = MagicMock()
        mock_proc.wait = AsyncMock()
        mock_proc.returncode = -9

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            with pytest.raises(HermesTimeoutError):
                asyncio.run(
                    bridge.run("test").__anext__()
                )


class TestHermesRouting:
    def test_routes_to_hermes_when_enabled(self):
        from app.services.graph_nodes import should_route_to_hermes
        with patch("app.services.graph_nodes.get_settings") as mock:
            mock.return_value = MagicMock(hermes_enabled=True)
            assert should_route_to_hermes({"agent": "hermes"}) == "hermes"

    def test_routes_to_chat_when_disabled(self):
        from app.services.graph_nodes import should_route_to_hermes
        with patch("app.services.graph_nodes.get_settings") as mock:
            mock.return_value = MagicMock(hermes_enabled=False)
            assert should_route_to_hermes({"agent": "hermes"}) == "chat"

    def test_routes_to_chat_for_other_agents(self):
        from app.services.graph_nodes import should_route_to_hermes
        with patch("app.services.graph_nodes.get_settings") as mock:
            mock.return_value = MagicMock(hermes_enabled=True)
            assert should_route_to_hermes({"agent": "brand_strategist"}) == "chat"


class TestHermesPersona:
    def test_hermes_in_agents_dict(self):
        from app.services.prompts import AGENTS
        assert "hermes" in AGENTS
        assert "generalist" in AGENTS["hermes"].lower()


class TestHermesModelRouting:
    def test_hermes_bypass_returns_hermes_provider(self):
        from app.services.model_routing import resolve_model
        provider, model = resolve_model(
            "auto", "auto", "intake", ["openai"], agent="hermes"
        )
        assert provider == "hermes"
        assert model == "hermes-general"

    def test_non_hermes_agent_uses_normal_routing(self):
        from app.services.model_routing import resolve_model
        provider, model = resolve_model(
            "openai", "gpt-4", "intake", ["openai"], agent="brand_strategist"
        )
        assert provider == "openai"
        assert model == "gpt-4"


class TestHermesStatusEndpoint:
    def test_status_when_disabled(self, client, auth_headers):
        with patch("app.routers.hermes.get_settings") as mock:
            mock.return_value = MagicMock(
                hermes_enabled=False,
                hermes_docker_container="",
                hermes_streaming_mode="chunked",
            )
            resp = client.get("/hermes/status", headers=auth_headers)
            assert resp.status_code == 200
            data = resp.json()
            assert data["enabled"] is False
            assert data["mode"] == "direct"

    def test_status_when_enabled(self, client, auth_headers):
        with patch("app.routers.hermes.get_settings") as mock:
            mock.return_value = MagicMock(
                hermes_enabled=True,
                hermes_docker_container="hermes-sidecar",
                hermes_streaming_mode="chunked",
            )
            resp = client.get("/hermes/status", headers=auth_headers)
            assert resp.status_code == 200
            data = resp.json()
            assert data["enabled"] is True
            assert data["mode"] == "docker"
