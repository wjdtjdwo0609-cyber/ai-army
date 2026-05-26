"""GitHub Auto-Manager — create repos, branches, PRs, merge automatically."""
import os
import re
import subprocess
import httpx
from pathlib import Path

PROJECT_DIR = Path(__file__).parent.parent
GITHUB_API = "https://api.github.com"


def _token() -> str:
    return os.environ.get("GITHUB_TOKEN", "")


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_token()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _run_git(*args, cwd=None) -> dict:
    result = subprocess.run(
        ["git"] + list(args),
        cwd=cwd or str(PROJECT_DIR),
        capture_output=True, text=True,
    )
    return {"ok": result.returncode == 0, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


async def get_user() -> dict:
    """Get authenticated GitHub user info."""
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{GITHUB_API}/user", headers=_headers())
        if r.status_code == 200:
            data = r.json()
            return {"login": data["login"], "name": data.get("name", ""), "url": data["html_url"]}
        return {"error": r.text}


async def list_repos() -> list[dict]:
    """List user's repos."""
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{GITHUB_API}/user/repos?per_page=100&sort=updated", headers=_headers())
        if r.status_code == 200:
            return [{"name": repo["name"], "full_name": repo["full_name"], "url": repo["html_url"],
                      "private": repo["private"], "default_branch": repo["default_branch"]}
                    for repo in r.json()]
        return []


async def create_repo(name: str, description: str = "", private: bool = False) -> dict:
    """Create a new GitHub repo."""
    async with httpx.AsyncClient() as client:
        r = await client.post(f"{GITHUB_API}/user/repos", headers=_headers(), json={
            "name": name,
            "description": description,
            "private": private,
            "auto_init": False,
        })
        if r.status_code == 201:
            data = r.json()
            return {"success": True, "url": data["html_url"], "clone_url": data["clone_url"], "full_name": data["full_name"]}
        return {"success": False, "error": r.text}


async def auto_setup_and_push(repo_name: str = "", description: str = "", private: bool = False, branch: str = "main", message: str = "") -> dict:
    """Full auto: create repo if needed → init git → add → commit → push."""
    steps = []

    # 1. Detect or generate repo name
    if not repo_name:
        folder_name = PROJECT_DIR.name
        repo_name = re.sub(r'[^a-zA-Z0-9_-]', '-', folder_name).strip('-').lower()
        if not repo_name:
            repo_name = "ai-project"
    steps.append(f"Repo name: {repo_name}")

    # 2. Get GitHub user
    user = await get_user()
    if "error" in user:
        return {"success": False, "error": f"GitHub auth failed: {user['error']}", "steps": steps}
    username = user["login"]
    steps.append(f"GitHub user: {username}")

    # 3. Check if repo exists
    existing = await list_repos()
    repo_exists = any(r["name"] == repo_name for r in existing)

    if not repo_exists:
        # Create repo
        result = await create_repo(repo_name, description=description or f"AI Army project: {repo_name}", private=private)
        if not result["success"]:
            return {"success": False, "error": f"Repo creation failed: {result['error']}", "steps": steps}
        steps.append(f"Created repo: {result['url']}")
    else:
        steps.append(f"Repo exists: {username}/{repo_name}")

    clone_url = f"https://{_token()}@github.com/{username}/{repo_name}.git"
    repo_url = f"https://github.com/{username}/{repo_name}"

    # 4. Init git if needed
    if not (PROJECT_DIR / ".git").exists():
        _run_git("init")
        steps.append("Git initialized")

    # 5. Set remote
    remote_check = _run_git("remote", "get-url", "origin")
    if remote_check["ok"]:
        _run_git("remote", "set-url", "origin", clone_url)
    else:
        _run_git("remote", "add", "origin", clone_url)
    steps.append("Remote set")

    # 6. Add and commit
    _run_git("add", "-A")
    if not message:
        message = "AI Army auto-commit"
    commit_result = _run_git("commit", "-m", message, "--allow-empty")
    steps.append(f"Commit: {commit_result['stdout'][:80] or commit_result['stderr'][:80]}")

    # 7. Push
    push_result = _run_git("push", "-u", "origin", branch)
    if not push_result["ok"]:
        # Try setting branch name first
        _run_git("branch", "-M", branch)
        push_result = _run_git("push", "-u", "origin", branch)

    if push_result["ok"]:
        steps.append("Push successful")
        return {"success": True, "url": repo_url, "steps": steps}
    else:
        steps.append(f"Push failed: {push_result['stderr'][:100]}")
        return {"success": False, "error": push_result["stderr"], "steps": steps}


async def connect_existing_repo(clone_url: str, branch: str = "main", workspace: str = "") -> dict:
    """Connect to an existing GitHub repo — clone or set remote.
    If workspace is provided, clone into that directory so agents can read the code."""
    steps = []
    token = _token()
    target_dir = Path(workspace) if workspace else PROJECT_DIR

    # Insert token into URL for auth
    auth_url = clone_url
    if token and "github.com" in clone_url and "@" not in clone_url:
        auth_url = clone_url.replace("https://github.com", f"https://{token}@github.com")

    if (target_dir / ".git").exists():
        # Already a git repo — just set/update remote
        remote_check = _run_git("remote", "get-url", "origin", cwd=str(target_dir))
        if remote_check["ok"]:
            _run_git("remote", "set-url", "origin", auth_url, cwd=str(target_dir))
            steps.append(f"Remote updated: {clone_url}")
        else:
            _run_git("remote", "add", "origin", auth_url, cwd=str(target_dir))
            steps.append(f"Remote added: {clone_url}")

        # Pull latest
        pull = _run_git("pull", "origin", branch, "--allow-unrelated-histories", cwd=str(target_dir))
        if pull["ok"]:
            steps.append(f"Pulled from {branch}")
        else:
            steps.append(f"Pull note: {pull['stderr'][:80]}")

        return {"success": True, "steps": steps}
    else:
        # No git repo — clone directly into target dir
        import shutil, tempfile
        tmp = Path(tempfile.mkdtemp())
        clone_result = _run_git("clone", auth_url, str(tmp / "repo"))

        if not clone_result["ok"]:
            return {"success": False, "error": clone_result["stderr"], "steps": steps}

        # Copy everything from cloned repo into target dir
        cloned = tmp / "repo"
        if cloned.exists():
            target_dir.mkdir(parents=True, exist_ok=True)
            for item in cloned.iterdir():
                dest = target_dir / item.name
                if dest.exists():
                    if dest.is_dir():
                        shutil.rmtree(str(dest))
                    else:
                        dest.unlink()
                if item.is_dir():
                    shutil.copytree(str(item), str(dest))
                else:
                    shutil.copy2(str(item), str(dest))
            steps.append(f"Connected to {clone_url}")
            _run_git("checkout", branch, cwd=str(target_dir))
            steps.append(f"On branch {branch}")
            shutil.rmtree(str(tmp), ignore_errors=True)
            return {"success": True, "steps": steps}
        else:
            return {"success": False, "error": "Clone failed", "steps": steps}


async def create_branch_and_pr(branch_name: str, title: str, body: str = "", base: str = "main") -> dict:
    """Create a new branch, push, and open a PR."""
    steps = []

    # Get remote info
    remote_check = _run_git("remote", "get-url", "origin")
    if not remote_check["ok"]:
        return {"success": False, "error": "No remote configured. Run auto_setup_and_push first."}

    remote_url = remote_check["stdout"]
    # Extract owner/repo from URL
    match = re.search(r'github\.com[/:]([^/]+)/([^/.]+)', remote_url)
    if not match:
        return {"success": False, "error": f"Cannot parse remote URL: {remote_url}"}
    owner, repo = match.group(1), match.group(2)

    # Create and checkout branch
    _run_git("checkout", "-b", branch_name)
    _run_git("add", "-A")
    _run_git("commit", "-m", title, "--allow-empty")
    push = _run_git("push", "-u", "origin", branch_name)
    steps.append(f"Branch pushed: {branch_name}")

    if not push["ok"]:
        return {"success": False, "error": f"Push failed: {push['stderr']}", "steps": steps}

    # Create PR via API
    async with httpx.AsyncClient() as client:
        r = await client.post(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls",
            headers=_headers(),
            json={"title": title, "body": body or title, "head": branch_name, "base": base},
        )
        if r.status_code == 201:
            pr = r.json()
            steps.append(f"PR created: #{pr['number']}")
            return {"success": True, "pr_url": pr["html_url"], "pr_number": pr["number"], "steps": steps}
        else:
            steps.append(f"PR failed: {r.text[:100]}")
            return {"success": False, "error": r.text, "steps": steps}


async def merge_pr(pr_number: int) -> dict:
    """Merge a PR by number."""
    remote_check = _run_git("remote", "get-url", "origin")
    remote_url = remote_check["stdout"]
    match = re.search(r'github\.com[/:]([^/]+)/([^/.]+)', remote_url)
    if not match:
        return {"success": False, "error": "Cannot parse remote URL"}
    owner, repo = match.group(1), match.group(2)

    async with httpx.AsyncClient() as client:
        # Check if mergeable
        r = await client.get(f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}", headers=_headers())
        if r.status_code != 200:
            return {"success": False, "error": f"PR not found: {r.text[:100]}"}

        pr = r.json()
        if pr.get("mergeable") is False:
            return {"success": False, "error": "PR has conflicts — cannot auto-merge", "state": pr.get("mergeable_state")}

        # Merge
        r = await client.put(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}/merge",
            headers=_headers(),
            json={"merge_method": "squash"},
        )
        if r.status_code == 200:
            return {"success": True, "message": f"PR #{pr_number} merged!", "sha": r.json().get("sha")}
        else:
            return {"success": False, "error": r.text[:200]}


async def full_status() -> dict:
    """Get complete GitHub status for the dashboard."""
    token = _token()
    if not token:
        return {"connected": False, "error": "GITHUB_TOKEN not set in .env"}

    user = await get_user()
    if "error" in user:
        return {"connected": False, "error": user["error"]}

    git_info = {"is_repo": (PROJECT_DIR / ".git").exists()}
    if git_info["is_repo"]:
        remote = _run_git("remote", "get-url", "origin")
        git_info["remote"] = remote["stdout"] if remote["ok"] else ""
        branch = _run_git("branch", "--show-current")
        git_info["branch"] = branch["stdout"] if branch["ok"] else ""
        status = _run_git("status", "--porcelain")
        git_info["dirty"] = bool(status["stdout"])
        git_info["changes"] = len(status["stdout"].strip().split("\n")) if status["stdout"].strip() else 0

    return {"connected": True, "user": user, "git": git_info}
