"""Check repository documentation and agent wiring without network or dependencies."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote


def check(root):
    errors = []
    paths = subprocess.check_output(
        ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
        cwd=root,
    ).decode('utf-8').split('\0')
    docs = sorted({root / p for p in paths if p.lower().endswith('.md') and (root / p).is_file()})
    readmes = [p for p in docs if p.name.lower() == 'readme.md']
    if readmes != [root / 'README.md']:
        errors.append('keep exactly one README.md at the repository root')
    links = 0
    for path in docs:
        content = path.read_text(encoding='utf-8-sig')
        # Examples inside fenced code blocks are not document links.
        prose = re.sub(r'^```[^\n]*\n.*?^```\s*$', '', content, flags=re.M | re.S)
        for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)', prose):
            if re.match(r'^[a-zA-Z][\w+.-]*:', target) or target.startswith('#'):
                continue
            links += 1
            target = unquote(target.split('#')[0])
            if not (path.parent / target).exists():
                errors.append(f'{path.relative_to(root)}: missing link {target}')
        for number, line in enumerate(content.splitlines(), 1):
            if line.rstrip() != line:
                errors.append(f'{path.relative_to(root)}:{number}: trailing whitespace')
        if path.name == 'AGENTS.md' and len(content.splitlines()) >= 500:
            errors.append(f'{path.relative_to(root)}: must be under 500 lines')

    for folder in ['.', 'backend', 'frontend', 'analysis', 'infra']:
        for name in ['AGENTS.md', 'CLAUDE.md']:
            path = root / folder / name
            if not path.is_file():
                errors.append(f'missing {folder}/{name}')
        claude = root / folder / 'CLAUDE.md'
        if claude.exists() and claude.read_text(encoding='utf-8').strip() != '@AGENTS.md':
            errors.append(f'{folder}/CLAUDE.md: expected @AGENTS.md')

    guidelines = root / 'docs/agent-guidelines'
    manifest = json.loads((guidelines / 'sources.json').read_text(encoding='utf-8'))
    for name, digest in manifest['sha256'].items():
        path = guidelines / name
        if not path.is_file() or hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest() != digest:
            errors.append(f'skill source changed without manifest update: {name}')

    for path in ['.env', 'data/raw/probe.csv', 'data/processed/probe.csv',
                 'workspace/run/probe.html', 'analysis/notebooks/.ipynb_checkpoints/probe.ipynb']:
        result = subprocess.run(['git', 'check-ignore', '-q', '--no-index', path], cwd=root)
        if result.returncode != 0:
            errors.append(f'not ignored: {path}')
    for path in ['workspace/AGENTS.md', 'data/raw/.gitkeep', 'data/processed/.gitkeep']:
        result = subprocess.run(['git', 'check-ignore', '-q', '--no-index', path], cwd=root)
        if result.returncode != 1:
            errors.append(f'unexpected ignore: {path}')

    for path in paths:
        if not path or not (root / path).is_file():
            continue
        if (path.startswith(('data/raw/', 'data/processed/')) and not path.endswith('/.gitkeep')) or (
            path.startswith('workspace/') and path != 'workspace/AGENTS.md'
        ):
            errors.append(f'data or generated artifact in repository: {path}')
        if Path(path).name.startswith('.env') and Path(path).name != '.env.example':
            errors.append(f'local environment file in repository: {path}')

    print(f'Checked {len(docs)} documents, {links} local links, agent wiring, skill hashes and ignore rules.')
    for error in errors:
        print(f'ERROR: {error}')
    return bool(errors)


if __name__ == '__main__':
    sys.exit(check(Path(__file__).resolve().parent.parent))
