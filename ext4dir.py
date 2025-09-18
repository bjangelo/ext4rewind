#!/usr/bin/python3

import argparse
import ctypes
import io
import re
import sys

EXT4_NAME_LEN = 255


class DirectoryEntry(ctypes.LittleEndianStructure):
    _fields_ = [
        ("inode", ctypes.c_uint),
        ("rec_len", ctypes.c_ushort),
        ("name_len", ctypes.c_ubyte),
        ("file_type", ctypes.c_ubyte),
    ]

    def __str__(self):
        return buffer(self)[:]

    def __new__(self, b=None):
        if b:
            de = self.from_buffer_copy(b)
            de.deleted = False
            return de
        else:
            return ctypes.LittleEndianStructure.__new__(self)

    def __init__(self, b=None):
        pass

    def is_tail(self):
        if self.inode != 0:
            return False
        if self.rec_len != 12:
            return False
        if self.name_len != 0:
            return False
        if self.file_type != 0xDE:
            return False
        return True

    def file_type_str(self):
        if self.file_type == 0:
            return "u"
        elif self.file_type == 1:
            return "r"
        elif self.file_type == 2:
            return "d"
        elif self.file_type == 3:
            return "c"
        elif self.file_type == 4:
            return "b"
        elif self.file_type == 5:
            return "p"
        elif self.file_type == 6:
            return "s"
        elif self.file_type == 7:
            return "l"
        else:
            return f"{self.file_type}"


def valid_dir_entry(de, min_rec_len=None, max_rec_len=None, last_inum=None):
    if de.name_len == 0 or de.name_len > EXT4_NAME_LEN:
        return False

    if de.rec_len % 4:
        return False

    if min_rec_len and de.rec_len < min_rec_len:
        return False

    if max_rec_len and de.rec_len > max_rec_len:
        return False

    if last_inum and de.inode > last_inum:
        return False

    return True


def parse_deleted(data, last_inum=None):
    entries = []

    n = ctypes.sizeof(DirectoryEntry)

    while len(data) > n:
        de = DirectoryEntry(data[:n])

        min_rec_len = (ctypes.sizeof(de) + de.name_len + 3) & ~(3)

        if not valid_dir_entry(
            de, min_rec_len=min_rec_len, max_rec_len=len(data), last_inum=last_inum
        ):
            data = data[4:]
            continue

        try:
            de.name = data[n : n + de.name_len].decode("ascii")
        except UnicodeDecodeError:
            data = data[4:]
            continue

        if de.file_type == 0:
            data = data[4:]
            continue

        de.deleted = True

        entries.append(de)

        data = data[4:]

    return entries


def parse_dir(f, last_inum=None):
    entries = []

    while True:
        n = ctypes.sizeof(DirectoryEntry)

        data = f.read(n)
        if len(data) != n:
            break

        de = DirectoryEntry(data)

        min_rec_len = (ctypes.sizeof(de) + de.name_len + 3) & ~(3)

        if de.is_tail():
            f.read(de.rec_len - n)
            continue

        if not valid_dir_entry(de, min_rec_len=min_rec_len):
            break

        de.name = f.read(de.name_len).decode("ascii")
        if len(de.name) != de.name_len:
            break

        n += de.name_len

        if n < min_rec_len:
            f.read(min_rec_len - n)

        if de.inode == 0:
            de.deleted = True

        entries.append(de)

        if de.rec_len > min_rec_len:
            data = f.read(de.rec_len - min_rec_len)

            if len(data) > ctypes.sizeof(DirectoryEntry):
                deleted_entries = parse_deleted(data)
                if deleted_entries:
                    entries.extend(deleted_entries)

    return entries


def filter_entries(entries, deleted=True, undeleted=True, filename=None):
    filtered = []

    pattern = None
    if filename:
        pattern = re.compile(filename)

    for entry in entries:
        if entry.name == "." or entry.name == "..":
            continue
        if pattern and not pattern.search(entry.name):
            continue
        if entry.deleted:
            if deleted:
                filtered.append(entry)
        else:
            if undeleted:
                filtered.append(entry)

    return filtered


def print_entries(entries):
    for entry in entries:
        if entry.deleted:
            print(f"{entry.file_type_str()} {entry.inode}:  *  {entry.name}")
        else:
            print(f"{entry.file_type_str()} {entry.inode}:     {entry.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="parse ext4 directory entries",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "-d", "--deleted", action="store_true", help="display deleted entries only"
    )
    parser.add_argument(
        "-u", "--undeleted", action="store_true", help="display undeleted entries only"
    )

    args = parser.parse_args()

    f = sys.stdin.buffer

    entries = parse_dir(f)

    if not args.deleted and not args.undeleted:
        args.deleted = True
        args.undeleted = True

    entries = filter_entries(entries, deleted=args.deleted, undeleted=args.undeleted)

    print_entries(entries)
