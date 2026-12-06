"""Freeze a multi-file Proof2Game handoff and check its committed contents."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def files(root):
    result = {}
    for path in sorted(root.rglob('*')):
        if path.name == '.git' or path.is_symlink():
            raise ValueError(f'Stage a standalone input directory without Git metadata or symlinks: {path}')
        if path.is_file():
            with path.open('rb') as stream:
                result[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
        elif not path.is_dir():
            raise ValueError(f'Unsupported input file: {path}')
    return result


def tree_digest(entries):
    data = json.dumps(entries, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(data).hexdigest()


def freeze(project, source_root, main):
    root = source_root.resolve(strict=True)
    main = main.resolve(strict=True)
    dest = project / '.proof2lean/input'
    if not root.is_dir() or not main.is_relative_to(root) or dest.is_relative_to(root):
        raise ValueError('Stage the handoff in a dedicated directory containing the entry file')
    entries = files(root)
    if main.relative_to(root).as_posix() not in entries:
        raise ValueError('The entry script must be a regular file inside the input directory')
    digest = tree_digest(entries)
    dest.mkdir(parents=True, exist_ok=True)
    bundle = dest / f'tree-{digest}'
    if not bundle.exists():
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            staged = Path(tmp) / 'bundle'
            for relative in entries:
                target = staged / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / relative, target)
            if files(staged) != entries:
                raise ValueError('The source bundle changed while it was copied; retry with a stable snapshot')
            staged.rename(bundle)
    elif files(bundle) != entries:
        raise ValueError('Previously stored input bundle does not match the handoff')
    entry = main.relative_to(root).as_posix()
    return {'path': (bundle / entry).relative_to(project).as_posix(), 'sha256': entries[entry],
            'root': bundle.relative_to(project).as_posix(), 'tree_sha256': digest}


def check(project, source):
    root = (project / source['root']).resolve(strict=True)
    if not root.is_relative_to(project):
        raise ValueError('Stored input root leaves the private project')
    entries = files(root)
    if tree_digest(entries) != source['tree_sha256']:
        raise ValueError('A file in the sealed input bundle changed')
    prefix = root.relative_to(project)
    tree = subprocess.run(['git', 'ls-tree', '-rz', 'HEAD', '--', str(prefix)],
                          cwd=project, capture_output=True, check=True).stdout
    committed = {}
    for row in tree.split(b'\0')[:-1]:
        metadata, name = row.split(b'\t', 1)
        mode, kind, object_id = metadata.split()
        if mode not in {b'100644', b'100755'} or kind != b'blob':
            raise ValueError('The committed input contains a non-regular file')
        committed[name.decode()] = object_id
    paths = [(prefix / path).as_posix() for path in entries]
    if set(paths) != set(committed):
        raise ValueError('Commit every file of the sealed input bundle to the private project')
    # Verify bytes stored in Git as well as working-tree bytes. A clean/smudge filter
    # or Git LFS pointer could otherwise swap the delivered input at checkout time.
    for start in range(0, len(paths), 64):
        batch = paths[start:start + 64]
        actual = subprocess.run(['git', 'hash-object', '--no-filters', '--', *batch], cwd=project,
                                capture_output=True, check=True).stdout.splitlines()
        for path, object_id in zip(batch, actual, strict=True):
            recorded = committed[path]
            if object_id != recorded:
                # Git LFS commits a small pointer whose OID is the SHA-256 of the real file.
                size = subprocess.check_output(['git', 'cat-file', '-s', recorded], cwd=project)
                if int(size) <= 1024:
                    pointer = subprocess.check_output(['git', 'cat-file', 'blob', recorded], cwd=project)
                    relative = Path(path).relative_to(prefix).as_posix()
                    expected = (f'version https://git-lfs.github.com/spec/v1\n'
                                f'oid sha256:{entries[relative]}\nsize {(project / path).stat().st_size}\n')
                    if pointer == expected.encode():
                        continue
                raise ValueError(f'Committed source bytes differ from the verified input: {path}')
