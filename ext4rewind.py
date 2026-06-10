#!/usr/bin/python3

import argparse
import datetime
import io
import sys

import ext4dir
import ext4extent
import ext4inode
import ext4fs


class DirectoryEntry:
    def __init__(self, fs, inode, data, read=True):
        inode_data = data[inode.offset : inode.offset + fs.inode_size]

        inode = ext4inode.INode(inode_data)

        self.data_blocks = self.data_blocks(inode)
        self.data = bytearray()

        self.block_size = fs.block_size

        if read:
            for block_no in self.data_blocks:
                data = fs.read_data_block(block_no)
                self.data.extend(data)

    def shrink(self, count):
        self.data_blocks = self.data_blocks[:count]
        self.data = self.data[: count * self.block_size]

    def update_block_data(self, data_block_no, data):
        if not self.data:
            raise ValueError("Directory entry not read")

        if len(data) != self.block_size:
            raise ValueError(
                f"Data size {len(data)} mismatches block size {self.block_size}"
            )

        for i, block_no in enumerate(self.data_blocks):
            if block_no != data_block_no:
                continue

            size = len(data)
            start = i * size

            self.data[start : start + size] = data
            return

        raise ValueError(f"Block {data_block_no} not found")

    @staticmethod
    def data_blocks(inode):
        if not inode.is_dir():
            raise ValueError(f"Inode not directory: {inode.mode:x}")

        extent_blocks, data_blocks = inode.blocks()

        if extent_blocks:
            raise ValueError(f"Inode uses extent blocks")

        blocks = []

        for extent in data_blocks:
            for block_no in extent.blocks():
                blocks.append(block_no)

        return blocks


def parse_blocks(blocks):
    ranges = []
    for block in blocks:
        if "-" in block:
            r = block.split("-")
            start = int(r[0])
            end = int(r[1]) + 1
        elif block.lower() == "unknown":
            start = ext4fs.BLOCK_NO_UNKNOWN
            end = 0
        else:
            start = int(block)
            end = start + 1
        ranges.append(range(start, end))
    return ranges


def print_journal(fs, args):
    block_ranges = None
    if args.blocks:
        block_ranges = parse_blocks(args.blocks)

    epoch = datetime.date(1970, 1, 1)

    for commit in reversed(fs.journal_commits):
        ts = commit.timestamp.isoformat()

        if args.timestamp:
            if commit.timestamp.date() == epoch:
                print(
                    f"cannot filter journal commit {commit.sequence_no} with timestamp {ts}",
                    file=sys.stderr,
                )
            elif commit.timestamp > args.timestamp:
                continue

        journal_blocks = []

        if block_ranges:
            for journal_block in commit.blocks:
                for block_range in block_ranges:
                    for block_no in block_range:
                        if journal_block.data_block_no == block_no:
                            journal_blocks.append(journal_block)
        else:
            journal_blocks = commit.blocks

        if journal_blocks:
            print(f"Journal Commit: {commit.sequence_no} {ts}")
            for journal_block in journal_blocks:
                print(
                    f"  Journal Block {journal_block.journal_block_no}: Data Block {journal_block.data_block_no}"
                )
            sys.stdout.flush()


def rewind_inode(fs, args):
    inode = fs.inode_data_block(args.inode)

    epoch = datetime.date(1970, 1, 1)

    for i, commit in enumerate(reversed(fs.journal_commits)):
        if args.count is not None and args.count == 0:
            break

        if args.verbose:
            print(
                f"journal commit {i+1} / {len(fs.journal_commits)}\r",
                end="",
                file=sys.stderr,
            )

        ts = commit.timestamp.isoformat()

        is_epoch = False

        if args.timestamp:
            if commit.timestamp.date() == epoch:
                print(
                    f"cannot filter journal commit {commit.sequence_no} with timestamp {ts}",
                    file=sys.stderr,
                )
                is_epoch = True
            elif commit.timestamp > args.timestamp:
                continue

        for journal_block in commit.blocks:
            if args.count is not None and args.count == 0:
                break

            if journal_block.data_block_no == inode.block_no:
                data = fs.read_journal_block(journal_block.journal_block_no)
                inode_data = data[inode.offset : inode.offset + fs.inode_size]

                old_inode = ext4inode.INode(inode_data)

                if args.generation and old_inode.generation != args.generation:
                    continue

                if args.dir and not old_inode.is_dir():
                    continue

                print(f"{ts}")
                print()
                old_inode.print()
                print()
                print()
                sys.stdout.flush()

                if args.count is not None and not is_epoch:
                    args.count -= 1

    if args.verbose:
        print("\n", file=sys.stderr)


def get_dir_data_blocks(fs, inode, data):
    inode_data = data[inode.offset : inode.offset + fs.inode_size]

    i = ext4inode.INode(inode_data)

    if not i.is_dir():
        raise ValueError(f"Inode not directory: {i.mode:x}")

    extent_blocks, data_blocks = i.blocks()

    if extent_blocks:
        raise ValueError(f"Inode uses extent blocks")

    return data_blocks


def rewind_dir(fs, args):
    inode = fs.inode_data_block(args.inode)

    data = fs.read_data_block(inode.block_no)

    dirent = DirectoryEntry(fs, inode, data)

    epoch = datetime.date(1970, 1, 1)

    for i, commit in enumerate(reversed(fs.journal_commits)):
        if args.count is not None and args.count == 0:
            break

        if args.verbose:
            print(
                f"journal commit {i+1} / {len(fs.journal_commits)}\r",
                end="",
                file=sys.stderr,
            )

        ts = commit.timestamp.isoformat()

        is_epoch = False

        if args.timestamp:
            if commit.timestamp.date() == epoch:
                print(
                    f"cannot filter journal commit {commit.sequence_no} with timestamp {ts}",
                    file=sys.stderr,
                )
                is_epoch = True
            elif commit.timestamp > args.timestamp:
                continue

        updated = False

        for journal_block in commit.blocks:
            if args.count is not None and args.count == 0:
                break

            if journal_block.data_block_no == inode.block_no:
                data = fs.read_journal_block(journal_block.journal_block_no)

                new_dirent = DirectoryEntry(fs, inode, data, read=False)

                if new_dirent.data_blocks != dirent.data_blocks:
                    if len(new_dirent.data_blocks) < len(dirent.data_blocks):
                        # Directory entry shrank
                        if (
                            new_dirent.data_blocks
                            == dirent.data_blocks[: len(new_dirent.data_blocks)]
                        ):
                            dirent.shrink(len(new_dirent.data_blocks))
                        else:
                            raise NotImplementedError(
                                f"Inode data blocks shrank in journal block {journal_block.journal_block_no}: {dirent.data_blocks} -> {new_dirent.data_blocks}"
                            )
                    else:
                        # Directory entry grew
                        raise NotImplementedError(
                            f"Inode data blocks grew in journal block {journal_block.journal_block_no}: {dirent.data_blocks} -> {new_dirent.data_blocks}"
                        )

            elif journal_block.data_block_no in dirent.data_blocks:
                data = fs.read_journal_block(journal_block.journal_block_no)

                dirent.update_block_data(journal_block.data_block_no, data)

                updated = True

        if updated:
            entries = ext4dir.parse_dir(
                io.BytesIO(dirent.data), last_inum=fs.inodes[-1]
            )

            if args.filename:
                entries = ext4dir.filter_entries(
                    entries,
                    filename=args.filename,
                )

            if entries:
                print(f"{ts}")
                print()
                ext4dir.print_entries(entries)
                print()
                print()
                sys.stdout.flush()

                if args.count is not None and not is_epoch:
                    args.count -= 1

    if args.verbose:
        print("\n", file=sys.stderr)


def rewind_extent(fs, args):
    epoch = datetime.date(1970, 1, 1)

    for i, commit in enumerate(reversed(fs.journal_commits)):
        if args.count is not None and args.count == 0:
            break

        if args.verbose:
            print(
                f"journal commit {i+1} / {len(fs.journal_commits)}\r",
                end="",
                file=sys.stderr,
            )

        ts = commit.timestamp.isoformat()

        is_epoch = False

        if args.timestamp:
            if commit.timestamp.date() == epoch:
                print(
                    f"cannot filter journal commit {commit.sequence_no} with timestamp {ts}",
                    file=sys.stderr,
                )
                is_epoch = True
            elif commit.timestamp > args.timestamp:
                continue

        for journal_block in commit.blocks:
            if args.count is not None and args.count == 0:
                break

            if journal_block.data_block_no == args.block:
                data = fs.read_journal_block(journal_block.journal_block_no)

                extent_blocks, data_blocks = ext4extent.parse_extent(io.BytesIO(data))

                print(f"{ts}")
                print()
                if data_blocks:
                    print(f"Direct Blocks:")
                    ext4extent.print_data_blocks(data_blocks)
                if extent_blocks:
                    print(f"Extent Blocks:")
                    ext4extent.print_extent_blocks(data_blocks)
                print()
                print()
                sys.stdout.flush()

                if args.count is not None and not is_epoch:
                    args.count -= 1

    if args.verbose:
        print("\n", file=sys.stderr)


def print_blocks(fs, args):
    block_ranges = parse_blocks(args.blocks)

    for block_range in block_ranges:
        fs.print_data_blocks(block_range[0], num=len(block_range))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="rewind ext4 data",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument("--verbose", action="store_true", help="enable verbose output")
    parser.add_argument("--fsstat", default="fsstat", help="path to fsstat binary")
    parser.add_argument("--blkcat", default="blkcat", help="path to blkcat binary")
    parser.add_argument("--jls", default="jls", help="path to jls binary")
    parser.add_argument("--jcat", default="jcat", help="path to jcat binary")
    parser.add_argument(
        "--timestamp", type=datetime.datetime.fromisoformat, help="iso 8601 timestamp"
    )
    parser.add_argument("image", help="path to file-system image")

    subparsers = parser.add_subparsers(required=True)

    journal_parser = subparsers.add_parser(
        "journal",
        help="print journal commits",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    journal_parser.add_argument("blocks", nargs="*", help="block number")
    journal_parser.set_defaults(func=print_journal)

    inode_parser = subparsers.add_parser(
        "inode",
        help="rewind inode data",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    inode_parser.add_argument(
        "--generation", type=int, help="filter by generation number"
    )
    inode_parser.add_argument(
        "--dir", action="store_true", help="filter only directories"
    )
    inode_parser.add_argument("inode", type=int, help="inode number")
    inode_parser.add_argument(
        "count", type=int, nargs="?", help="number of occurrences"
    )
    inode_parser.set_defaults(func=rewind_inode)

    dir_parser = subparsers.add_parser(
        "dir",
        help="rewind directory entry",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    dir_parser.add_argument("--filename", help="filter by file name regex")
    dir_parser.add_argument("inode", type=int, help="inode number")
    dir_parser.add_argument("count", type=int, nargs="?", help="number of occurrences")
    dir_parser.set_defaults(func=rewind_dir)

    extent_parser = subparsers.add_parser(
        "extent",
        help="rewind extent",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    extent_parser.add_argument("block", type=int, help="block number")
    extent_parser.add_argument(
        "count", type=int, nargs="?", help="number of occurrences"
    )
    extent_parser.set_defaults(func=rewind_extent)

    blocks_parser = subparsers.add_parser(
        "blocks",
        help="print data blocks",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    blocks_parser.add_argument("blocks", nargs="+", help="block number")
    blocks_parser.set_defaults(func=print_blocks)

    args = parser.parse_args()

    if args.timestamp and args.timestamp.tzinfo is None:
        args.timestamp = args.timestamp.replace(tzinfo=datetime.timezone.utc)

    fs = ext4fs.FileSystem(
        args.image,
        fsstat=args.fsstat,
        blkcat=args.blkcat,
        jls=args.jls,
        jcat=args.jcat,
    )

    args.func(fs, args)
