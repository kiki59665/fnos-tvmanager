#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在 Windows 上使用 fnpack 打包后，补齐 Linux 可执行权限。"""
import io
import os
import sys
import tarfile

fpk = sys.argv[1]
EXEC_NAMES = {"cmd/main", "cmd/install_init", "cmd/install_callback",
              "cmd/upgrade_init", "cmd/upgrade_callback",
              "cmd/uninstall_init", "cmd/uninstall_callback",
              "cmd/config_init", "cmd/config_callback"}

with tarfile.open(fpk, "r:gz") as tf:
    members = []
    for m in tf.getmembers():
        if m.isfile():
            data = tf.extractfile(m).read()
            members.append((m, data))
        else:
            members.append((m, None))

new_members = []
for m, data in members:
    if m.name == "app.tgz" and data is not None:
        inner_buf = io.BytesIO(data)
        with tarfile.open(fileobj=inner_buf, mode="r:*") as inner:
            inner_items = []
            for im in inner.getmembers():
                idata = inner.extractfile(im).read() if im.isfile() else None
                inner_items.append((im, idata))
        out_buf = io.BytesIO()
        with tarfile.open(fileobj=out_buf, mode="w:gz") as inner_out:
            for im, idata in inner_items:
                im.mode = 0o755 if im.isdir() or im.name.endswith(("ui/index.cgi", "server.py")) else (0o644 if im.isfile() else im.mode)
                im.uid = 0
                im.gid = 0
                im.uname = "root"
                im.gname = "root"
                ti = tarfile.TarInfo(im.name)
                ti.mode = im.mode
                ti.uid = 0
                ti.gid = 0
                ti.uname = "root"
                ti.gname = "root"
                ti.mtime = im.mtime
                ti.type = im.type
                ti.linkname = im.linkname
                if idata is not None:
                    ti.size = len(idata)
                    inner_out.addfile(ti, io.BytesIO(idata))
                else:
                    ti.size = 0
                    inner_out.addfile(ti)
        data = out_buf.getvalue()

    ti = tarfile.TarInfo(m.name)
    if m.isdir():
        ti.type = tarfile.DIRTYPE
        ti.mode = 0o755
        ti.size = 0
        new_members.append((ti, None))
    else:
        ti.type = tarfile.REGTYPE
        ti.mode = 0o755 if m.name in EXEC_NAMES else 0o644
        ti.size = len(data or b"")
        new_members.append((ti, data))
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    ti.mtime = m.mtime

tmp = fpk + ".tmp"
with tarfile.open(tmp, "w:gz") as out:
    for ti, data in new_members:
        if data is not None:
            out.addfile(ti, io.BytesIO(data))
        else:
            out.addfile(ti)
os.replace(tmp, fpk)
print("fixed", fpk)
