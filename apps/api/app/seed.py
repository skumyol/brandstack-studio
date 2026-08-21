from app.core.security import hash_password, encrypt_secret
from app.db.session import Base, SessionLocal, engine
from app.models import Project, ProjectBrief, ProviderKey, User, WorkflowStep
from app.services.prompts import WORKFLOW_STEPS
import os

Base.metadata.create_all(bind=engine)
db = SessionLocal()

user = db.query(User).filter(User.email == "demo@brandstack.dev").first()
if not user:
    user = User(email="demo@brandstack.dev", name="Demo Strategist", password_hash=hash_password("password123"))
    db.add(user); db.commit(); db.refresh(user)

# Seed OpenRouter provider key from env (fallback, not default)
openrouter_key = os.environ.get("OPENROUTER_API_KEY", "")
if openrouter_key:
    existing = db.query(ProviderKey).filter(
        ProviderKey.user_id == user.id,
        ProviderKey.provider == "openrouter"
    ).first()
    if not existing:
        db.add(ProviderKey(
            user_id=user.id,
            provider="openrouter",
            label="OpenRouter (dev)",
            encrypted_api_key=encrypt_secret(openrouter_key),
            default_model="deepseek/deepseek-v4-pro-0813",
            is_default=True,
        ))
        db.commit()
        print("Seeded OpenRouter provider key (default).")
    else:
        print("OpenRouter provider key already exists.")

# Seed DeepSeek key from env if present
deepseek_key = os.environ.get("DEEPSEEK_API_KEY", "")
if deepseek_key:
    existing_ds = db.query(ProviderKey).filter(
        ProviderKey.user_id == user.id,
        ProviderKey.provider == "deepseek"
    ).first()
    if not existing_ds:
        db.add(ProviderKey(
            user_id=user.id,
            provider="deepseek",
            label="DeepSeek (dev)",
            encrypted_api_key=encrypt_secret(deepseek_key),
            default_model="deepseek-chat",
            is_default=False,
        ))
        db.commit()
        print("Seeded DeepSeek provider key.")

# Seed NVIDIA key from env if present
nvidia_key = os.environ.get("NVIDIA_API_KEY", "")
if nvidia_key:
    existing_nv = db.query(ProviderKey).filter(
        ProviderKey.user_id == user.id,
        ProviderKey.provider == "nvidia"
    ).first()
    if not existing_nv:
        db.add(ProviderKey(
            user_id=user.id,
            provider="nvidia",
            label="NVIDIA (dev)",
            encrypted_api_key=encrypt_secret(nvidia_key),
            default_model="mistralai/mistral-medium-3.5-128b",
            is_default=False,
        ))
        # Unset any other default keys
        other_keys = db.query(ProviderKey).filter(
            ProviderKey.user_id == user.id,
            ProviderKey.provider != "openrouter",
            ProviderKey.is_default == True,
        ).all()
        for k in other_keys:
            k.is_default = False
        db.commit()
        print("Seeded NVIDIA provider key.")
    else:
        print("NVIDIA provider key already exists.")

# Migration: ensure OpenRouter DeepSeek V4 is the default
or_key = db.query(ProviderKey).filter(
    ProviderKey.user_id == user.id,
    ProviderKey.provider == "openrouter"
).first()
if or_key:
    or_key.default_model = "deepseek/deepseek-v4-pro-0813"
    or_key.is_default = True
    other_defaults = db.query(ProviderKey).filter(
        ProviderKey.user_id == user.id,
        ProviderKey.provider != "openrouter",
        ProviderKey.is_default == True,
    ).all()
    for k in other_defaults:
        k.is_default = False
    db.commit()
    print("Configured OpenRouter DeepSeek V4 as default.")

project = db.query(Project).filter(Project.owner_id == user.id, Project.name == "Demo Hotel Brand").first()
if not project:
    project = Project(owner_id=user.id, name="Demo Hotel Brand", project_type="hotel", market="Beijing", client_name="Demo Client", operator_name="Independent Luxury Hotel", stage="strategy")
    db.add(project); db.commit(); db.refresh(project)
    db.add(ProjectBrief(project_id=project.id, content_markdown="# Demo Hotel Brand Brief\n\nA 60-key luxury lifestyle hotel near a major cultural institution. The brand should feel intellectual, calm, contemporary, locally grounded, and operationally practical.\n\n## Target Guests\n\n- culturally curious high-end leisure guests\n- creative professionals\n- discreet business travelers\n\n## Avoid\n\nSanctuary, oasis, hidden gem, timeless elegance, seamless journey."))
    for idx, (key, label) in enumerate(WORKFLOW_STEPS):
        status = "completed" if idx == 0 else "active" if idx == 1 else "blocked"
        db.add(WorkflowStep(project_id=project.id, step_key=key, label=label, order_index=idx, status=status))
    db.commit()

print("Seed complete.")
print("Email: demo@brandstack.dev")
print("Password: password123")
