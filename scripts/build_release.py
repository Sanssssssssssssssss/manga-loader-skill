"""Validate the exact tracked tree, then package its Git archive."""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
from tempfile import TemporaryDirectory
import tomllib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SKILL = 'skills/manga-loader/'
ART = 'docs/assets/bookbinder.jpg'
WORDMARK = 'docs/assets/manga-loader.svg'
ASSETS = {
    ART: '6d33c791e97c12377755b21545b1b9e5ac6c5a20e8f49238991cc30804bcb6bd',
    WORDMARK: '84bd60b09b5a282261784db08323200c6ec2d20390080b1a82d1eb30e2cbfa42',
}
PREFIX = 'manga-loader/'
REQUIRED = {
    'AGENTS.md', 'LICENSE', 'plugin.json', '.codex-plugin/plugin.json',
    '.agents/plugins/marketplace.json', '.codex/agents/kindle-reviewer.toml',
    '.github/workflows/verify.yml', 'SKILL.md', 'agents/openai.yaml',
    'README.md', 'README.zh-CN.md', 'scripts/manga_loader.py', 'scripts/accept.py',
    SKILL+'SKILL.md', SKILL+'agents/openai.yaml', SKILL+'scripts/manga_loader.py',
    SKILL+'scripts/engine.py', SKILL+'engine.lock.json', *ASSETS,
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode('utf8').strip()


def validate(files):
    check(not REQUIRED.difference(files), 'Missing ' + str(sorted(REQUIRED.difference(files))))
    for name, raw in files.items():
        path = PurePosixPath(name)
        check(len(raw) < 1024**2 and '..' not in path.parts and not path.is_absolute()
              and not set(path.parts).intersection({'vendor', 'runs', 'library', 'data', '.tools', 'ready'}),
              'Unexpected path or size ' + name)
        if name in ASSETS:
            check(sha256(raw).hexdigest() == ASSETS[name], 'Review the changed artwork ' + name)
            continue
        check(path.suffix in {'.md', '.py', '.cmd', '.yml', '.yaml', '.toml', '.json'}
              or name in {'.gitattributes', '.gitignore', 'LICENSE'}, 'Unexpected format ' + name)
        if path.suffix == '.json':
            check(name in {'plugin.json', '.codex-plugin/plugin.json', '.agents/plugins/marketplace.json',
                           SKILL+'engine.lock.json'}, 'Unknown JSON file ' + name)
            json.loads(raw)
        text = raw.decode('utf8')
        check(not re.search(r'(?i)[a-z]:[\\/]+users[\\/]|gh[pousr]_[A-Za-z0-9]{24,}|github_pat_\w{40,}'
                            r'|-----BEGIN [A-Z ]*PRIVATE KEY-----', text), 'Potential personal data ' + name)
        if path.suffix == '.md':
            for target in re.findall(r'\]\(([^)]+)\)|<(?:img|a)\s+[^>]*?\b(?:src|href)="([^"]+)"', text):
                link = (target[0] or target[1]).split('#')[0]
                if not link or link.startswith('https://'):
                    continue
                local = posixpath.normpath(posixpath.join(str(path.parent), link))
                check(local in files or any(p.startswith(local + '/') for p in files),
                      'Broken link in ' + name + ' to ' + local)
    plugin = json.loads(files['.codex-plugin/plugin.json'])
    portable = json.loads(files['plugin.json'])
    market = json.loads(files['.agents/plugins/marketplace.json'])['plugins'][0]
    check(portable['name'] == plugin['name'] == market['name'] == 'manga-loader'
          and market['source']['path'] == './' and plugin['skills'] == './skills/'
          and portable['version'] == plugin['version']
          and f'VERSION = "{plugin["version"]}"' in files[SKILL+'scripts/manga_loader.py'].decode(),
          'Plugin identity mismatch')
    role = tomllib.loads(files['.codex/agents/kindle-reviewer.toml'].decode())
    check(role['name'] == 'kindle_reviewer' and role['developer_instructions'], 'Missing reviewer')
    for prefix in ('', SKILL):
        check(files[prefix+'SKILL.md'].startswith(b'---\nname: manga-loader\ndescription: '), 'Skill identity')
    for name, other in [('README.md', 'README.zh-CN.md'), ('README.zh-CN.md', 'README.md')]:
        doc = files[name].decode()
        check(0 < doc.index(WORDMARK) < doc.index(f'href="{other}"') < doc.index(ART),
              'Check the wordmark, language switch and banner in ' + name)
        # The navigation links target plain, unique second-level headings.
        headings = [title.lower().replace(' ', '-') for title in re.findall(r'^## (.+)$', doc, re.M)]
        anchors = re.findall(r'href="#([^"]+)"', doc)
        check(len(set(anchors)) >= 2 and all(headings.count(key) == 1 for key in anchors),
              'Broken or ambiguous section link in ' + name)
    lock = json.loads(files[SKILL+'engine.lock.json'])
    check(re.fullmatch('[0-9a-f]{40}', lock['commit']) and
          'ref: '+lock['commit'] in files['.github/workflows/verify.yml'].decode(), 'Engine pin mismatch')
    return plugin['version']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    folder = parser.parse_args().output.resolve()
    check(not git('status', '--porcelain', '--untracked-files=no'), 'Commit reviewed changes first')
    commit = git('rev-parse', 'HEAD')
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        package = Path(tmp) / 'source.zip'
        git('archive', '--format=zip', '--prefix='+PREFIX, '--output='+str(package), commit)
        with ZipFile(package) as z:
            files = {n[len(PREFIX):]: z.read(n) for n in z.namelist() if not n.endswith('/')}
            stamp = z.infolist()[0].date_time
        version = validate(files)
        manifest = dict(version=version, commit=commit, runtime_data_included=False,
                        files={n: sha256(data).hexdigest() for n, data in files.items()})
        with ZipFile(package, 'a') as z:
            z.writestr(ZipInfo(PREFIX+'SOURCE-MANIFEST.json', stamp),
                       json.dumps(manifest, indent=2)+'\n', compress_type=ZIP_DEFLATED)
        with ZipFile(package) as z:
            check(z.testzip() is None, 'CRC check failed')
        target = folder / f'manga-loader-{version}.zip'
        package.replace(target)
    digest = sha256(target.read_bytes()).hexdigest()
    (folder/'SHA256SUMS').write_text(digest+'  '+target.name+'\n', encoding='utf8')
    print(json.dumps(dict(archive=target.name, sha256=digest, files=len(files), commit=commit)))


if __name__ == '__main__':
    main()
