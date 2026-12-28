# Standalone redistribution materials

The bundle step uses managed CPython 3.14.7 build 20260901. Run the release build in a clean environment. A Python or watchfiles version change requires reviewing these inputs again.

- `python-runtime.txt` includes the license directory from [python-build-standalone 20260901](https://github.com/astral-sh/python-build-standalone/releases/tag/20260901). The 3.14.7 Linux x86-64 GNU and Darwin arm64 PGO+LTO and Windows x86-64 MSVC PGO full archives had the same texts after normalizing line endings. Additional Zstandard and zlib-ng notices come from Fedora 44 libzstd and zlib-ng. The combined file includes optional libraries.
- `linux-runtime.txt` includes COPYING3 and COPYING.RUNTIME from Fedora 44 libgcc for GNU runtime libraries. Check the actual native file list for each build.
- `watchfiles-rust.txt` covers the 46 external entries of Cargo.lock in the [watchfiles 1.3.0 source distribution](https://pypi.org/project/watchfiles/1.3.0/). Verify the sdist against uv.lock and each crates.io archive against Cargo.lock. Collect root LICENSE, COPYING, COPYRIGHT and NOTICE files including suffixes, normalize whitespace at line ends and group identical texts. Some crates are specific to other targets or build tools.
- `scripts/notices.py` maps the frozen Python module inventory to locked distributions. It includes their wheel license files, the PyInstaller terms and bootloader exception, Pillow's bundled notices, MyDrop's MIT license, and the browser dependency notice. The ordinary wheel depends on separately installed Python packages and carries MyDrop and noble-hashes licenses.

Before releasing, review the generated MyDrop-NOTICES.txt on each target. Compare all native entries to the build inputs and verify any platform runtime redistribution terms. Review the source, modification and replacement requirements for pystray and, on Linux, python-xlib with the maintainer responsible for licensing. Record how recipients can obtain corresponding source and rebuild or replace those libraries. Do not treat the generated text alone as clearance.

### Source attribution inputs for 0.1.1

- The [pyobjc-core 13.1 sdist](https://pypi.org/project/pyobjc-core/13.1/#files) hashed to `fd73c9020389c325d2045992134a8d89f8f554b46084c8ff36fe05a54bc9996e` as locked. The CPython 3.14 universal2 core wheel contains no license file. Its fallback here is the exact `pyobjc_core-13.1/License.txt` from that source archive, SHA-256 `0ca04b07928d4872b9d9bb22187ca0426dd8bfab08f26eada0999a71dc81aaff`. This also matches the Cocoa and Quartz 13.1 wheel license texts.
- For pystray 0.19.5 and python-xlib 0.33, collect copyright lines from the locked distributions' Python files before freezing strips the comments. Retain the upstream GPL and LGPL license files. The generator identifies both libraries and their use near the top of the notices and includes the FreeType and Independent JPEG Group acknowledgments.
- Source URLs in the generated notices identify upstream inputs. They alone do not establish that the complete matching source and recombination materials are available to recipients. Review the release gates before distribution.
