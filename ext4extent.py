#!/usr/bin/python3

import ctypes
import sys

EXT4_EXT_MAGIC = 0xF30A


class ExtentHeader(ctypes.LittleEndianStructure):
    _fields_ = [
        ("magic", ctypes.c_ushort),
        ("entries", ctypes.c_ushort),
        ("max", ctypes.c_ushort),
        ("depth", ctypes.c_ushort),
        ("generation", ctypes.c_uint),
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


class ExtentIndex(ctypes.LittleEndianStructure):
    _fields_ = [
        ("block", ctypes.c_uint),
        ("leaf_lo", ctypes.c_uint),
        ("leaf_hi", ctypes.c_ushort),
        ("unused", ctypes.c_ushort),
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

    def leaf_block(self):
        return self.leaf_lo + (self.leaf_hi << 32)


class Extent(ctypes.LittleEndianStructure):
    _fields_ = [
        ("block", ctypes.c_uint),
        ("len", ctypes.c_ushort),
        ("start_hi", ctypes.c_ushort),
        ("start_lo", ctypes.c_uint),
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

    def blocks(self):
        blocks = []
        block = self.start_lo + (self.start_hi << 32)
        for i in range(0, self.len):
            blocks.append(block + i)
        return blocks


def parse_extent(f):
    n = ctypes.sizeof(ExtentHeader)
    hdr = ExtentHeader(f.read(n))
    if hdr.magic != EXT4_EXT_MAGIC:
        raise ValueError(f"Invalid extent header magic: {hdr.magic:x}")

    extent_blocks = []
    data_blocks = []

    for i in range(hdr.entries):
        if hdr.depth > 0:
            n = ctypes.sizeof(ExtentIndex)
            idx = ExtentIndex(f.read(n))
            extent_blocks.append(idx)
        else:
            n = ctypes.sizeof(Extent)
            ext = Extent(f.read(n))
            data_blocks.append(ext)

    extent_blocks.sort(key=lambda idx: idx.block)
    data_blocks.sort(key=lambda ext: ext.block)

    return extent_blocks, data_blocks


def print_data_blocks(data_blocks):
    for extent in data_blocks:
        blocks = extent.blocks()
        if len(blocks) == 1:
            print(f"{blocks[0]}")
        else:
            print(f"{blocks[0]}-{blocks[-1]} ({len(blocks)})")


def print_extent_blocks(extent_blocks):
    for index in extent_blocks:
        print(f"{index.leaf_block()}")


if __name__ == "__main__":
    f = sys.stdin.buffer

    extent_blocks, data_blocks = parse_extent(f)

    if data_blocks:
        print(f"Direct Blocks:")
        print_data_blocks(data_blocks)
    if extent_blocks:
        print(f"Extent Blocks:")
        print_extent_blocks(extent_blocks)
