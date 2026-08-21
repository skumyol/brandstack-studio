"""
HermesBridge — subprocess wrapper for the Hermes generalist agent.

Supports two execution modes:
  - Direct: asyncio.create_subprocess_exec(HERMES_BIN, "-z", prompt, ...)
  - Docker: asyncio.create_subprocess_exec("docker", "exec", container, "hermes", "-z", ...)

Per-user, per-project HERMES_HOME directories provide session isolation.
Streaming is chunked: stdout is read line-by-line and yielded in HERMES_CHUNK_SIZE chunks.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import shutil
from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import ProviderKey, User, SkillMutationLog
from app.core.security import decrypt_secret

log = logging.getLogger("brandstack")


class HermesDisabledError(Exception):
    """Raised when Hermes is not enabled."""
    pass


class HermesTimeoutError(Exception):
    """Raised when the Hermes subprocess exceeds the configured timeout."""
    pass


class HermesError(Exception):
    """Raised when the Hermes subprocess fails."""
    pass


# Module-level semaphore — initialized lazily based on settings
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore(settings: Settings) -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.hermes_max_concurrent)
    return _semaphore


def reset_semaphore() -> None:
    """Reset the module-level semaphore. Used in tests when settings change."""
    global _semaphore
    _semaphore = None


# Provider key env var mapping
_PROVIDER_ENV_VARS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "qwen": "DASHSCOPE_API_KEY",
}


# Safe toolset subset for Hermes
_SAFE_TOOLSETS = ["skills", "web", "memory", "session_search", "file", "vision", "todo", "clarify"]
_DISABLED_TOOLSETS = ["terminal", "browser", "code_execution", "computer_use"]


class HermesBridge:
    """Wraps subprocess calls to the Hermes CLI."""

    def __init__(
        self,
        settings: Settings,
        user_id: int,
        project_id: int,
        db: Session | None = None,
        provider: str = "",
        model: str = "",
    ):
        self.settings = settings
        self.user_id = user_id
        self.project_id = project_id
        self.db = db
        self.provider = provider
        self.model = model

        # Per-project HERMES_HOME: <HERMES_HOME_ROOT>/<user_id>/<project_id>/
        self.hermes_home = Path(settings.hermes_home_root) / str(user_id) / str(project_id)
        self.hermes_home.mkdir(parents=True, exist_ok=True)

        # Sync skills and write config on init
        self._sync_skills()
        self._write_config()

        # Snapshot skill hashes for mutation detection
        self._skill_hashes = self._compute_skill_hashes()

    def _sync_skills(self) -> None:
        """Copy committed skill bundle into HERMES_HOME/skills/brandstack/."""
        source = Path(self.settings.hermes_skills_dir) / "brandstack"
        if not source.exists():
            log.warning(f"HermesBridge: skill bundle not found at {source}")
            return

        dest = self.hermes_home / "skills" / "brandstack"
        dest.mkdir(parents=True, exist_ok=True)

        for md_file in source.glob("*.md"):
            dest_file = dest / md_file.name
            if dest_file.exists() and dest_file.stat().st_size == md_file.stat().st_size:
                # Skip if unchanged (size check avoids redundant I/O)
                continue
            shutil.copy2(md_file, dest_file)
            log.info(f"HermesBridge: synced skill {md_file.name}")

    def _supports_image_gen(self) -> bool:
        """Check if the current provider/model supports image generation."""
        from app.services.models import SUPPORTED_MODELS
        for m in SUPPORTED_MODELS:
            if m.provider == self.provider and m.model == self.model:
                return m.supports_image_gen
        return False

    def _write_config(self) -> None:
        """Generate Hermes config.yaml with safe toolset subset."""
        enabled = list(_SAFE_TOOLSETS)
        if self._supports_image_gen():
            enabled.append("image_gen")

        config_lines = [
            "toolsets:",
            f"  enabled: {enabled}",
            f"  disabled: {_DISABLED_TOOLSETS}",
            f"self_improvement: {str(self.settings.hermes_self_improvement).lower()}",
        ]
        config_content = "\n".join(config_lines) + "\n"

        config_path = self.hermes_home / "config.yaml"
        if config_path.exists():
            existing = config_path.read_text()
            if existing == config_content:
                return
        config_path.write_text(config_content)
        log.info(f"HermesBridge: wrote config.yaml to {config_path}")

    def _compute_skill_hashes(self) -> dict[str, str]:
        """Compute SHA256 hashes of all skill files in HERMES_HOME."""
        skills_dir = self.hermes_home / "skills" / "brandstack"
        if not skills_dir.exists():
            return {}
        hashes = {}
        for md_file in skills_dir.glob("*.md"):
            hashes[md_file.name] = hashlib.sha256(md_file.read_bytes()).hexdigest()
        return hashes

    def _log_skill_mutations(self) -> None:
        """Detect and log skill mutations if self-improvement is enabled."""
        if not self.settings.hermes_self_improvement or self.db is None:
            return

        current_hashes = self._compute_skill_hashes()
        all_keys = set(current_hashes.keys()) | set(self._skill_hashes.keys())

        for skill_name in all_keys:
            old_hash = self._skill_hashes.get(skill_name)
            new_hash = current_hashes.get(skill_name)

            if old_hash is None and new_hash is not None:
                action = "created"
            elif old_hash is not None and new_hash is None:
                action = "deleted"
            elif old_hash != new_hash:
                action = "updated"
            else:
                continue

            try:
                self.db.add(SkillMutationLog(
                    user_id=self.user_id,
                    project_id=self.project_id,
                    skill_name=skill_name,
                    action=action,
                    old_content_hash=old_hash or "",
                    new_content_hash=new_hash or "",
                ))
                self.db.commit()
                log.info(f"HermesBridge: skill mutation logged — {skill_name} {action}")
            except Exception as e:
                log.warning(f"HermesBridge: failed to log skill mutation: {e}")
                self.db.rollback()

    def _build_env(self) -> dict[str, str]:
        """Build environment variables for the Hermes subprocess."""
        env = os.environ.copy()
        env["HERMES_HOME"] = str(self.hermes_home)

        # Pass provider API keys if we have a DB session
        if self.db is not None:
            user = self.db.query(User).filter(User.id == self.user_id).first()
            if user:
                keys = self.db.query(ProviderKey).filter(
                    ProviderKey.user_id == self.user_id
                ).all()
                for row in keys:
                    env_var = _PROVIDER_ENV_VARS.get(row.provider)
                    if env_var:
                        try:
                            env[env_var] = decrypt_secret(row.encrypted_api_key)
                        except Exception:
                            pass

        return env

    def _build_command(self, prompt: str) -> list[str]:
        """Build the subprocess command for the configured execution mode."""
        if self.settings.hermes_docker_container:
            return [
                "docker", "exec",
                self.settings.hermes_docker_container,
                self.settings.hermes_bin, "-z", prompt,
            ]
        return [
            self.settings.hermes_bin, "-z", prompt,
        ]

    async def run(self, prompt: str) -> AsyncGenerator[str, None]:
        """Run Hermes with the given prompt, yielding output chunks.

        Streaming mode is determined by settings.hermes_streaming_mode:
          - "chunked": hermes -z runs to completion, output chunked (Phase 1)
          - "acp" (alias for "line"): line-by-line streaming (Phase 2)
          - "line": line-by-line streaming (Phase 2)

        Raises HermesDisabledError if Hermes is not enabled.
        Raises HermesTimeoutError if the subprocess exceeds the timeout.
        Raises HermesError if the subprocess fails.
        """
        if not self.settings.hermes_enabled:
            raise HermesDisabledError("Hermes agent is not enabled")

        if self.settings.hermes_streaming_mode in ("acp", "line"):
            async for chunk in self._run_line_stream(prompt):
                yield chunk
            self._log_skill_mutations()
            return

        async for chunk in self._run_chunked(prompt):
            yield chunk
        self._log_skill_mutations()

    async def _run_chunked(self, prompt: str) -> AsyncGenerator[str, None]:
        """Chunked streaming mode: hermes -z, output yielded in HERMES_CHUNK_SIZE pieces."""
        cmd = self._build_command(prompt)
        env = self._build_env()
        sem = _get_semaphore(self.settings)

        async with sem:
            log.info(f"HermesBridge: running command (mode={'docker' if self.settings.hermes_docker_container else 'direct'}, streaming=chunked)")

            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                )
            except FileNotFoundError as e:
                raise HermesError(f"Hermes binary not found: {e}")

            try:
                buffer = ""

                async def _read_stderr() -> str:
                    return (await proc.stderr.read()).decode("utf-8", errors="replace") if proc.stderr else ""

                stderr_task = asyncio.create_task(_read_stderr())

                while True:
                    try:
                        chunk = await asyncio.wait_for(
                            proc.stdout.read(4096),
                            timeout=self.settings.hermes_timeout_sec,
                        )
                    except asyncio.TimeoutError:
                        proc.kill()
                        await proc.wait()
                        raise HermesTimeoutError(
                            f"Hermes exceeded {self.settings.hermes_timeout_sec}s timeout"
                        )

                    if not chunk:
                        break

                    text = chunk.decode("utf-8", errors="replace")
                    buffer += text

                    # Yield in HERMES_CHUNK_SIZE pieces
                    while len(buffer) >= self.settings.hermes_chunk_size:
                        piece = buffer[:self.settings.hermes_chunk_size]
                        buffer = buffer[self.settings.hermes_chunk_size:]
                        yield piece

                        if self.settings.hermes_chunk_delay_ms > 0:
                            await asyncio.sleep(self.settings.hermes_chunk_delay_ms / 1000.0)

                # Yield remaining buffer
                if buffer:
                    yield buffer

                await proc.wait()

                stderr = await stderr_task
                if proc.returncode != 0:
                    raise HermesError(
                        f"Hermes exited with code {proc.returncode}: {stderr[:500]}"
                    )

            except HermesTimeoutError:
                stderr_task.cancel()
                raise
            except HermesError:
                stderr_task.cancel()
                raise
            except Exception as e:
                stderr_task.cancel()
                proc.kill()
                await proc.wait()
                raise HermesError(f"Hermes subprocess failed: {e}")

    async def _run_line_stream(self, prompt: str) -> AsyncGenerator[str, None]:
        """Line-by-line streaming mode: read stdout line-by-line for real-time output.

        Falls back to chunked mode if the subprocess fails to start.
        """
        cmd = self._build_command(prompt)
        env = self._build_env()
        sem = _get_semaphore(self.settings)

        async with sem:
            log.info(f"HermesBridge: running command (mode={'docker' if self.settings.hermes_docker_container else 'direct'}, streaming=line)")

            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                )
            except FileNotFoundError as e:
                raise HermesError(f"Hermes binary not found: {e}")

            try:
                async def _read_stderr() -> str:
                    return (await proc.stderr.read()).decode("utf-8", errors="replace") if proc.stderr else ""

                stderr_task = asyncio.create_task(_read_stderr())

                # Read stdout line-by-line for real-time streaming
                while True:
                    try:
                        line = await asyncio.wait_for(
                            proc.stdout.readline(),
                            timeout=self.settings.hermes_timeout_sec,
                        )
                    except asyncio.TimeoutError:
                        proc.kill()
                        await proc.wait()
                        raise HermesTimeoutError(
                            f"Hermes exceeded {self.settings.hermes_timeout_sec}s timeout"
                        )

                    if not line:
                        break

                    text = line.decode("utf-8", errors="replace")
                    if text.strip():
                        yield text

                await proc.wait()

                stderr = await stderr_task
                if proc.returncode != 0:
                    raise HermesError(
                        f"Hermes exited with code {proc.returncode}: {stderr[:500]}"
                    )

            except HermesTimeoutError:
                stderr_task.cancel()
                raise
            except HermesError:
                stderr_task.cancel()
                raise
            except Exception as e:
                stderr_task.cancel()
                proc.kill()
                await proc.wait()
                raise HermesError(f"Hermes subprocess failed: {e}")

    @staticmethod
    async def health_check(settings: Settings | None = None) -> bool:
        """Quick check if Hermes is available."""
        if settings is None:
            settings = get_settings()

        if not settings.hermes_enabled:
            return False

        if settings.hermes_docker_container:
            cmd = ["docker", "exec", settings.hermes_docker_container, settings.hermes_bin, "--version"]
        else:
            cmd = [settings.hermes_bin, "--version"]

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await asyncio.wait_for(proc.wait(), timeout=10)
            return proc.returncode == 0
        except Exception:
            return False
