# Public source distribution

This repository contains the MCP/CLI implementation, codecs, generic synthetic native-control samples, tests, installation helpers, documentation, and JSON examples.

Excluded: production PLC/HMI projects, compiled projects, field/editor screenshots, private validation logs, original workspace paths, local account names, process/window handles, Codex configuration, credentials, virtual environments, and generated deliveries.

The B-style reference guide, SVG/PNG board, palette tokens and mockup JSON are original synthetic examples. Their component names, values and model geometry are illustrative. They contain no production CAD, PLC mappings or project screenshots. The PNG is reproducible from scripts/render_design_reference.py; it is a design illustration, not a hardware validation result.

The public capability catalog describes only implementations and profiles actually shipped here. Local production-specific scripts and unpublished field captures are not imported. In particular, private alarm capture variants are excluded; unknown profiles continue to fail explicitly. Public software checks use synthetic fixtures and existing generic samples; raw machine evidence stays in ignored validation/.

Binary samples are small generic Local HMI control captures, not complete engineering projects. Their byte hashes are retained for format calibration. Sidecars contain only sample size, format and hash. Personal and project identifiers were removed from source/documentation; the bundled manifest was rebuilt after sanitization.

The vendor executable is not redistributed. Users supply their own EasyBuilder Pro installation and blank engineering templates. A successful local test does not establish compatibility with every device or firmware. Do not commit your project workspaces or raw validation evidence here.

Public visibility does not assign a blanket open-source license. This publication does not add new license grants for vendor resources or third-party dependencies; see THIRD_PARTY_NOTICES.md.
