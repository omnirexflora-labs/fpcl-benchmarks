"""Installed implementation-artifact verification for FPCL benchmarks."""

from __future__ import annotations

from importlib import metadata


EXPECTED_OMNICLAW_VERSION = "0.0.8"


def artifact_metadata() -> dict[str, str]:
    """Return stable benchmark metadata for the released OmniClaw package."""
    try:
        installed_version = metadata.version("omniclaw")
    except metadata.PackageNotFoundError as exc:
        raise SystemExit(
            "The FPCL benchmark suite requires omniclaw=="
            f"{EXPECTED_OMNICLAW_VERSION}. Install the benchmark environment first."
        ) from exc

    if installed_version != EXPECTED_OMNICLAW_VERSION:
        raise SystemExit(
            "The FPCL benchmark suite is pinned to omniclaw=="
            f"{EXPECTED_OMNICLAW_VERSION}; found omniclaw=={installed_version}."
        )

    import omniclaw

    runtime_version = getattr(omniclaw, "__version__", installed_version)
    if runtime_version != EXPECTED_OMNICLAW_VERSION:
        raise SystemExit(
            "Imported omniclaw reports __version__="
            f"{runtime_version!r}; expected {EXPECTED_OMNICLAW_VERSION!r}."
        )

    return {
        "artifact_package": "omniclaw",
        "artifact_version": installed_version,
        "artifact_requirement": f"omniclaw=={EXPECTED_OMNICLAW_VERSION}",
        "artifact_source": "PyPI",
    }
