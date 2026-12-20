"""Resource selections preserve old access and narrow every runtime entry point."""

from pathlib import Path

from fastapi import HTTPException
import pytest

from deepglottt.core.errors import AccessError
from deepglottt.multi_user.knowledge_access import (
    current_kb_manager,
    list_visible_knowledge_bases,
    resolve_kb,
)
from deepglottt.services.skill.runtime import runtime_skills, skill_manifest
from deepglottt.services.skill.service import get_skill_service
from deepglottt.services.workspace import ContentWorkspaceService, WorkspaceError
from deepglottt.services.workspace.context import workspace_context
from deepglottt.services.workspace.knowledge import (
    knowledge_catalog,
    library_request,
    qualified_kb_id,
)
from deepglottt.services.workspace.resources import current_resources, resource_catalog
from deepglottt.tools.builtin import ReadSkillTool


def write_skill(root, name, text, *, always=False):
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(
        f"---\ndescription: {text}\nalways: {str(always).lower()}\n---\n{text}"
    )
