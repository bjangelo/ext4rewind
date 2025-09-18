# Ext4 Rewind

Ext4 Rewind is a crude attempt to automate deleted file analysis and recovery
from ext4 file-systems.

The underlying logic is likely not that different from related tools.

* [extundelete](https://extundelete.sourceforge.net/)
* [ext4magic](https://ext4magic.sourceforge.net/ext4magic_en.html)

However, going through the process manually is insightful for understanding
how deleted files could be recovered.

This code is crude, uncommented, and relies on the output format of sleuthkit
tools (which is far from a stable API).

1. [Requirements](#requirements)
2. [Commands](#commands)
   - [journal](#journal)
   - [inode](#inode)
   - [dir](#dir)
   - [extent](#extent)
   - [blocks](#blocks)
3. [References](#references)

## Requirements

Ext4 Rewind is built on-top of [sleuthkit](https://github.com/sleuthkit/sleuthkit) command line tools.

A fork of sleuthkit is currently required until [this issue](https://github.com/sleuthkit/sleuthkit/issues/1475) is resolved upstream.

* [sleuthkit](https://github-fw.tesla.com/bangelo/sleuthkit/tree/ext4-journal-dentry-size-fix)

## Commands

### journal

The `journal` command will print journal commit blocks in reverse chronological order.

```
ext4rewind.py /dev/mapper/dvg-home journal
```

### inode

The `inode` command will print an inode in reverse chronological order.

```
ext4rewind.py /dev/mapper/dvg-home inode 131074
```

### dir

The `dir` command will print a directory entry in reverse chronological order.

```
ext4rewind.py /dev/mapper/dvg-home dir 131074
```

### extent

The `extent` command will print an extent in reverse chronological order.

```
ext4rewind.py /dev/mapper/dvg-home extent 558590
```

### blocks

The `blocks` command will print the content of data blocks.

```
ext4rewind.py /dev/mapper/dvg-home blocks 532513 532583-532584
```

## References

* [Index Nodes](https://www.kernel.org/doc/html/latest/filesystems/ext4/inodes.html)
    * [The Contents of inode.i_block](https://www.kernel.org/doc/html/latest/filesystems/ext4/ifork.html)
* [Directory Entries](https://www.kernel.org/doc/html/latest/filesystems/ext4/directory.html)
* [Journal](https://www.kernel.org/doc/html/latest/filesystems/ext4/journal.html)
