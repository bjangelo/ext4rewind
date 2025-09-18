#!/usr/bin/python3

import ctypes
import datetime
import io
import sys

from ext4extent import ExtentHeader, ExtentIndex, Extent, parse_extent

S_IXOTH = 0x1
S_IWOTH = 0x2
S_IROTH = 0x4
S_IXGRP = 0x8
S_IWGRP = 0x10
S_IRGRP = 0x20
S_IXUSR = 0x40
S_IWUSR = 0x80
S_IRUSR = 0x100
S_ISVTX = 0x200
S_ISGID = 0x400
S_ISUID = 0x800

S_IFIFO = 0x1000
S_IFCHR = 0x2000
S_IFDIR = 0x4000
S_IFBLK = 0x6000
S_IFREG = 0x8000
S_IFLNK = 0xA000
S_IFSOCK = 0xC000

EXT4_SECRM_FL = 0x1
EXT4_UNRM_FL = 0x2
EXT4_COMPR_FL = 0x4
EXT4_SYNC_FL = 0x8
EXT4_IMMUTABLE_FL = 0x10
EXT4_APPEND_FL = 0x20
EXT4_NODUMP_FL = 0x40
EXT4_NOATIME_FL = 0x80
EXT4_DIRTY_FL = 0x100
EXT4_COMPRBLK_FL = 0x200
EXT4_NOCOMPR_FL = 0x400
EXT4_ENCRYPT_FL = 0x800
EXT4_INDEX_FL = 0x1000
EXT4_IMAGIC_FL = 0x2000
EXT4_JOURNAL_DATA_FL = 0x4000
EXT4_NOTAIL_FL = 0x8000
EXT4_DIRSYNC_FL = 0x10000
EXT4_TOPDIR_FL = 0x20000
EXT4_HUGE_FILE_FL = 0x40000
EXT4_EXTENTS_FL = 0x80000
EXT4_VERITY_FL = 0x100000
EXT4_EA_INODE_FL = 0x200000
EXT4_EOFBLOCKS_FL = 0x400000
EXT4_SNAPFILE_FL = 0x01000000
EXT4_SNAPFILE_DELETED_FL = 0x04000000
EXT4_SNAPFILE_SHRUNK_FL = 0x08000000
EXT4_INLINE_DATA_FL = 0x10000000
EXT4_PROJINHERIT_FL = 0x20000000
EXT4_RESERVED_FL = 0x80000000


class INode(ctypes.LittleEndianStructure):
    _fields_ = [
        ("mode", ctypes.c_ushort),
        ("uid_lo", ctypes.c_ushort),
        ("size_lo", ctypes.c_uint),
        ("atime", ctypes.c_uint),
        ("ctime", ctypes.c_uint),
        ("mtime", ctypes.c_uint),
        ("dtime", ctypes.c_uint),
        ("gid_lo", ctypes.c_ushort),
        ("links_count", ctypes.c_ushort),
        ("blocks_lo", ctypes.c_uint),
        ("flags", ctypes.c_uint),
        ("version", ctypes.c_uint),  # osd1
        ("block", 60 * ctypes.c_ubyte),
        ("generation", ctypes.c_uint),
        ("file_acl_lo", ctypes.c_uint),
        ("size_high", ctypes.c_uint),
        ("obso_faddr", ctypes.c_uint),
        ("blocks_high", ctypes.c_ushort),  # osd2
        ("file_acl_high", ctypes.c_ushort),  # osd2
        ("uid_high", ctypes.c_ushort),  # osd2
        ("gid_high", ctypes.c_ushort),  # osd2
        ("checksum_lo", ctypes.c_ushort),  # osd2
        ("reserved", ctypes.c_ushort),  # osd2
        ("extra_isize", ctypes.c_ushort),
        ("checksum_hi", ctypes.c_ushort),
        ("ctime_extra", ctypes.c_uint),
        ("mtime_extra", ctypes.c_uint),
        ("atime_extra", ctypes.c_uint),
        ("crtime", ctypes.c_uint),
        ("crtime_extra", ctypes.c_uint),
        ("version_hi", ctypes.c_uint),
        ("projid", ctypes.c_uint),
    ]

    def __str__(self):
        return buffer(self)[:]

    def __new__(self, b=None):
        if b:
            return self.from_buffer_copy(b)
        else:
            return ctypes.LittleEndianStructure.__new__(self)

    def __init__(self, b=None):
        pass

    def uid(self):
        return self.uid_lo + (self.uid_high << 16)

    def gid(self):
        return self.gid_lo + (self.gid_high << 16)

    def size(self):
        return self.size_lo + (self.size_high << 32)

    def accessed(self):
        s = self.atime
        ns = self.atime_extra >> 2
        ts = datetime.datetime.fromtimestamp(float(f"{s}.{ns}"), datetime.UTC)
        return ts.isoformat(sep=" ")

    def file_modified(self):
        s = self.mtime
        ns = self.mtime_extra >> 2
        ts = datetime.datetime.fromtimestamp(float(f"{s}.{ns}"), datetime.UTC)
        return ts.isoformat(sep=" ")

    def inode_modified(self):
        s = self.ctime
        ns = self.ctime_extra >> 2
        ts = datetime.datetime.fromtimestamp(float(f"{s}.{ns}"), datetime.UTC)
        return ts.isoformat(sep=" ")

    def file_created(self):
        s = self.crtime
        ns = self.crtime_extra >> 2
        ts = datetime.datetime.fromtimestamp(float(f"{s}.{ns}"), datetime.UTC)
        return ts.isoformat(sep=" ")

    def file_deleted(self):
        s = self.dtime
        ts = datetime.datetime.fromtimestamp(s, datetime.UTC)
        return ts.isoformat(sep=" ")

    def is_dir(self):
        return self.mode & S_IFDIR == S_IFDIR

    def mode_str(self):
        if self.mode & S_IFSOCK == S_IFSOCK:
            s = "s"
        elif self.mode & S_IFLNK == S_IFLNK:
            s = "l"
        elif self.mode & S_IFREG == S_IFREG:
            s = "-"
        elif self.mode & S_IFBLK == S_IFBLK:
            s = "b"
        elif self.mode & S_IFDIR == S_IFDIR:
            s = "d"
        elif self.mode & S_IFCHR == S_IFDIR:
            s = "c"
        elif self.mode & S_IFIFO == S_IFIFO:
            s = "p"
        else:
            raise ValueError("Unknown file type: {self.mode}")

        if self.mode & S_IRUSR:
            s += "r"
        else:
            s += "-"
        if self.mode & S_IWUSR:
            s += "w"
        else:
            s += "-"
        if self.mode & S_IXUSR:
            s += "x"
        else:
            s += "-"

        if self.mode & S_IRGRP:
            s += "r"
        else:
            s += "-"
        if self.mode & S_IWGRP:
            s += "w"
        else:
            s += "-"
        if self.mode & S_IXGRP:
            s += "x"
        else:
            s += "-"

        if self.mode & S_IROTH:
            s += "r"
        else:
            s += "-"
        if self.mode & S_IWOTH:
            s += "w"
        else:
            s += "-"
        if self.mode & S_IXOTH:
            s += "x"
        else:
            s += "-"

        return s

    def flags_str(self):
        flags = ""
        if self.flags & EXT4_SECRM_FL:
            flags += "Secure Delete, "
        if self.flags & EXT4_UNRM_FL:
            flags += "Undelete, "
        if self.flags & EXT4_COMPR_FL:
            flags += "Compressed, "
        if self.flags & EXT4_SYNC_FL:
            flags += "Sync Updates, "
        if self.flags & EXT4_IMMUTABLE_FL:
            flags += "Immutable, "
        if self.flags & EXT4_APPEND_FL:
            flags += "Append Only, "
        if self.flags & EXT4_NODUMP_FL:
            flags += "Do Not Dump, "
        if self.flags & EXT4_NOATIME_FL:
            flags += "No A-Time, "
        if self.flags & EXT4_DIRTY_FL:
            flags += "Dirty Compressed File, "
        if self.flags & EXT4_COMPRBLK_FL:
            flags += "Compressed Clusters, "
        if self.flags & EXT4_NOCOMPR_FL:
            flags += "Do Not Compress, "
        if self.flags & EXT4_ENCRYPT_FL:
            flags += "Encrypted Inode, "
        if self.flags & EXT4_INDEX_FL:
            flags += "Hash Indexed Directory, "
        if self.flags & EXT4_IMAGIC_FL:
            flags += "AFS Magic Directory, "
        if self.flags & EXT4_JOURNAL_DATA_FL:
            flags += "Journal Data, "
        if self.flags & EXT4_NOTAIL_FL:
            flags += "Do Not Merge Tail, "
        if self.flags & EXT4_DIRSYNC_FL:
            flags += "Directory Sync, "
        if self.flags & EXT4_TOPDIR_FL:
            flags += "Top Directory, "
        if self.flags & EXT4_HUGE_FILE_FL:
            flags += "Huge File, "
        if self.flags & EXT4_EXTENTS_FL:
            flags += "Extents, "
        if self.flags & EXT4_VERITY_FL:
            flags += "Verity Protected, "
        if self.flags & EXT4_EA_INODE_FL:
            flags += "Large Extended Attribute, "
        if self.flags & EXT4_EOFBLOCKS_FL:
            flags += "Blocks Allocated Beyond EOF, "
        if self.flags & EXT4_SNAPFILE_FL:
            flags += "Snapshot, "
        if self.flags & EXT4_SNAPFILE_DELETED_FL:
            flags += "Deleted Snapshot, "
        if self.flags & EXT4_SNAPFILE_SHRUNK_FL:
            flags += "Shrunk Snapshot, "
        if self.flags & EXT4_INLINE_DATA_FL:
            flags += "Inline Data, "
        if self.flags & EXT4_PROJINHERIT_FL:
            flags += "Inherited project ID, "
        if self.flags & EXT4_RESERVED_FL:
            flags += "Reserved, "
        return flags

    def blocks(self):
        data = bytes(self.block)
        return parse_extent(io.BytesIO(data))

    def print(self):
        print(f"Generation Id: {self.generation}")
        print(f"uid / gid: {self.uid()} / {self.gid()}")
        print(f"mode: {self.mode_str()}")
        print(f"Flags: {self.flags_str()}")
        print(f"size: {self.size()}")
        print(f"num of links: {self.links_count}")
        print()

        print(f"Inode Times:")
        print(f"Accessed:       {self.accessed()}")
        print(f"File Modified:  {self.file_modified()}")
        print(f"Inode Modified: {self.inode_modified()}")
        print(f"File Created:   {self.file_created()}")
        if self.dtime:
            print(f"File Deleted:   {self.file_deleted()}")
        print()

        if self.flags & EXT4_EXTENTS_FL:
            extent_blocks, data_blocks = self.blocks()
            if data_blocks:
                print(f"Direct Blocks:")
                for ext in data_blocks:
                    blocks = ext.blocks()
                    if len(blocks) == 1:
                        print(f"{blocks[0]}")
                    else:
                        print(f"{blocks[0]}-{blocks[-1]} ({len(blocks)})")
            if extent_blocks:
                print(f"Extent Blocks:")
                for idx in extent_blocks:
                    print(f"{idx.leaf_block()}")


if __name__ == "__main__":
    f = sys.stdin.buffer

    n = ctypes.sizeof(INode)
    i = INode(f.read(n))

    i.print()
