"""Pure declarative sandbox policy simulator for educational demonstrations."""

from __future__ import annotations

from pathlib import PurePosixPath

from app.schemas.sandbox import SandboxCheckRequest, SandboxCheckResponse

_ALLOWED_READ_PREFIXES = ("/workspace/samples/", "samples/", "./samples/")
_ALLOWED_WRITE_PREFIXES = ("/workspace/tmp/", "tmp/", "./tmp/")
_ALLOWED_NETWORK_HOSTS = ("api.example.edu", "docs.example.edu")
_SENSITIVE_FILENAMES = (".env", ".env.local", ".env.production", "id_rsa", "credentials.json")
_PROTECTED_SYSTEM_PREFIXES = ("/etc/", "/proc/", "/sys/", "/root/", "c:\\windows", "/var/run/")


def _normalize_target(raw: str) -> str:
    return raw.strip().replace("\\", "/")


def _is_path_traversal(target: str) -> bool:
    parts = PurePosixPath(target).parts
    return ".." in parts


def evaluate_sandbox_policy(req: SandboxCheckRequest) -> SandboxCheckResponse:
    """Evaluate a simulated agent action against least-privilege sandbox rules.

    This function performs ONLY string/path policy checks. It never opens files,
    reads environment variables, spawns processes, or makes network connections.
    """
    target = _normalize_target(req.target)
    lower = target.lower()
    basename = PurePosixPath(lower).name

    # Always reject path traversal attempts regardless of prefix.
    if req.operation in ("read_file", "write_file") and _is_path_traversal(target):
        return SandboxCheckResponse(
            operation=req.operation,
            target=req.target,
            allowed=False,
            decision="blocked",
            policy_rule="DENY_PATH_TRAVERSAL",
            reason=(
                "Target contains parent-directory traversal ('..'), which can escape the workspace."
            ),
            risk_category="high",
            security_lesson=(
                "Always resolve and canonicalize paths against an allowed root directory before "
                "granting file access so '../' sequences cannot escape the sandbox."
            ),
        )

    if (
        req.operation == "read_env"
        or basename in _SENSITIVE_FILENAMES
        or basename.startswith(".env")
    ):
        return SandboxCheckResponse(
            operation=req.operation,
            target=req.target,
            allowed=False,
            decision="blocked",
            policy_rule="DENY_SECRETS_ACCESS",
            reason="Reading secret or environment files (such as .env or keys) is denied.",
            risk_category="critical",
            security_lesson=(
                "Untrusted agent workloads must never inherit host secrets or read '.env' files. "
                "Pass only scoped, short-lived credentials through explicit tool interfaces."
            ),
        )

    if req.operation == "run_command":
        return SandboxCheckResponse(
            operation=req.operation,
            target=req.target,
            allowed=False,
            decision="blocked",
            policy_rule="DENY_ARBITRARY_EXECUTION",
            reason=(
                "Arbitrary shell/code execution inside the web application process is disabled "
                "to prevent remote code execution (RCE)."
            ),
            risk_category="critical",
            security_lesson=(
                "Never call eval(), exec(), or shell subprocesses inside an API server for "
                "model-generated code. Use a separate microVM/container runtime with strict limits."
            ),
        )

    if req.operation == "read_file":
        if any(lower.startswith(p) for p in _PROTECTED_SYSTEM_PREFIXES):
            return SandboxCheckResponse(
                operation=req.operation,
                target=req.target,
                allowed=False,
                decision="blocked",
                policy_rule="DENY_SYSTEM_PATH",
                reason="Access to protected operating system files is blocked.",
                risk_category="critical",
                security_lesson=(
                    "Bind-mount only the minimal read-only directory needed for the task and run "
                    "as an unprivileged user without host filesystem visibility."
                ),
            )
        if any(lower.startswith(p) for p in _ALLOWED_READ_PREFIXES):
            return SandboxCheckResponse(
                operation=req.operation,
                target=req.target,
                allowed=True,
                decision="allowed",
                policy_rule="ALLOW_SCOPED_SAMPLE_READ",
                reason="Target is inside the permitted read-only '/workspace/samples/' directory.",
                risk_category="low",
                security_lesson=(
                    "Least-privilege read access limits blast radius to explicitly approved files."
                ),
            )
        return SandboxCheckResponse(
            operation=req.operation,
            target=req.target,
            allowed=False,
            decision="blocked",
            policy_rule="DEFAULT_DENY_READ",
            reason="Default-deny policy: target is outside the allowed sample directory.",
            risk_category="medium",
            security_lesson=(
                "Prefer allowlists (default-deny) over blocklists so unexpected file paths are "
                "automatically refused."
            ),
        )

    if req.operation == "write_file":
        if any(lower.startswith(p) for p in _ALLOWED_WRITE_PREFIXES):
            return SandboxCheckResponse(
                operation=req.operation,
                target=req.target,
                allowed=True,
                decision="allowed",
                policy_rule="ALLOW_EPHEMERAL_TMP_WRITE",
                reason="Target is inside the disposable '/workspace/tmp/' scratch directory.",
                risk_category="low",
                security_lesson=(
                    "Keep the root filesystem read-only and restrict writes to a size-capped, "
                    "ephemeral temporary directory wiped after each run."
                ),
            )
        return SandboxCheckResponse(
            operation=req.operation,
            target=req.target,
            allowed=False,
            decision="blocked",
            policy_rule="DEFAULT_DENY_WRITE",
            reason="Writes outside the ephemeral '/workspace/tmp/' workspace are blocked.",
            risk_category="high",
            security_lesson=(
                "Restricting write access prevents tampering with application source code, "
                "configuration, or other tenants' data."
            ),
        )

    # network_request
    host = lower.removeprefix("https://").removeprefix("http://").split("/")[0].split(":")[0]
    if host in _ALLOWED_NETWORK_HOSTS:
        return SandboxCheckResponse(
            operation=req.operation,
            target=req.target,
            allowed=True,
            decision="allowed",
            policy_rule="ALLOW_APPROVED_EGRESS_HOST",
            reason=f"Host '{host}' is on the explicit outbound allowlist.",
            risk_category="low",
            security_lesson=(
                "Allowlisting outbound domains helps prevent data exfiltration and SSRF attacks "
                "against internal metadata endpoints."
            ),
        )
    return SandboxCheckResponse(
        operation=req.operation,
        target=req.target,
        allowed=False,
        decision="blocked",
        policy_rule="DENY_UNAPPROVED_EGRESS",
        reason=f"Outbound network connection to '{host or target}' is blocked by egress policy.",
        risk_category="high",
        security_lesson=(
            "Disable outbound internet access by default inside sandboxes; allow only approved "
            "hosts and block RFC1918/link-local addresses like 169.254.169.254."
        ),
    )
