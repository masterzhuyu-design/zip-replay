# ZIP Replay

Rebuild a release from a known source tree and a reviewable JSON file list. The verifier compares the entire archive with the rebuild, including headers. It does not extract or execute the archive. JSON output gives per-file SHA-256 values, the archive digest and the first differing byte on a mismatch.

**可复现 ZIP 打包** · 只打包清单列出的常规文件。修改时间和清单顺序变化时，内容不变就能重建一致的归档。可用新检出的源码独立复验下载包。

## Run from source

Python 3.10+, standard library. Start with a fresh output path.

```sh
python zipreplay.py pack examples/input examples/list.json ferry.zip --json
python zipreplay.py verify examples/input examples/list.json ferry.zip
python -m unittest -v
```

Try editing the CSV in a temporary copy and verifying the original ZIP again. Exit 0 indicates a match, 1 reports a difference and 2 indicates invalid input or an I/O error. Offsets are zero-based.

## Make your own release

Write a UTF-8 JSON array of relative file names, for example `["README.md", "src/main.py"]`. Run the two commands with the root directory, list and ZIP. This project ships its own `release.json`.

* Paths use forward slashes and NFC Unicode. Duplicate or case-conflicting entries, parent traversal, linked members and commonly nonportable names are rejected. Only named files are included. Review the list before publishing.
* Members have a fixed date and mode 0644 and use ZIP_STORED to avoid differences between compressors. The output can be larger than a compressed ZIP. No empty directories or executable modes are retained.
* Builds stream through a temporary file. Allow temporary disk space for one uncompressed archive in addition to the output. Do not edit the tree during packing.
* Compare the same input bytes and Python implementation. Line-ending conversions or altered source bytes affect the result. Verification checks reproducibility against the supplied sources. It cannot establish authorship.

MIT · v0.1.0
