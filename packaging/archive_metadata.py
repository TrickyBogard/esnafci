"""Keep private build-machine ownership metadata out of release archives."""

def neutral_tar_owner(info):
    # Archive paths, bytes, modes and timestamps are intentionally unchanged.
    # tarfile.add otherwise records the builder's local uid/gid/user/group.
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    for key in ("uid", "gid", "uname", "gname"):
        info.pax_headers.pop(key, None)
    return info
