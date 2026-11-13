"""Workflow knowledge must reproduce from a clean checkout, without sibling repos."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]


def checkout_snapshot(tmp_path):
    checkout = tmp_path / 'checkout'
    (checkout / 'scripts').mkdir(parents=True)
    (checkout / 'apps/api/app/services').mkdir(parents=True)
    shutil.copytree(ROOT / 'packages', checkout / 'packages')
    shutil.copy(ROOT / 'scripts/generate_workflow_knowledge.py', checkout / 'scripts/generate_workflow_knowledge.py')
    shutil.copy(ROOT / 'apps/api/app/services/prompts.py', checkout / 'apps/api/app/services/prompts.py')
    return checkout


def test_clean_checkout_drift_check_needs_no_sibling_repository(tmp_path):
    checkout = checkout_snapshot(tmp_path)
    result = subprocess.run([sys.executable, 'scripts/generate_workflow_knowledge.py', '--check'], cwd=checkout, text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr


def test_missing_hermes_bundle_is_reported_as_drift(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location('workflow_knowledge_check', ROOT / 'scripts/generate_workflow_knowledge.py')
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    generator.HERMES_SKILLS_DIR = tmp_path / 'missing-skills'
    assert generator.check_drift() is True
    assert 'missing' in capsys.readouterr().out.lower()


def test_missing_command_cannot_overwrite_generated_knowledge(tmp_path):
    checkout = checkout_snapshot(tmp_path)
    prompts = checkout / 'apps/api/app/services/prompts.py'
    before = prompts.read_bytes()
    (checkout / 'packages/workflow-commands/naming.md').unlink()
    result = subprocess.run([sys.executable, 'scripts/generate_workflow_knowledge.py'], cwd=checkout, text=True, capture_output=True, timeout=10)
    assert result.returncode != 0
    assert 'missing' in (result.stdout + result.stderr).lower()
    assert prompts.read_bytes() == before
