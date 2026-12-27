#!/usr/bin/env python3
"""Reproducible static extraction for iPhone13,3 (A14/H13) on iOS 27.0.1 (24A446).

What is automated:
  1. partial-zip download of BuildManifest.plist and kernelcache.release.iphone13
     from the combined iPhone13,2,iPhone13,3 IPSW (no multi-GB IPSW download);
  2. BuildManifest identity/digest check for iPhone13,3 (D53pAP);
  3. IM4P krnl + LZFSE bvx2 decode to the raw Mach-O fileset;
  4. OffsetFinder2 profile-row derivation with the native H13 carriers;
  5. optional rcfinder first-pass RemoteCall draft from a supplied reference.

The A14 fields that rcfinder cannot classify by type (allproc, task guard,
task slide, thread links, PAC keys) are checked by
tests/terminus-profiles/test_iphone13_3_24a446.py against the committed table;
their derivation evidence is in tools/terminus/device_profiles/iphone13,3-24a446.json.

Dependencies: remotezip, pyimg4, lzfse (only for a fresh download/decode), capstone.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import pathlib
import plistlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OFFSET_DIR = ROOT / "tools/terminus/offsetfinder2"
TEMPLATES = ROOT / "Cyanide/terminus/resources"
DEFAULT_URL = (
    "https://updates.cdn-apple.com/2026FallFCS/"
    "8cd410bb-bddb-4483-8638-ac75d2c5e944/"
    "iPhone13,2,iPhone13,3_27.0.1_24A446_Restore.ipsw"
)
EXPECTED_MEMBER = "kernelcache.release.iphone13"
EXPECTED_RAW_SHA256 = "76e0da7892f11a1ff7265cf217306c1211434682a2f398f6bfd7a042d7611fd4"
EXPECTED_RAW_SIZE = 66535424
EXPECTED_MACHINE = "iPhone13,3"


def sha(data: bytes, name: str) -> str:
    return hashlib.new(name, data).hexdigest()


def fetch_remote(url: str, cache: pathlib.Path):
    names = ("BuildManifest.plist", EXPECTED_MEMBER)
    cache.mkdir(parents=True, exist_ok=True)
    paths = {name: cache / name for name in names}
    missing = [name for name in names if not paths[name].is_file()]
    if missing:
        from remotezip import RemoteZip
        print(f"[fetch] {len(missing)} member(s) from IPSW via HTTP range requests", file=sys.stderr)
        with RemoteZip(url, support_suffix_range=True) as archive:
            for name in missing:
                data = archive.read(name)
                paths[name].write_bytes(data)
                print(f"[fetch] {name}: {len(data)} bytes", file=sys.stderr)
    return paths["BuildManifest.plist"], paths[EXPECTED_MEMBER]


def verify_manifest(manifest_path: pathlib.Path, member: bytes) -> dict:
    manifest = plistlib.loads(manifest_path.read_bytes())
    if manifest.get("ProductBuildVersion") != "24A446" or manifest.get("ProductVersion") != "27.0.1":
        raise SystemExit("BuildManifest is not iOS 27.0.1 (24A446)")
    identities = [
        item for item in manifest.get("BuildIdentities", [])
        if item.get("Ap,ProductType") == EXPECTED_MACHINE
    ]
    if not identities:
        raise SystemExit(f"BuildManifest has no {EXPECTED_MACHINE} identity")
    classes = sorted({item.get("Info", {}).get("DeviceClass") for item in identities})
    if classes != ["d53pap"]:
        raise SystemExit(f"unexpected iPhone13,3 DeviceClass: {classes}")
    cache_entries = [item.get("Manifest", {}).get("KernelCache", {}) for item in identities]
    members = {entry.get("Info", {}).get("Path") for entry in cache_entries}
    if members != {EXPECTED_MEMBER}:
        raise SystemExit(f"unexpected manifest KernelCache paths: {sorted(members)}")
    digests = {entry.get("Digest") for entry in cache_entries}
    if len(digests) != 1:
        raise SystemExit("iPhone13,3 identities disagree on KernelCache digest")
    digest = next(iter(digests))
    if hashlib.sha384(member).digest() != digest:
        raise SystemExit("kernelcache member SHA-384 does not equal manifest KernelCache Digest")
    return {
        "product_version": manifest["ProductVersion"],
        "product_build": manifest["ProductBuildVersion"],
        "product_type": EXPECTED_MACHINE,
        "device_class": classes[0],
        "kernelcache_member": EXPECTED_MEMBER,
        "manifest_kernel_digest_sha384": digest.hex(),
        "manifest_digest_matches_member": True,
    }


def decode_member(member: bytes, raw_out: pathlib.Path) -> bytes:
    from pyimg4 import IM4P
    import lzfse
    image = IM4P(member)
    if str(image.fourcc).lower() != "krnl":
        raise SystemExit(f"IM4P fourcc is {image.fourcc!r}, expected krnl")
    compressed = image.payload.output()[0]
    if not compressed.startswith(b"bvx2"):
        raise SystemExit("IM4P payload is not an LZFSE bvx2 stream")
    raw = lzfse.decompress(compressed)
    if len(raw) != EXPECTED_RAW_SIZE or sha(raw, "sha256") != EXPECTED_RAW_SHA256:
        raise SystemExit("decoded kernelcache does not match the expected iPhone13,3/24A446 fileset")
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    raw_out.write_bytes(raw)
    return raw


def run_offsetfinder(raw: pathlib.Path, out_dir: pathlib.Path, machine: str):
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, str(OFFSET_DIR / "terminus_profile.py"),
        "--kernelcache", str(raw), "--machine", machine, "--build", "24A446",
        "--templates", str(TEMPLATES),
        "--soc", "4", "--read-sink", "237,238", "--write-sink", "93,94",
        "--read-post-object-link-offset", "0x2710", "--capabilities", "0xbff",
        "--read-template", "read_h13_template", "--zero-template", "zero_h13_template",
    ]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(OFFSET_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    header = out_dir / "iphone13_3-24A446.offsetfinder2.h"
    log = out_dir / "iphone13_3-24A446.offsetfinder2.log"
    header.write_bytes(proc.stdout)
    log.write_bytes(proc.stderr)
    if proc.returncode:
        sys.stderr.buffer.write(proc.stderr)
        raise SystemExit(f"OffsetFinder2 failed with exit code {proc.returncode}")
    row = proc.stdout.decode("utf-8", "replace")
    required = (
        '.identifier = "iphone13,3-24A446"', ".staticKernelBase = 0xfffffff00700c000ULL",
        ".imageSize = 0x3eb4000ULL", ".hwxCPUSubtype = 4",
        '.readTemplate = "read_h13_template"', '.zeroTemplate = "zero_h13_template"',
        ".zeroMapCount = 2", ".readSinkLowPlane = 237", ".readSinkHighPlane = 238",
    )
    missing = [needle for needle in required if needle not in row]
    if missing:
        raise SystemExit("OffsetFinder2 row missing expected fields: " + ", ".join(missing))
    return header, log, row


def run_rcfinder(raw: pathlib.Path, ref: pathlib.Path, ref_target: str, out_dir: pathlib.Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    rcfinder = ROOT / "tools/terminus/rcfinder/rcfinder.py"
    cmd = [sys.executable, str(rcfinder), "--ref", str(ref), "--ref-target", ref_target, str(raw)]
    print("[rcfinder] first-pass RemoteCall draft may take several minutes", file=sys.stderr)
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    draft = out_dir / "iphone13_3-24A446.rcfinder.draft.txt"
    draft.write_bytes(proc.stdout)
    (out_dir / "iphone13_3-24A446.rcfinder.log").write_bytes(proc.stderr)
    if proc.returncode and not proc.stdout:
        sys.stderr.buffer.write(proc.stderr)
        raise SystemExit(f"rcfinder failed with exit code {proc.returncode}")
    return draft


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ipsw-url", default=DEFAULT_URL)
    ap.add_argument("--cache-dir", type=pathlib.Path, default=ROOT / "build/iphone13_3-24A446")
    ap.add_argument("--out-dir", type=pathlib.Path, default=ROOT / "build/iphone13_3-24A446/derived")
    ap.add_argument("--kernelcache", type=pathlib.Path,
                    help="already-decoded raw fileset kernelcache; skips manifest/member checks")
    ap.add_argument("--ref-kernelcache", type=pathlib.Path,
                    help="optional reference raw kernelcache for an rcfinder draft")
    ap.add_argument("--ref-target", default="24A446H18Phone14",
                    help="rcfinder reference target suffix (default closest 24A446 A15 row)")
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "machine": EXPECTED_MACHINE, "board": "D53pAP", "build": "24A446",
        "output_dir": str(args.out_dir.resolve()),
    }
    if args.kernelcache:
        raw = args.kernelcache
        raw_bytes = raw.read_bytes()
        if len(raw_bytes) != EXPECTED_RAW_SIZE or sha(raw_bytes, "sha256") != EXPECTED_RAW_SHA256:
            raise SystemExit("supplied --kernelcache does not match iPhone13,3/24A446 raw fileset")
        report["kernelcache_source"] = "supplied raw fileset"
    else:
        manifest_path, member_path = fetch_remote(args.ipsw_url, args.cache_dir)
        member = member_path.read_bytes()
        report.update(verify_manifest(manifest_path, member))
        report["kernelcache_member_size"] = len(member)
        report["kernelcache_member_sha256"] = sha(member, "sha256")
        report["kernelcache_member_sha384"] = sha(member, "sha384")
        raw = args.out_dir / "iphone13_3-24A446.kernelcache.raw"
        decode_member(member, raw)
        report["kernelcache_source"] = args.ipsw_url
    report["kernelcache_raw"] = str(raw.resolve())
    report["kernelcache_raw_sha256"] = EXPECTED_RAW_SHA256
    report["kernelcache_raw_size"] = EXPECTED_RAW_SIZE
    print(f"[verify] raw kernelcache {EXPECTED_RAW_SIZE} bytes sha256={EXPECTED_RAW_SHA256}", file=sys.stderr)
    header, log, row = run_offsetfinder(raw, args.out_dir, "iPhone13,3")
    report["offsetfinder2_header"] = str(header.resolve())
    report["offsetfinder2_log"] = str(log.resolve())
    report["offsetfinder2_route"] = {
        "hwx_cpu_subtype": 4, "architecture": "h13", "clone_mlir_token": "h13g",
        "read_template": "read_h13_template", "zero_template": "zero_h13_template",
        "capabilities": "0xbff",
    }
    print(f"[derive] OffsetFinder2 row: {header}", file=sys.stderr)
    if args.ref_kernelcache:
        draft = run_rcfinder(raw, args.ref_kernelcache, args.ref_target, args.out_dir)
        report["rcfinder_reference"] = str(args.ref_kernelcache.resolve())
        report["rcfinder_ref_target"] = args.ref_target
        report["rcfinder_draft"] = str(draft.resolve())
    report["static_contract_test"] = "python3 tests/terminus-profiles/test_iphone13_3_24a446.py"
    report_path = args.out_dir / "extraction-report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"[done] report: {report_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
