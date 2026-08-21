import json
import os
import shutil
import subprocess
from pathlib import Path

import click

WORKFLOW_FILES = [
    ("00_Project_Brief.md", "# Project Brief\n\n## Project\n- Name: {name}\n- Type: {ptype}\n\n## Market\n- \n\n## Audience\n- \n\n## Deliverables\n- \n"),
    ("01_Context_Analysis.md", "# Context Analysis\n\n## Site / Market Reading\n- \n\n## Competitive Landscape\n- \n\n## Cultural Context\n- \n"),
    ("02_Audience.md", "# Audience\n\n## Primary Segments\n- \n\n## Motivations\n- \n\n## Decision Triggers\n- \n"),
    ("03_Brand_Opportunity.md", "# Brand Opportunity\n\n## Strategic Tension\n- \n\n## Opportunity Space\n- \n"),
    ("04_Positioning.md", "# Positioning\n\n## Route A\n- \n\n## Route B\n- \n\n## Recommendation\n- \n"),
    ("05_Brand_Story.md", "# Brand Story\n\n## Narrative\n- \n"),
    ("06_Pillars.md", "# Brand Pillars\n\n1. \n2. \n3. \n4. \n"),
    ("07_Naming.md", "# Naming / Tagline\n\n## Routes\n- \n\n## Risks\n- \n"),
    ("08_Experience_Blueprint.md", "# Experience Blueprint\n\n## Journey Touchpoints\n- \n\n## Signature Experiences\n- \n"),
    ("09_Deck_Outline.md", "# Deck Outline\n\n## Slide Structure\n1. Cover\n2. Context\n3. Opportunity\n4. Positioning\n5. Story\n6. Pillars\n7. Experience\n8. Next Steps\n"),
    ("10_Feedback_Matrix.md", "# Feedback Matrix\n\n## Stakeholder Feedback\n| Stakeholder | Feedback | Action |\n|---|---|---|\n| | | |\n"),
    ("11_Decision_Log.md", "# Decision Log\n\n| Date | Decision | Rationale |\n|---|---|---|\n| | | |\n"),
]

PROJECT_TYPES = ["hotel", "retail", "place"]

INSTALL_TARGETS = {
    "claude": {
        "desc": "Copy command files to .claude/commands/",
        "source_subdir": "brandstack_back/commands",
        "dest": ".claude/commands",
    },
    "chatgpt": {
        "desc": "Print instructions for ChatGPT project upload",
        "source_subdir": None,
        "dest": None,
    },
}


@click.group()
def cli():
    """BrandStack Studio CLI — project folder generator and install tool."""
    pass


@cli.command()
def init():
    """Initialize BrandStack in the current directory."""
    config_dir = Path(".brandstack")
    if config_dir.exists():
        click.echo("BrandStack already initialized in this directory.")
        return
    config_dir.mkdir()
    (config_dir / "config.json").write_text(json.dumps({"projects": []}, indent=2))
    click.echo("BrandStack initialized. Use 'brandstack new' to create a project.")


@cli.command()
@click.argument("project_type", type=click.Choice(PROJECT_TYPES))
@click.argument("project_name")
def new(project_type, project_name):
    """Create a new project folder with workflow markdown files."""
    if not Path(".brandstack").exists():
        click.echo("Run 'brandstack init' first.")
        return

    folder_name = project_name.replace(" ", "_")
    project_dir = Path(folder_name)
    if project_dir.exists():
        click.echo(f"Directory '{folder_name}' already exists.")
        return

    project_dir.mkdir()
    for filename, template in WORKFLOW_FILES:
        content = template.format(name=project_name, ptype=project_type)
        (project_dir / filename).write_text(content)

    config_path = Path(".brandstack/config.json")
    config = json.loads(config_path.read_text())
    config["projects"].append({"name": project_name, "type": project_type, "path": folder_name})
    config_path.write_text(json.dumps(config, indent=2))

    click.echo(f"Created {folder_name}/ with {len(WORKFLOW_FILES)} workflow files.")


@cli.command()
@click.argument("target", type=click.Choice(list(INSTALL_TARGETS.keys())))
def install(target):
    """Install BrandStack commands into a target tool."""
    info = INSTALL_TARGETS[target]
    if target == "chatgpt":
        click.echo("ChatGPT Project Setup:")
        click.echo("1. Create a new ChatGPT project.")
        click.echo("2. Upload AGENCY_STYLE.md from brandstack_back/.")
        click.echo("3. Upload relevant command files from brandstack_back/commands/.")
        click.echo("4. Upload workflow templates as needed.")
        return

    source = Path(info["source_subdir"])
    dest = Path(info["dest"])
    if not source.exists():
        click.echo(f"Source directory '{source}' not found. Make sure brandstack_back/ is available.")
        return
    dest.mkdir(parents=True, exist_ok=True)
    for md_file in source.glob("*.md"):
        shutil.copy2(md_file, dest / md_file.name)
    click.echo(f"Installed {len(list(source.glob('*.md')))} command files to {dest}/")


@cli.command()
@click.argument("project_name")
@click.option("--format", "fmt", type=click.Choice(["markdown", "json"]), default="markdown")
def export(project_name, fmt):
    """Export project outputs from the project folder."""
    folder = Path(project_name.replace(" ", "_"))
    if not folder.exists():
        click.echo(f"Project folder '{folder}' not found.")
        return

    if fmt == "markdown":
        parts = []
        for md_file in sorted(folder.glob("*.md")):
            parts.append(md_file.read_text())
        output = "\n\n---\n\n".join(parts)
        out_path = folder / "export.md"
        out_path.write_text(output)
        click.echo(f"Exported to {out_path}")
    elif fmt == "json":
        slides = []
        for md_file in sorted(folder.glob("*.md")):
            title = md_file.stem.replace("_", " ")
            slides.append({"title": title, "body": md_file.read_text()})
        deck = {"document_type": "brand_strategy_deck", "project": project_name, "slides": slides}
        out_path = folder / "export.json"
        out_path.write_text(json.dumps(deck, indent=2))
        click.echo(f"Exported to {out_path}")


@cli.group()
def hermes():
    """Hermes agent setup and management."""
    pass


@hermes.command()
def setup():
    """Install Hermes CLI and configure BrandStack integration."""
    # 1. Check if hermes is installed
    hermes_bin = shutil.which("hermes")
    if hermes_bin:
        click.echo(f"  Hermes CLI found at: {hermes_bin}")
    else:
        click.echo("  Hermes CLI not found. Install it with:")
        click.echo("    npm install -g @anthropic-ai/hermes")
        click.echo("  Or set HERMES_BIN to the path of your hermes binary.")
        click.echo()

    # 2. Create .hermes_homes directory
    homes_dir = Path(".hermes_homes")
    if homes_dir.exists():
        click.echo(f"  Hermes homes directory already exists: {homes_dir}")
    else:
        homes_dir.mkdir(parents=True)
        click.echo(f"  Created Hermes homes directory: {homes_dir}")

    # 3. Copy skill bundle
    skills_source = Path("packages/hermes-skills/brandstack")
    if skills_source.exists():
        shared_skills = homes_dir / ".shared" / "skills" / "brandstack"
        shared_skills.mkdir(parents=True, exist_ok=True)
        skill_count = 0
        for md_file in skills_source.glob("*.md"):
            dest_file = shared_skills / md_file.name
            if not dest_file.exists() or dest_file.stat().st_size != md_file.stat().st_size:
                shutil.copy2(md_file, dest_file)
            skill_count += 1
        click.echo(f"  Skill bundle copied: {skill_count} skills → {shared_skills}")
        click.echo("  Skills are synced per-user at runtime by HermesBridge.")
    else:
        click.echo(f"  Warning: Skill bundle not found at {skills_source}")
        click.echo("  Run 'python scripts/generate_workflow_knowledge.py' to generate skills.")

    # 4. Print .env configuration
    click.echo()
    click.echo("  Add the following to your .env file:")
    click.echo("    HERMES_ENABLED=true")
    click.echo(f"    HERMES_BIN={hermes_bin or 'hermes'}")
    click.echo("    HERMES_HOME_ROOT=.hermes_homes")
    click.echo("    HERMES_TIMEOUT_SEC=120")
    click.echo("    HERMES_STREAMING_MODE=chunked")
    click.echo("    HERMES_CHUNK_SIZE=200")
    click.echo("    HERMES_CHUNK_DELAY_MS=10")
    click.echo("    HERMES_MAX_CONCURRENT=3")
    click.echo("    # For Docker mode, set:")
    click.echo("    # HERMES_DOCKER_CONTAINER=hermes-sidecar")
    click.echo()
    click.echo("  Hermes setup complete.")


@hermes.command()
def status():
    """Check Hermes installation and configuration status."""
    # 1. Check if hermes binary is available
    hermes_bin = shutil.which("hermes")
    if hermes_bin:
        click.echo(f"  Hermes CLI:  Found ({hermes_bin})")
    else:
        click.echo("  Hermes CLI:  Not found (set HERMES_BIN or install with 'npm install -g @anthropic-ai/hermes')")

    # 2. Check if .hermes_homes exists
    homes_dir = Path(".hermes_homes")
    if homes_dir.exists():
        user_dirs = list(homes_dir.iterdir())
        click.echo(f"  Hermes homes: {len(user_dirs)} user directory(s) in {homes_dir}")
    else:
        click.echo("  Hermes homes: Not created (run 'brandstack hermes setup')")

    # 3. Check skill bundle
    skills_source = Path("packages/hermes-skills/brandstack")
    if skills_source.exists():
        skills = list(skills_source.glob("*.md"))
        click.echo(f"  Skill bundle: {len(skills)} skills found")
    else:
        click.echo("  Skill bundle: Not found")

    # 4. Check .env configuration
    env_enabled = os.environ.get("HERMES_ENABLED", "false")
    click.echo(f"  HERMES_ENABLED: {env_enabled}")
    env_bin = os.environ.get("HERMES_BIN", "hermes")
    click.echo(f"  HERMES_BIN: {env_bin}")
    env_container = os.environ.get("HERMES_DOCKER_CONTAINER", "")
    if env_container:
        click.echo(f"  Mode: Docker (container: {env_container})")
    else:
        click.echo("  Mode: Direct (local binary)")


def main():
    cli()


if __name__ == "__main__":
    main()
