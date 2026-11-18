"""Release gate for the memory-only Celsius llama-cpp-python binding.

Check provenance and installed-package policy without loading any AI model.
Run inside the environment that will actually serve the user.
"""

from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.build_memory_only_llama import VERSION, verify_distribution


def verify_release_native() -> None:
    distribution = metadata.distribution("llama_cpp_python")
    if distribution.version != VERSION:
        raise RuntimeError(
            f"Native binding {distribution.version} is not approved; expected {VERSION}"
        )
    receipt = verify_distribution(distribution)
    if any(
        dist.metadata.get("Name", "").casefold().replace("_", "-") == "diskcache"
        for dist in metadata.distributions()
    ):
        raise RuntimeError("Unsafe diskcache distribution is installed in release runtime")
    if receipt.get("native_binaries_changed") is not False:
        raise RuntimeError("Native libraries were changed during memory-only packaging")


def main() -> int:
    try:
        verify_release_native()
    except (ValueError, OSError, RuntimeError, metadata.PackageNotFoundError) as exc:
        print(f"Native release security gate FAILED: {exc}")
        return 1
    print(f"Native release security gate PASSED: {VERSION}; diskcache absent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
