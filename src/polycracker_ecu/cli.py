import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from . import __version__

BINARY_RELEASE = "1.1.1"

RELEASE_URL = (
    "https://github.com/parrot-software-bc/polycracker-ecu/"
    f"releases/download/v{BINARY_RELEASE}/polycracker-ecu-v{BINARY_RELEASE}-win64.zip"
)
RELEASE_SHA256 = "3747B6649A9749E6BC7E95076CBFDDE88B7F10509B0C8E1BC23FBF38F8CF3E53"
INSTALL_DIR = Path.home() / ".polycracker-ecu" / f"v{BINARY_RELEASE}"
EXE_NAME = "Polycracker-ECU.exe"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _is_v2_tune_envelope(path: Path) -> bool:
    if path.name.lower().endswith(".poly.json"):
        return True
    if path.suffix.lower() != ".json":
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict):
        return False
    tune_envelope = data.get("tune_envelope")
    return (
        data.get("v") == 2
        or data.get("format_version") == 2
        or (isinstance(tune_envelope, dict) and tune_envelope.get("v") == 2)
    )


def cmd_tune(args: argparse.Namespace) -> int:
    exe_path = INSTALL_DIR / EXE_NAME
    if not exe_path.exists():
        print("Polycracker ECU is not installed yet. Run: polycracker-ecu install", file=sys.stderr)
        return 1

    if args.file:
        src = Path(args.file).expanduser().resolve()
        if not src.exists():
            print(f"Tune file not found: {src}", file=sys.stderr)
            return 1
        if _is_v2_tune_envelope(src):
            proc = subprocess.run([str(exe_path), "load", str(src)], cwd=str(INSTALL_DIR))
            return proc.returncode
        tune_dest = INSTALL_DIR / "tune.jwt"
        shutil.copy2(src, tune_dest)
        print(f"Flashed custom tune -> {tune_dest}")
        return 0

    print(
        "The free 30-day Stage 2 Track Spec trial is provisioned automatically "
        "the first time you run: polycracker-ecu run"
    )
    print(
        "Paid tunes: sign in on the ECU dashboard and use Polycracker-ECU.exe sync, "
        "or flash a map with: polycracker-ecu tune --file <path>"
    )
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    if platform.system() != "Windows":
        print(f"Polycracker ECU v{BINARY_RELEASE} binaries are currently Windows x64 only.", file=sys.stderr)
        return 1

    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = INSTALL_DIR / f"polycracker-ecu-v{BINARY_RELEASE}-win64.zip"

    print(f"Downloading Polycracker ECU v{BINARY_RELEASE}...")
    try:
        urllib.request.urlretrieve(RELEASE_URL, zip_path)
    except Exception as e:
        print(f"Download failed: {e}", file=sys.stderr)
        return 1

    actual_hash = _sha256_file(zip_path)
    if actual_hash != RELEASE_SHA256:
        zip_path.unlink(missing_ok=True)
        print("SHA-256 verification failed!", file=sys.stderr)
        print(f"  Expected: {RELEASE_SHA256}", file=sys.stderr)
        print(f"  Actual:   {actual_hash}", file=sys.stderr)
        return 1

    print("SHA-256 verified. Extracting...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(INSTALL_DIR)
    zip_path.unlink(missing_ok=True)

    print(f"Installed Polycracker ECU v{BINARY_RELEASE} -> {INSTALL_DIR / EXE_NAME}")
    print(
        "Run 'polycracker-ecu run' to start and automatically activate your "
        "free 30-day Stage 2 Track Spec trial."
    )
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    exe_path = INSTALL_DIR / EXE_NAME
    if not exe_path.exists():
        print("Polycracker ECU is not installed. Run: polycracker-ecu install", file=sys.stderr)
        return 1

    proc = subprocess.run([str(exe_path), *args.ecu_args], cwd=str(INSTALL_DIR))
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="polycracker-ecu",
        description="Local CLI wrapper and installer for Polycracker ECU.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_install = sub.add_parser(
        "install",
        help=f"Download, verify, and install Polycracker ECU v{BINARY_RELEASE}.",
    )
    p_install.add_argument(
        "--no-trial",
        action="store_true",
        help="Ignored (kept for compatibility). Trial activates on 'polycracker-ecu run'.",
    )
    p_install.set_defaults(func=cmd_install)

    p_tune = sub.add_parser("tune", help="Flash a tune file or show trial/sync instructions.")
    p_tune.add_argument("--file", help="Path to tune.jwt, .poly.json, or a v2 JSON envelope from the Tuning House.")
    p_tune.set_defaults(func=cmd_tune)

    p_run = sub.add_parser("run", help="Start Polycracker-ECU.exe locally (forwards stdio and arguments).")
    p_run.add_argument("ecu_args", nargs=argparse.REMAINDER, help="Arguments forwarded to Polycracker-ECU.exe.")
    p_run.set_defaults(func=cmd_run)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())