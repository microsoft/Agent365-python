# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""
Custom build backend that wraps setuptools.build_meta to inject centralized
version constraints into published wheel metadata.

Note: Individual sdist publishing is not supported; packages are published as
wheels only from CI.

Usage in package pyproject.toml:
  [build-system]
  requires = ["setuptools>=68", "wheel", "tzdata", "tomlkit", "packaging"]
  build-backend = "build_backend"

The build backend module is resolved via PYTHONPATH, which must include the
path to this directory (versioning/helper) when building. The CI pipeline sets
this automatically. For local builds, use 'uv build' from the repo root, or
set PYTHONPATH manually:
  export PYTHONPATH="$(git rev-parse --show-toplevel)/versioning/helper:$PYTHONPATH"
  python -m build --no-isolation --wheel
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import tomlkit
from setup_utils import _parse_root_constraints
from setuptools.build_meta import (
    build_editable,
    build_sdist,
    build_wheel,
    get_requires_for_build_editable,
    get_requires_for_build_sdist,
    get_requires_for_build_wheel,
    prepare_metadata_for_build_editable,
    prepare_metadata_for_build_wheel,
)

__all__ = [
    "build_editable",
    "build_sdist",
    "build_wheel",
    "get_requires_for_build_editable",
    "get_requires_for_build_sdist",
    "get_requires_for_build_wheel",
    "prepare_metadata_for_build_editable",
    "prepare_metadata_for_build_wheel",
]


def _get_package_version() -> str:
    """Get the package version from the environment variable set by CI/CD."""
    return os.environ.get("AGENT365_PYTHON_SDK_PACKAGE_VERSION", "0.0.0")


def _normalize_name(name: str) -> str:
    return name.lower().replace("_", "-")


def _minor_compatible_specifier(package_version: str) -> str:
    """Return '>= X.Y.0, < X.(Y+1).0' for the release series of package_version."""
    from packaging.version import Version

    parsed = Version(package_version)
    return f">= {parsed.major}.{parsed.minor}.0, < {parsed.major}.{parsed.minor + 1}.0"


def _get_minor_compatible_internal_deps(doc: tomlkit.TOMLDocument) -> frozenset[str]:
    """
    Read [tool.agent365.build].minor-compatible-internal-dependencies.

    Internal dependencies listed there accept any release in the same X.Y series as
    the build version instead of the exact build version, so a patch release of one
    package can ship without republishing the packages it depends on.
    """
    names = doc.get("tool", {}).get("agent365", {}).get("build", {})
    names = names.get("minor-compatible-internal-dependencies", [])
    return frozenset(_normalize_name(str(name)) for name in names)


def _apply_constraints_to_list(
    deps: tomlkit.items.Array,
    root_constraints: dict[str, str],
    package_version: str,
    minor_compatible_internal_deps: frozenset[str] = frozenset(),
) -> bool:
    """
    Apply version constraints to a tomlkit dependency array in-place.

    Returns True if any changes were made.
    """
    from packaging.requirements import Requirement

    changed = False
    for i, dep in enumerate(deps):
        if not isinstance(dep, str):
            continue
        stripped = dep.strip()

        # Parse the requirement to correctly handle environment markers
        # e.g. 'pkg; python_version < "3.12"' should not be treated as constrained
        try:
            req = Requirement(stripped)
            name = req.name
            has_specifier = bool(req.specifier)
            marker_suffix = f" ; {req.marker}" if req.marker else ""
        except Exception:
            # Fallback: split off markers manually
            base, sep, marker_rest = stripped.partition(";")
            name = base.strip()
            has_specifier = False
            marker_suffix = f";{marker_rest}" if sep else ""

        # Skip deps that already have version constraints
        if has_specifier:
            continue

        if name.startswith("microsoft-agents-a365-"):
            if _normalize_name(name) in minor_compatible_internal_deps:
                specifier = _minor_compatible_specifier(package_version)
                deps[i] = f"{name} {specifier}{marker_suffix}"
            else:
                # Pin internal deps to exact build version
                deps[i] = f"{name} == {package_version}{marker_suffix}"
            changed = True
        else:
            # Apply root constraint for external deps
            normalized = _normalize_name(name)
            if normalized in root_constraints:
                deps[i] = f"{root_constraints[normalized]}{marker_suffix}"
                changed = True
            else:
                print(
                    f"Warning: No constraint found for bare dependency '{name}'. "
                    f"It will be published without a version constraint.",
                    file=sys.stderr,
                )
    return changed


def _apply_constraints(pyproject_path: Path) -> str | None:
    """
    Rewrite pyproject.toml to include version constraints on all bare deps.

    Uses tomlkit for safe TOML round-tripping that preserves comments,
    formatting, and handles multiline arrays and alternate quoting styles.

    - Internal deps (microsoft-agents-a365-*) get pinned to == current build version,
      except those listed in [tool.agent365.build].minor-compatible-internal-dependencies,
      which get >= X.Y.0, < X.(Y+1).0 for the build version's X.Y series
    - External deps get the centralized constraint from root pyproject.toml
    - Both [project].dependencies and [project.optional-dependencies] are processed

    Returns the original content so it can be restored, or None if no changes needed.
    """
    original = pyproject_path.read_text(encoding="utf-8")
    doc = tomlkit.parse(original)

    project = doc.get("project")
    if project is None:
        return None

    root_constraints = _parse_root_constraints(pyproject_path)
    package_version = _get_package_version()
    minor_compatible = _get_minor_compatible_internal_deps(doc)

    changed = False

    # Process [project].dependencies
    deps = project.get("dependencies")
    if deps is not None:
        changed |= _apply_constraints_to_list(
            deps, root_constraints, package_version, minor_compatible
        )

    # Process [project.optional-dependencies]
    opt_deps = project.get("optional-dependencies")
    if opt_deps is not None:
        for group_name in opt_deps:
            group = opt_deps[group_name]
            changed |= _apply_constraints_to_list(
                group, root_constraints, package_version, minor_compatible
            )

    if not changed:
        return None

    pyproject_path.write_text(tomlkit.dumps(doc), encoding="utf-8")
    return original


def _restore(pyproject_path: Path, original: str | None) -> None:
    """Restore the original pyproject.toml content."""
    if original is not None:
        pyproject_path.write_text(original, encoding="utf-8")


# Override build_wheel to inject constraints
_orig_build_wheel = build_wheel


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    pyproject = Path("pyproject.toml")
    original = _apply_constraints(pyproject)
    try:
        return _orig_build_wheel(wheel_directory, config_settings, metadata_directory)
    finally:
        _restore(pyproject, original)


# Override build_sdist to inject constraints
_orig_build_sdist = build_sdist


def build_sdist(sdist_directory, config_settings=None):
    pyproject = Path("pyproject.toml")
    original = _apply_constraints(pyproject)
    try:
        return _orig_build_sdist(sdist_directory, config_settings)
    finally:
        _restore(pyproject, original)


# Override prepare_metadata_for_build_wheel to inject constraints
_orig_prepare_metadata = prepare_metadata_for_build_wheel


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    pyproject = Path("pyproject.toml")
    original = _apply_constraints(pyproject)
    try:
        return _orig_prepare_metadata(metadata_directory, config_settings)
    finally:
        _restore(pyproject, original)
