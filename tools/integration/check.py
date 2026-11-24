"""Read-only, dependency-free integration review. Full OAS validation runs separately.

Source scanning is intentionally heuristic (literal fetch/axios and Express-like
routes). Payload checks support only the documented local schema subset and fail
closed for unsupported validation keywords. No application code is imported/run.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
ROOT = Path(__file__).resolve().parents[2]
IGNORED = {".git", "node_modules", ".venv", "__pycache__", "dist", "build"}
TOOL_PREFIXES = ("tools/", "tests/", ".agents/", ".github/")
SOURCE_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".java", ".go", ".cs", ".vue", ".svelte"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def operations(spec):
    return {(method.upper(), path): op for path, item in spec.get("paths", {}).items()
            for method, op in item.items() if method in METHODS}


def deref(spec, schema):
    if "$ref" not in schema:
        return schema
    ref = schema["$ref"]
    if not ref.startswith("#/"):
        raise ValueError("Only local schema references are supported")
    result = spec
    for part in ref[2:].split("/"):
        result = result[part.replace("~1", "/").replace("~0", "~")]
    return result


def validate_value(spec, schema, value, location="$"):
    schema = deref(spec, schema)
    supported = {"type", "properties", "required", "additionalProperties", "items",
                 "enum", "minimum", "maximum", "minLength", "maxLength", "minItems",
                 "maxItems", "oneOf", "description", "title", "example", "examples",
                 "default", "$ref"}
    unknown = set(schema) - supported
    if unknown:
        return [f"{location}: unsupported schema keywords {sorted(unknown)}; use full schema validation"]
    if "oneOf" in schema:
        count = sum(not validate_value(spec, option, value, location) for option in schema["oneOf"])
        errors = [] if count == 1 else [f"{location}: expected exactly one matching schema"]
        siblings = {key: val for key, val in schema.items() if key != "oneOf"}
        return errors + validate_value(spec, siblings, value, location)
    kind = schema.get("type")
    checks = {"object": lambda x: isinstance(x, dict), "array": lambda x: isinstance(x, list),
              "string": lambda x: isinstance(x, str), "integer": lambda x: type(x) is int,
              "number": lambda x: type(x) in (int, float), "boolean": lambda x: type(x) is bool,
              "null": lambda x: x is None}
    if kind and (kind not in checks or not checks[kind](value)):
        return [f"{location}: expected {kind}"]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{location}: invalid enum value")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        errors.extend(f"{location}.{key}: required" for key in schema.get("required", []) if key not in value)
        for key, val in value.items():
            if key in props:
                errors.extend(validate_value(spec, props[key], val, f"{location}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{location}.{key}: unknown property")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors.extend(validate_value(spec, schema["additionalProperties"], val, f"{location}.{key}"))
    if isinstance(value, list) and "items" in schema:
        for index, val in enumerate(value):
            errors.extend(validate_value(spec, schema["items"], val, f"{location}[{index}]"))
    for key, predicate in [("minimum", lambda x, n: x >= n), ("maximum", lambda x, n: x <= n)]:
        if key in schema and type(value) in (int, float) and not predicate(value, schema[key]):
            errors.append(f"{location}: violates {key}")
    for key, container, predicate in [("minLength", str, lambda x, n: len(x) >= n),
                                       ("maxLength", str, lambda x, n: len(x) <= n),
                                       ("minItems", list, lambda x, n: len(x) >= n),
                                       ("maxItems", list, lambda x, n: len(x) <= n)]:
        if key in schema and isinstance(value, container) and not predicate(value, schema[key]):
            errors.append(f"{location}: violates {key}")
    return errors


def contract_errors(spec):
    errors, ids = [], set()
    if spec.get("openapi") != "3.1.0" or not spec.get("info", {}).get("version"):
        errors.append("Expected OpenAPI 3.1.0 and info.version")
    if not operations(spec):
        errors.append("Contract must describe at least one operation")
    for (method, path), op in operations(spec).items():
        label = f"{method} {path}"
        oid = op.get("operationId")
        if not oid or oid in ids:
            errors.append(f"{label}: missing or duplicate operationId")
        ids.add(oid)
        if op.get("x-implementation-status") not in {"proposed", "partial", "implemented"}:
            errors.append(f"{label}: missing implementation status")
        if not op.get("summary") or not op.get("description"):
            errors.append(f"{label}: missing purpose")
        if not all(op.get("x-dependencies", {}).get(k) for k in ("frontend", "backend", "database")):
            errors.append(f"{label}: missing owner dependencies")
        if "security" not in op or not op.get("x-authentication"):
            errors.append(f"{label}: explicit authentication decision/status required")
        params = op.get("parameters", [])
        for name in re.findall(r"\{([^}]+)\}", path):
            if not any(p.get("name") == name and p.get("in") == "path" and p.get("required") for p in params):
                errors.append(f"{label}: missing required path parameter {name}")
        responses = op.get("responses", {})
        if not any(str(code).startswith("2") for code in responses) or not any(str(code).startswith("4") for code in responses):
            errors.append(f"{label}: success/error responses required")
    def visit(node):
        if isinstance(node, dict):
            if "$ref" in node:
                try:
                    deref(spec, node)
                except (KeyError, ValueError, TypeError) as exc:
                    errors.append(f"Unresolved reference: {node['$ref']}: {exc}")
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(spec)
    return errors


def signature(op):
    return {k: v for k, v in op.items() if k in {"parameters", "requestBody", "responses", "security"}}


def breaking_changes(base, current):
    """Conservative gate: existing signature/schema/security changes need review."""
    changes = []
    before, after = operations(base), operations(current)
    for key, old in before.items():
        if key not in after:
            changes.append(f"Removed operation {key[0]} {key[1]}")
        elif signature(old) != signature(after[key]):
            changes.append(f"Changed signature {key[0]} {key[1]} (potentially breaking)")
    if base.get("components", {}) != current.get("components", {}):
        changes.append("Changed shared schemas/security definitions (potentially breaking)")
    if base.get("security", []) != current.get("security", []):
        changes.append("Changed global security requirements")
    if base.get("servers", []) != current.get("servers", []):
        changes.append("Changed server base URLs")
    return changes


def normalized(path):
    return re.sub(r":[A-Za-z_][A-Za-z0-9_]*", "{}", re.sub(r"\{[^}]+\}", "{}", path.split("?")[0])).rstrip("/") or "/"


def scan_source(text):
    """Return literal route/request evidence; never resolve dynamic expressions."""
    found = []
    for match in re.finditer(r"\b(?:app|router|server)\.(get|post|put|patch|delete)\s*\(\s*['\"]([^'\"]+)['\"]", text):
        found.append(("backend", match[1].upper(), match[2]))
    for match in re.finditer(r"\baxios\.(get|post|put|patch|delete)\s*\(\s*['\"]([^'\"]+)['\"]", text):
        found.append(("frontend", match[1].upper(), match[2]))
    # Only complete literal calls with no options have a provable default GET.
    for match in re.finditer(r"\bfetch\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", text):
        found.append(("frontend", "GET", match[1]))
    for match in re.finditer(r"\bfetch\s*\(\s*['\"]([^'\"]+)['\"]\s*,\s*\{[^{}]*?\bmethod\s*:\s*['\"](GET|POST|PUT|PATCH|DELETE)['\"]", text, re.I):
        found.append(("frontend", match[2].upper(), match[1]))
    return found


def fixture_errors(spec, op, fixture):
    if fixture.get("side") == "request":
        media = op.get("requestBody", {}).get("content", {})
    elif fixture.get("side") == "response":
        response = op.get("responses", {}).get(str(fixture.get("status")))
        if response is None:
            return ["Undocumented response status"]
        media = deref(spec, response).get("content", {})
    else:
        return ["Fixture side must be request or response"]
    schema = media.get("application/json", {}).get("schema")
    if schema is None:
        return ["Operation has no JSON schema for this fixture"]
    return validate_value(spec, schema, fixture.get("value"))


def review(root, spec, mapping, changed=None, base=None):
    findings = []
    def add(severity, layer, message, fix):
        findings.append(dict(severity=severity, layer=layer, message=message, proposed_fix=fix))
    for error in contract_errors(spec):
        add("High", "contract", error, "Correct the contract; do not change application business logic")
    for change in breaking_changes(base, spec) if base else []:
        add("High", "contract", change, "Record affected developers and migration in BREAKING_CHANGES.md; obtain PR approval")
    ops = operations(spec)
    by_id = {op.get("operationId"): (key, op) for key, op in ops.items()}
    files = sorted(p for p in root.rglob("*") if p.is_file() and not any(s in IGNORED for s in p.relative_to(root).parts))
    sources = [p for p in files if p.suffix in SOURCE_SUFFIXES and not p.relative_to(root).as_posix().startswith(TOOL_PREFIXES)]
    evidence = []
    for path in sources:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        calls = scan_source(text)
        evidence.extend((side, method, url, rel) for side, method, url in calls)
        if "http://" in text or "https://" in text:
            add("Medium", "configuration", f"{rel}: hardcoded URL candidate", "Inspect API base URL and environment handling; external asset links may be valid")
        if text.strip():
            add("Medium", "unverified", f"{rel}: payloads, auth, CORS, imports and dynamic routes require review", "Add provider/consumer tests and inspect runtime configuration")
    for side, method, url, rel in evidence:
        matched = any(method == m and normalized(url) == normalized(p) for m, p in ops)
        if not matched:
            add("High", side, f"{rel}: undocumented {method} {url}", "Compare URL/method with contract; obtain approval for new requirements")
    bindings = mapping.get("bindings", [])
    seen = set()
    for binding in bindings:
        oid = binding.get("operationId")
        if oid not in by_id or oid in seen:
            add("High", "configuration", f"Unknown or duplicate binding {oid}", "Use a unique existing operationId")
            continue
        seen.add(oid)
        key, op = by_id[oid]
        for side in ("backend", "frontend"):
            paths = binding.get(side + "Files", [])
            for rel in paths:
                resolved = (root / rel).resolve()
                if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
                    add("High", side, f"{oid}: invalid/missing source {rel}", "Bind repository-contained existing files")
            if paths and not any(s == side and m == key[0] and normalized(u) == normalized(key[1]) and f in paths for s, m, u, f in evidence):
                add("Medium", side, f"{oid}: binding has no literal matching route/request evidence", "Inspect mounted/dynamic routes and add real adapter tests")
        for fixture in binding.get("fixtures", []):
            for error in fixture_errors(spec, op, fixture):
                add("High", "contract", f"{oid}: {error}", "Fix the consumer/provider payload to match the approved schema")
    for key, op in ops.items():
        oid, status = op.get("operationId", "<missing>"), op.get("x-implementation-status", "<missing>")
        binding = next((b for b in bindings if b.get("operationId") == oid), {})
        if status != "implemented":
            add("High", "backend", f"{oid}: {status}; unavailable as a verified API", "Backend owner implements approved behavior; frontend/database owners satisfy listed dependencies")
        elif not binding.get("backendFiles") or not binding.get("fixtures"):
            add("High", "backend", f"{oid}: implemented claim lacks source/fixture evidence", "Add provider bindings and actual contract tests before claiming implementation")
        if not binding.get("frontendFiles"):
            add("Medium", "frontend", f"{oid}: no frontend integration binding", "Frontend owner supplies the approved consumer; integration owner adds binding/tests")
        # Static evidence is never sufficient to list a working live integration.
    if not sources:
        add("High", "project", "No application source exists", "Team supplies frontend/backend stack and database interface before runtime verification")
    changed = changed or []
    affected = sorted({op.get("operationId", "<missing>") for op in ops.values() if any(
        f.startswith(("contracts/", "tools/integration/", ".github/workflows/")) or
        any(f in b.get("frontendFiles", []) + b.get("backendFiles", []) for b in bindings if b.get("operationId") == op.get("operationId"))
        for f in changed)})
    unbound = [f for f in changed if Path(f).suffix in SOURCE_SUFFIXES and not f.startswith(TOOL_PREFIXES) and not any(f in b.get("frontendFiles", []) + b.get("backendFiles", []) for b in bindings)]
    if unbound:
        add("High", "configuration", f"Changed application files lack contract bindings: {unbound}", "Review new code, identify affected operations and register bindings")
    violations = [f for f in findings if f["severity"] in {"Critical", "High"} and "unavailable as a verified API" not in f["message"] and f["layer"] not in {"project"}]
    return {"files_analyzed": [p.relative_to(root).as_posix() for p in files],
            "changed_files": changed, "affected_operations": affected,
            "endpoints_reviewed": [{"method": m, "path": p, "operationId": op.get("operationId"), "status": op.get("x-implementation-status")} for (m, p), op in ops.items()],
            "working_integrations": [], "missing_integrations": [op.get("operationId") for op in ops.values() if op.get("x-implementation-status") != "implemented"],
            "contract_violations": violations, "findings": findings,
            "changes_implemented": [], "tests_passed": ["Local contract structure/references"] if not contract_errors(spec) else [],
            "tests_failed": contract_errors(spec),
            "unverified_functionality": ["All runtime endpoint availability and end-to-end ordering", "Auth/authorization, object ownership, CORS, imports and dynamic code", "Business rules, persistence, idempotency, payment provider and notifications", "Full OpenAPI validation and test suite results are separate CI steps"],
            "dependencies_requiring_another_developer": {"frontend": "Consumer UI/API clients and authentication flow", "backend": "Routes, business rules, runtime auth and payment integration", "database": "Persistence interface and atomic/idempotent operations", "owner": "Enable Actions and required review/status checks"},
            "remaining_issues": "See findings; proposed operation warnings are nonblocking; violations block CI", "blocking": bool(violations)}


def markdown(report):
    lines = ["# RetroBites integration report", "", "Automated static review; no live API or payment calls.", ""]
    for key, value in report.items():
        lines += [f"## {key.replace('_', ' ').title()}", "", "```json", json.dumps(value, indent=2), "```", ""]
    return "\n".join(lines)


def git_output(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True, encoding="utf-8").strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--base", help="Trusted comparison SHA/ref; no shell interpolation")
    parser.add_argument("--output", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.root.resolve()
    base = None
    changed = []
    if args.base:
        # Validate before passing a ref to git revision syntax.
        if not re.fullmatch(r"[A-Za-z0-9_./-]+", args.base) or args.base.startswith("-"):
            parser.error("Invalid comparison ref")
        base_sha = git_output(root, "rev-parse", "--verify", args.base + "^{commit}")
        changed = git_output(root, "diff", "--name-only", base_sha, "HEAD", "--").splitlines()
        exists = subprocess.run(["git", "cat-file", "-e", base_sha + ":contracts/openapi.json"], cwd=root, capture_output=True).returncode == 0
        if exists:
            base = json.loads(git_output(root, "show", base_sha + ":contracts/openapi.json"))
    report = review(root, load(root / "contracts/openapi.json"), load(root / "contracts/integration-map.json"), changed, base)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "integration-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    rendered = markdown(report)
    (args.output / "integration-report.md").write_text(rendered, encoding="utf-8")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(rendered)
    print(f"Reviewed {len(report['endpoints_reviewed'])} proposed/implemented operations; {len(report['contract_violations'])} blocking issues; {len(report['findings'])} total findings")
    return int(report["blocking"])


if __name__ == "__main__":
    sys.exit(main())
