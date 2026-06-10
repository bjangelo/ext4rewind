#!/usr/bin/python3

import datetime
import io
import subprocess

from dataclasses import dataclass

BLOCK_NO_UNKNOWN = -1


@dataclass
class BlockGroup:
    inodes: range
    inode_table: range


@dataclass
class InodeDataBlock:
    block_no: int
    offset: int


@dataclass
class JournalBlock:
    journal_block_no: int
    data_block_no: int


@dataclass
class JournalCommit:
    sequence_no: int
    timestamp: datetime.date
    blocks: list[JournalBlock]


class FileSystem:
    def __init__(
        self,
        image,
        fsstat="fsstat",
        blkcat="blkcat",
        jls="jls",
        jcat="jcat",
    ):
        self.image = image
        self.fsstat = fsstat
        self.blkcat = blkcat
        self.jls = jls
        self.jcat = jcat

        self.parse_fs()
        self.parse_journal()

    def parse_number(self, line):
        # Inode Size: 256
        return int(line.split(":")[1].strip())

    def parse_range(self, line):
        #   Inode Range: 647169 - 655360
        span = line.split(":")[1].split(" - ")
        start = int(span[0].strip())
        end = int(span[1].strip())
        if start >= end:
            raise ValueError(f"Invalid range: {line}")
        return range(start, end + 1)

    def parse_fs(self):
        self.groups = []

        args = [self.fsstat, self.image]

        proc = subprocess.Popen(args, stdout=subprocess.PIPE)

        # Group: 16:
        #   Inode Range: 131073 - 139264
        #   Block Range: 524288 - 557055
        #   Layout:
        #     Data bitmap: 524288 - 524288
        #     Inode bitmap: 524304 - 524304
        #     Inode Table: 524320 - 524831
        #     Data Blocks: 524305 - 524319, 524832 - 557055
        #   Free Inodes: 8162 (99%)
        #   Free Blocks: 24527 (74%)
        #   Total Directories: 17
        for line in io.TextIOWrapper(proc.stdout, encoding="utf-8"):
            if line.startswith("Inode Range: "):
                self.inodes = self.parse_range(line)
            elif line.startswith("Inode Size: "):
                self.inode_size = self.parse_number(line)
            elif line.startswith("Block Size: "):
                self.block_size = self.parse_number(line)
            elif line.startswith("Group: "):
                self.groups.append(BlockGroup(range(0), range(0)))
            elif line.startswith("  Inode Range: "):
                group = self.groups[-1]
                group.inodes = self.parse_range(line)
            elif line.startswith("    Inode Table: "):
                group = self.groups[-1]
                group.inode_table = self.parse_range(line)

        rc = proc.wait()
        if rc != 0:
            raise subprocess.CalledProcessError(cmd=" ".join(args), returncode=rc)

    def parse_journal(self):
        self.journal_commits = []
        commit_blocks = []

        args = [self.jls, self.image]

        proc = subprocess.Popen(args, stdout=subprocess.PIPE)

        # 449:    Allocated Descriptor Block (seq: 86722)
        # 450:    Allocated FS Block 524304
        # 451:    Allocated FS Block 1
        # 452:    Allocated FS Block 524321
        # 453:    Allocated FS Block 524320
        # 454:    Allocated FS Block 532513
        # 455:    Allocated FS Block 0
        # 456:    Allocated Commit Block (seq: 86722, sec: 1560958744.1847087104)
        # 457:    Unallocated FS Block Unknown
        # 458:    Unallocated FS Block Unknown
        # 459:    Unallocated FS Block Unknown
        # 460:    Unallocated FS Block Unknown
        # 461:    Unallocated Commit Block (seq: 85154, sec: 1556235206.2304686080)
        # 462:    Unallocated Descriptor Block (seq: 85155)
        # 463:    Unallocated FS Block 524321
        # 464:    Unallocated FS Block 524304
        # 465:    Unallocated FS Block 1
        # 466:    Unallocated FS Block 524320
        # 467:    Unallocated FS Block 532512
        # 468:    Unallocated FS Block 524289
        # 469:    Unallocated FS Block 0
        # 470:    Unallocated Commit Block (seq: 85155, sec: 1556235268.2176497664)
        for line in io.TextIOWrapper(proc.stdout, encoding="utf-8"):
            if "FS Block" in line:
                i = int(line.split(":")[0].strip())
                n = line.split(" ")[3].strip()
                if n == "Unknown":
                    n = BLOCK_NO_UNKNOWN
                else:
                    n = int(n)
                block = JournalBlock(i, n)
                commit_blocks.append(block)
            elif "Commit Block" in line:
                i = int(line.split(":")[0].strip())
                attrs = line.split("(")[1].split(")")[0].split(",")
                seq = attrs[0].split(":")[1].strip()
                sec = attrs[1].split(":")[1].strip()
                sn = int(seq)
                ts = datetime.datetime.fromtimestamp(float(sec), datetime.UTC)

                commit = JournalCommit(sn, ts, commit_blocks)
                self.journal_commits.append(commit)

                commit_blocks = []

        rc = proc.wait()
        if rc != 0:
            raise subprocess.CalledProcessError(cmd=" ".join(args), returncode=rc)

        self.journal_commits.sort(key=lambda commit: commit.sequence_no)

    def inode_data_block(self, inode):
        for group in self.groups:
            if inode not in group.inodes:
                continue
            offset = (inode - group.inodes[0]) * self.inode_size
            block_no = group.inode_table[0] + (offset // self.block_size)
            offset = offset % self.block_size
            return InodeDataBlock(block_no, offset)
        raise ValueError(f"Unknown inode: {inode}")

    def read_data_block(self, block):
        data = subprocess.run(
            [self.blkcat, self.image, str(block)],
            stdout=subprocess.PIPE,
            check=True,
        ).stdout

        return data

    def read_journal_block(self, block):
        data = subprocess.run(
            [self.jcat, self.image, str(block)],
            stdout=subprocess.PIPE,
            check=True,
        ).stdout

        return data

    def print_data_blocks(self, block, num=1):
        subprocess.run(
            [self.blkcat, self.image, str(block), str(num)],
            check=True,
        )

    def print_journal_block(self, block):
        subprocess.run(
            [self.jcat, self.image, str(block)],
            check=True,
        )
