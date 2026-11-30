# Third-party and source notices

- EasyBuilder Pro and Weintek are third-party products. This repository is an independent local engineering integration and is not an official vendor SDK. Vendor software, help files, complete templates, projects, fonts and library artwork are not distributed here.
- `emtp-toolkit` 1.0.0 is an optional external dependency downloaded from https://github.com/taozhejun/ebpro-hmi-toolkit/releases/tag/v1.0.0 . The wheel and its source are not vendored in this repository. The release URL and SHA256 are pinned in pyproject.toml. No license grant is inferred from public availability; consult the upstream publisher for its terms.
- `parser_compat.py`, `s7_symbols.py`, `datalog_compat.py` and `alarm_profile.py` contain local compatibility logic and format profiles. They do not modify or redistribute the dependency installation.
- Files under `src/superebpro/vendor` are local adapters/codecs and generic captured test objects retained for reproducible calibration; `vendor` is a historical directory name. No manufacturer executables are included. File integrity is recorded in `manifest.json`.
- Other Python packages are installed as dependencies and remain under their respective licenses. This publication does not relicense them or assign an overall open-source license.
