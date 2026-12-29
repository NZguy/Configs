"""Generate Codex agent definitions from the shared Markdown roles."""

import hashlib
import json
from pathlib import Path
import sys
import tomllib


MODELS = {"haiku": "gpt-6-luna", "sonnet": "gpt-6.2-sol"}
GENERATED = "# Generated from the Config agent roles. Content SHA-256: "


def read_role(source):
    opening, frontmatter, instructions = source.read_text(encoding="utf-8").split("---\n", 2)
    if opening:
        raise ValueError(f"Expected agent frontmatter in {source}")
    metadata = dict(line.split(": ", 1) for line in frontmatter.splitlines())
    return {
        "name": metadata["name"],
        "description": metadata["description"],
        "model": MODELS[metadata["model"]],
        "developer_instructions": instructions.strip().replace("~/.claude/skills/", "~/.codex/skills/"),
    }


def toml_string(value):
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def content_hash(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def is_unedited_generated(existing):
    header, _, body = existing.partition("\n")
    return header == GENERATED + content_hash(body)


def matches_role(existing, expected):
    try:
        previous = tomllib.loads(existing)
    except tomllib.TOMLDecodeError:
        return False
    instructions = previous.get("developer_instructions")
    if isinstance(instructions, str):
        previous["developer_instructions"] = instructions.rstrip().replace("~/.Codex/skills/", "~/.codex/skills/")
    return previous == expected and not any(line.lstrip().startswith("#") for line in existing.splitlines())


def install(source, destination):
    roles = [read_role(path) for path in sorted(source.glob("*.md"))]
    destination.mkdir(parents=True, exist_ok=True)
    for role in roles:
        path = destination / f"{role['name']}.toml"
        body = "".join(f"{key} = {toml_string(value)}\n" for key, value in role.items())
        generated = f"{GENERATED}{content_hash(body)}\n{body}"
        if path.is_symlink() or path.is_dir():
            print(f"Skipped {path}: something else is already there", file=sys.stderr)
            continue
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(generated)
        except FileExistsError:
            existing = path.read_text(encoding="utf-8-sig", errors="replace")
            if existing == generated:
                print(f"Already generated: {path.name}")
                continue
            legacy = {key: value for key, value in role.items() if key != "model"}
            if is_unedited_generated(existing) or matches_role(existing, role) or matches_role(existing, legacy):
                path.write_text(generated, encoding="utf-8")
            else:
                print(f"Skipped {path}: existing custom agent", file=sys.stderr)
                continue
        print(f"Installed Codex agent: {path.name}")


if __name__ == "__main__":
    install(Path(sys.argv[1]), Path(sys.argv[2]))
