import sys
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import ai_switch
import agent_workflows
import cli_agent_runner


def test_antigravity_supported_and_capabilities():
    info = cli_agent_runner.AGENT_CONTRACTS["antigravity"]
    assert info["supported"] is True
    assert "text_only" in info["modes"]
    assert "workspace_rw" in info["modes"]
    caps = cli_agent_runner.get_agent_capabilities("antigravity", mcp_browser_enabled=True)
    assert caps["workspace_rw"] is True
    assert caps["browser_access"] is True
    assert caps["mcp_client"] is True


def test_antigravity_command_builders():
    cmd_text = cli_agent_runner._build_argv(
        "antigravity", "/usr/local/bin/agy", "text_only", model="gemini-neon", prompt="hello"
    )
    assert cmd_text[:2] == ["/usr/local/bin/agy", "--mode"]
    assert "auto" in cmd_text
    assert "--sandbox" in cmd_text
    assert "--model" in cmd_text
    assert "gemini-neon" in cmd_text
    assert cmd_text[-2:] == ["-p", "hello"]

    cmd_ws = cli_agent_runner._build_argv(
        "antigravity",
        "/usr/local/bin/agy",
        "agent_execution",
        prompt="apply",
        extra_dirs=["/tmp/cv"],
        resume_id="sess-1",
    )
    assert "--dangerously-skip-permissions" in cmd_ws
    assert "--add-dir" in cmd_ws and "/tmp/cv" in cmd_ws
    assert "--resume" in cmd_ws and "sess-1" in cmd_ws


def test_ai_switch_resolves_antigravity():
    with patch.object(ai_switch, "_cards", return_value=[{"id": "antigravity", "setup_id": "antigravity", "kind": "cli", "name": "Antigravity CLI"}]):
        assert ai_switch.match_name("use antigravity please") == "antigravity"
        assert ai_switch.match_name("run with agy") == "antigravity"


def test_run_full_application_prep_with_antigravity_uses_hooks_and_mcp_browser(tmp_path):
    (tmp_path / "cv").mkdir()
    master = tmp_path / "cv" / "CV-Master-EN.docx"
    master.write_bytes(b"PK\x03\x04dummy")
    (tmp_path / "career-context.md").write_text("Name: Jose L Blas\n", encoding="utf-8")
    (tmp_path / "hooks.csv").write_text("id,hook,grade,status\nh1,Test hook,R,placed\n", encoding="utf-8")

    captured = {}

    def fake_start_session(data_dir, wf_type, prompt, **kwargs):
        captured["prompt"] = prompt
        captured["preferred_provider"] = kwargs.get("preferred_provider")
        return {"ok": True, "session": {"id": "s1", "status": "completed", "agent_id": "antigravity"}}

    with patch.object(agent_workflows.agent_sessions, "find_resumable_session", return_value=None), \
         patch.object(agent_workflows.agent_sessions, "start_session", side_effect=fake_start_session), \
         patch.object(agent_workflows, "_finalize_full_prep_turn", return_value={"ok": True, "phase": "ready_to_submit"}):
        res = agent_workflows.run_full_application_prep(
            tmp_path,
            {"company": "Ashby", "role": "Design Engineer", "url": "https://jobs.ashbyhq.com/ashby/1"},
            master_cv_path=master,
            preferred_provider="antigravity",
        )
    assert res["ok"] is True
    assert captured["preferred_provider"] == "antigravity"
    assert "hooks.csv" in captured["prompt"]
    assert "hireframe_browser" in captured["prompt"]
    assert "NEVER click Submit" in captured["prompt"]


def test_run_auto_apply_batch_selects_and_prepares_three_jobs(tmp_path):
    (tmp_path / "shortlist.csv").write_text(
        "company,role,url,text\n"
        "CoA,RoleA,https://example.com/a,desc A\n"
        "CoB,RoleB,https://example.com/b,desc B\n"
        "CoC,RoleC,https://example.com/c,desc C\n"
        "CoD,RoleD,https://example.com/d,desc D\n",
        encoding="utf-8",
    )
    (tmp_path / "tracker.csv").write_text(
        "company,role,status\nCoA,RoleA,applied\n",
        encoding="utf-8",
    )
    with patch.object(agent_workflows, "run_full_application_prep", return_value={"ok": True, "phase": "ready_to_submit", "out_pdf": "cv/x.pdf"}) as m_prep:
        res = agent_workflows.run_auto_apply_batch(tmp_path, count=3, user_prompt="use hooks", preferred_provider="antigravity")
    assert res["ok"] is True
    assert res["provider"] == "antigravity"
    assert res["count_prepared"] == 3
    assert res["submit_clicked"] is False
    companies = [r["company"] for r in res["results"]]
    assert companies == ["CoB", "CoC", "CoD"]
    assert m_prep.call_count == 3
