# -*- coding: utf-8 -*-
import io
import os
import tarfile

import pytest

from crosspm.helpers.archive import Archive


def make_tar(path, files=(), symlinks=()):
    with tarfile.open(str(path), 'w:gz') as tf:
        for name, data in files:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            tf.addfile(info, io.BytesIO(data))
        for name, target in symlinks:
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tf.addfile(info)


def test_create_and_extract(tmp_path):
    src = tmp_path / 'src'
    (src / 'bin').mkdir(parents=True)
    (src / 'bin' / 'tool').write_bytes(b'tool')
    archive = str(tmp_path / 'package.tar.gz')

    Archive.create(archive, str(src))
    dst = str(tmp_path / 'dst')
    Archive.extract(archive, dst)

    with open(os.path.join(dst, 'bin', 'tool'), 'rb') as f:
        assert f.read() == b'tool'


def test_extract_file(tmp_path):
    archive = tmp_path / 'package.tar.gz'
    make_tar(archive, files=[('a.txt', b'a'), ('b.txt', b'b')])

    dst = str(tmp_path / 'dst')
    assert Archive.extract_file(str(archive), dst, 'b.txt') == os.path.join(dst, 'b.txt')
    assert os.listdir(dst) == ['b.txt']


@pytest.mark.skipif(not hasattr(os, 'symlink') or os.name == 'nt', reason='symlinks are not reliable on Windows')
def test_extract_keeps_symlinks(tmp_path):
    # Python 3.14+ default 'data' filter would reject both of these links
    archive = tmp_path / 'package.tar.gz'
    make_tar(archive, files=[('lib/libx.so.1', b'x')], symlinks=[
        ('lib/libx.so', 'libx.so.1'),
        ('lib/libz.so', '/usr/lib/libz.so.1'),
        ('lib/up', '../../outside'),
    ])

    dst = str(tmp_path / 'dst')
    Archive.extract(str(archive), dst)

    assert os.readlink(os.path.join(dst, 'lib', 'libx.so')) == 'libx.so.1'
    assert os.readlink(os.path.join(dst, 'lib', 'libz.so')) == '/usr/lib/libz.so.1'
    assert os.readlink(os.path.join(dst, 'lib', 'up')) == '../../outside'


@pytest.mark.skipif(not hasattr(tarfile, 'tar_filter'), reason='tarfile extraction filters are not available')
def test_extract_rejects_path_traversal(tmp_path):
    archive = tmp_path / 'package.tar.gz'
    make_tar(archive, files=[('../escape.txt', b'x')])

    with pytest.raises(tarfile.OutsideDestinationError):
        Archive.extract(str(archive), str(tmp_path / 'dst'))
    assert not (tmp_path / 'escape.txt').exists()
