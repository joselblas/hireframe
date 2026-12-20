#!/usr/bin/env python3
"""AI Core OS Python adapter for Hireframe.

Uses the Rust core via PyO3 bindings for shared infrastructure:
- Settings management
- Approval engine
- Execution runtime
- Workspace runtime

Hireframe retains its domain logic (recruitment, CV, agents).
This adapter provides access to shared Core OS capabilities.
"""
import json
import os
import sys
from typing import Any, Optional

# Add scripts directory to path for ai_core module
_scripts_dir = os.path.dirname(os.path.abspath(__file__))
if _scripts_dir not in sys.path:
    sys.path.insert(0, _scripts_dir)

try:
    import ai_core
    _CORE_AVAILABLE = True
except ImportError:
    _CORE_AVAILABLE = False
    ai_core = None


def is_core_available() -> bool:
    """Check if AI Core OS Rust bindings are available."""
    return _CORE_AVAILABLE


# ─── Settings Adapter ──────────────────────────────────────────────────────

class CoreSettingsAdapter:
    """Adapter for AI Core OS Settings via Rust bindings."""

    def __init__(self):
        if not _CORE_AVAILABLE:
            raise RuntimeError("AI Core OS bindings not available")
        self._manager = ai_core.SettingsManagerPy()

    def register_section(self, section_id: str, title: str, order: int,
                         definitions: list[dict], description: Optional[str] = None) -> None:
        """Register a settings section with Rust core."""
        definitions_json = json.dumps(definitions)
        section = ai_core.SettingsSectionPy(
            section_id, title, order, definitions_json, description
        )
        self._manager.register_section(section)

    def set_value(self, section_id: str, value_id: str, value: Any) -> list[str]:
        """Set a settings value with validation. Returns error messages."""
        value_json = json.dumps(value)
        errors_json = self._manager.set_value(section_id, value_id, value_json)
        return json.loads(errors_json)

    def get_value(self, section_id: str, value_id: str) -> Optional[dict]:
        """Get a settings value. Returns dict with value and errors."""
        result_json = self._manager.get_value(section_id, value_id)
        result = json.loads(result_json)
        return result if result else None

    def validate_section(self, section_id: str) -> dict[str, list[str]]:
        """Validate all values in a section."""
        errors_json = self._manager.validate_section(section_id)
        return json.loads(errors_json)

    def list_sections(self) -> list[dict]:
        """List all registered sections."""
        sections_json = self._manager.list_sections()
        return json.loads(sections_json)


# ─── Approvals Adapter ─────────────────────────────────────────────────────

class CoreApprovalsAdapter:
    """Adapter for AI Core OS Approval Engine via Rust bindings."""

    def __init__(self):
        if not _CORE_AVAILABLE:
            raise RuntimeError("AI Core OS bindings not available")
        self._engine = ai_core.ApprovalEnginePy()

    def create_workflow_gate_request(self, workflow_id: str, step_id: str,
                                      step_name: str, task_id: str,
                                      agent_id: Optional[str] = None) -> dict:
        """Create a workflow review gate approval request."""
        req_json = ai_core.create_workflow_gate_request_json(
            workflow_id, step_id, step_name, task_id, agent_id
        )
        return json.loads(req_json)

    def create_request(self, project_id: str, action: str, scope_type: str,
                       description: Optional[str] = None,
                       task_id: Optional[str] = None,
                       agent_id: Optional[str] = None,
                       risk_level: Optional[str] = None,
                       scope: Optional[dict] = None) -> dict:
        """Create an approval request through Rust core."""
        scope_json = json.dumps(scope) if scope else None
        req = ai_core.ApprovalRequestPy(
            action, scope_type, description, task_id, agent_id, risk_level, scope_json
        )
        created_json = self._engine.create_request(project_id, req)
        return json.loads(created_json)

    def get_pending_requests(self, project_id: str,
                              task_id: Optional[str] = None) -> list[dict]:
        """Get pending approval requests."""
        requests_json = self._engine.get_pending_requests(project_id, task_id)
        return json.loads(requests_json)

    def get_request(self, project_id: str, approval_id: str) -> Optional[dict]:
        """Get a specific approval request."""
        req_json = self._engine.get_request(project_id, approval_id)
        result = json.loads(req_json)
        return result if result else None

    def respond(self, project_id: str, approval_id: str, decision: str,
                note: Optional[str] = None, modified_text: Optional[str] = None,
                decided_by: str = "designer") -> None:
        """Respond to an approval request."""
        dec = ai_core.ApprovalDecisionPy(
            approval_id, decision, decided_by, note, modified_text
        )
        self._engine.respond(project_id, dec)

    def get_history(self, project_id: str,
                    task_id: Optional[str] = None) -> list[dict]:
        """Get approval history."""
        history_json = self._engine.get_history(project_id, task_id)
        return json.loads(history_json)


# ─── Execution Adapter ─────────────────────────────────────────────────────

class CoreExecutionAdapter:
    """Adapter for AI Core OS Execution Runtime via Rust bindings."""

    def __init__(self):
        if not _CORE_AVAILABLE:
            raise RuntimeError("AI Core OS bindings not available")
        self._runtime = ai_core.ExecutionRuntimePy()

    def list_providers(self) -> list[str]:
        """List registered provider IDs."""
        return self._runtime.list_providers()

    def execute(self, run_id: str, provider_id: str, prompt: str,
                model: Optional[str] = None,
                context: Optional[dict] = None) -> dict:
        """Execute a request through Rust core."""
        context_json = json.dumps(context) if context else None
        req = ai_core.ExecutionRequestPy(
            run_id, provider_id, prompt, model, context_json
        )
        result = self._runtime.execute(req)
        return dict(result) if result else {}

    def cancel(self, run_id: str) -> bool:
        """Cancel a running execution."""
        return self._runtime.cancel(run_id)

    def get_status(self, run_id: str) -> Optional[str]:
        """Get execution status."""
        return self._runtime.get_status(run_id)

    def shutdown(self) -> None:
        """Shutdown the execution runtime."""
        self._runtime.shutdown()


# ─── Workspace Adapter ─────────────────────────────────────────────────────

class CoreWorkspaceAdapter:
    """Adapter for AI Core OS Workspace Runtime via Rust bindings."""

    def __init__(self):
        if not _CORE_AVAILABLE:
            raise RuntimeError("AI Core OS bindings not available")
        self._runtime = ai_core.WorkspaceRuntimePy()

    def get_sessions(self) -> list[dict]:
        """Get all sessions."""
        sessions_json = self._runtime.get_sessions()
        return json.loads(sessions_json)

    def get_session(self, session_id: str) -> Optional[dict]:
        """Get a specific session."""
        session_json = self._runtime.get_session(session_id)
        result = json.loads(session_json)
        return result if result else None

    def get_artifacts(self, session_id: str) -> list[dict]:
        """Get artifacts for a session."""
        artifacts_json = self._runtime.get_artifacts(session_id)
        return json.loads(artifacts_json)


# ─── Factory Functions ─────────────────────────────────────────────────────

def create_settings_adapter() -> Optional[CoreSettingsAdapter]:
    """Create a settings adapter if Core OS is available."""
    if not _CORE_AVAILABLE:
        return None
    return CoreSettingsAdapter()


def create_approvals_adapter() -> Optional[CoreApprovalsAdapter]:
    """Create an approvals adapter if Core OS is available."""
    if not _CORE_AVAILABLE:
        return None
    return CoreApprovalsAdapter()


def create_execution_adapter() -> Optional[CoreExecutionAdapter]:
    """Create an execution adapter if Core OS is available."""
    if not _CORE_AVAILABLE:
        return None
    return CoreExecutionAdapter()


def create_workspace_adapter() -> Optional[CoreWorkspaceAdapter]:
    """Create a workspace adapter if Core OS is available."""
    if not _CORE_AVAILABLE:
        return None
    return CoreWorkspaceAdapter()


# ─── Self-Test ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("AI Core OS Python Adapter for Hireframe")
    print(f"Core available: {_CORE_AVAILABLE}")

    if _CORE_AVAILABLE:
        print(f"Contract version: {ai_core.contract_version}")
        print(f"Settings contract version: {ai_core.settings_contract_version}")

        # Test settings adapter
        settings = create_settings_adapter()
        if settings:
            print("Settings adapter created")

        # Test approvals adapter
        approvals = create_approvals_adapter()
        if approvals:
            print("Approvals adapter created")
            req = approvals.create_workflow_gate_request(
                "wf-test", "step-1", "Test Step", "run-1"
            )
            print(f"Created workflow gate: {req['action']}")

        # Test execution adapter
        execution = create_execution_adapter()
        if execution:
            print("Execution adapter created")
            print(f"Providers: {execution.list_providers()}")

        # Test workspace adapter
        workspace = create_workspace_adapter()
        if workspace:
            print("Workspace adapter created")
            print(f"Sessions: {len(workspace.get_sessions())}")
