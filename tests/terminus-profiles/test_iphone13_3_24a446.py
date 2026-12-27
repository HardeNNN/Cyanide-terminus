#!/usr/bin/env python3
"""Static contract test for the iPhone13,3 / 24A446 A14/H13 integration."""
import json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
CYANIDE = ROOT / "Cyanide"
bad = []
def check(ok, label, detail=""):
    print("ok  " if ok else "FAIL", label, detail)
    if not ok: bad.append(label)

profile_path = ROOT / "tools/terminus/device_profiles/iphone13,3-24a446.json"
try:
    profile = json.loads(profile_path.read_text())
except Exception as exc:
    profile = {}
    check(False, "profile JSON parses", str(exc))
else:
    check(True, "profile JSON parses")
check(profile.get("machine") == "iPhone13,3" and profile.get("build") == "24A446", "profile identity")
check(profile.get("kernel_sha256") == "76e0da7892f11a1ff7265cf217306c1211434682a2f398f6bfd7a042d7611fd4", "profile raw kernel SHA-256")
check(profile.get("firmware", {}).get("manifest_kernel_digest_matches_member_sha384") is True, "manifest SHA-384 binding recorded")
check(profile.get("status") == "runtime-validated" and profile.get("runtime_validated") is True, "profile marked runtime-validated")
rv = profile.get("runtime_validation", {})
rc = rv.get("remote_call", {})
check(rv.get("kernel_slide") == "0x34af8000" and rv.get("kernel_base") == "0xfffffff03bb04000", "on-device KASLR slide/base recorded")
check(rv.get("terminus_backend_start", {}).get("ready") is True and rv.get("terminus_backend_start", {}).get("rc") == 0, "H13 backend bring-up recorded ready")
check(rc.get("getpid_got") == 29430 and rc.get("getpid_expected") == 29430 and "RC DUO PASS" in rc.get("result", ""), "on-device RemoteCall getpid PASS recorded")
check(rc.get("runtime_resolved_proc_task_offset") == "0x768" and "verified=1" in rc.get("restore", ""), "runtime proc_task and verified restore recorded")
report = pathlib.Path(__file__).resolve().parents[2] / "tools/terminus/device_profiles/iphone13,3-24a446-ondevice-offset-report.txt"
report_text = report.read_text() if report.is_file() else ""
check("RC DUO PASS function=general-session" in report_text and "RC DUO RESTORE verified=1" in report_text and "terminus_backend_start rc=0 ready=YES" in report_text, "raw on-device report archived and contains PASS evidence")

tp = (CYANIDE / "terminus/sources/krw/target_profile.m").read_text()
blocks = [b for b in re.split(r'(?=\.identifier = ")', tp)[1:] if b.startswith('.identifier = "iphone13,3-24A446"')]
check(len(blocks) == 1, "exactly one iphone13,3-24A446 target row", str(len(blocks)))
if blocks:
    block = blocks[0]
    def get(key):
        m = re.search(rf'\.{key} =\s*(?:"([^"]+)"|([^,\s]+))', block)
        if not m:
            return None
        return (m.group(1) or m.group(2)).removesuffix('ULL')
    expected = {
        "machine": "iPhone13,3", "build": "24A446",
        "staticKernelBase": "0xfffffff00700c000", "imageSize": "0x3eb4000",
        "textExecBase": "0xfffffff00a158000", "traceRingBase": "0xfffffff00ae806f0",
        "traceRingCounter": "0xfffffff00ae986f0", "scratchBase": "0xfffffff00ad79000",
        "hostVMInfo64ControlBase": "0xfffffff00acac0f0", "hostVMInfo64DataBase": "0xfffffff00ad39650",
        "bulkReadControlBase": "0xfffffff00acac1e0", "bulkReadDataBase": "0xfffffff00ad398ec",
        "bulkReadAckControlBase": "0xfffffff00acac118", "bulkReadAckDataBase": "0xfffffff00ad397f0",
        "readPostObjectLinkOffset": "0x2710", "readSinkLowPlane": "237", "readSinkHighPlane": "238",
        "hwxCPUSubtype": "4", "readTemplate": "read_h13_template", "zeroTemplate": "zero_h13_template",
        "readTemplateSize": "65536", "zeroTemplateSize": "81920",
        "writeLowPlane": "93", "writeHighPlane": "94", "exactBindVectorOffset": "0x160",
        "readTemplateSHA256": "729e2cea6e95b2676c1d5c30de811eebe6846a95b49421a5ca2e503ca7009802",
        "zeroTemplateSHA256": "77117e923fa7a12cc00063571814440265be661bd49ae720ea2bc3db335eb16c",
        "zeroMapCount": "2",
    }
    for key, value in expected.items():
        check(get(key) == value, f"target_profile.{key}", f"got={get(key)!r}")
    for cap in ("KRWCapabilityBootKCRead", "KRWCapabilityBootKCWrite", "KRWCapabilityExactRelayRestore",
                "KRWCapabilityTransientZeroWrite", "KRWCapabilityArbitraryMappedRead", "KRWCapabilityArbitraryMappedWrite",
                "KRWCapabilityCrossQwordIO", "KRWCapabilityCrossPageIO", "KRWCapabilityNeighborPreserving",
                "KRWCapabilityPersistentLifecycle"):
        check(cap in block, f"capability {cap}")

hdr = (CYANIDE / "terminus/sources/krw/offsets_24a94425.h").read_text()
TARGET = "KRWDuoRemoteCallTarget24A446H13Phone13_3"
check(TARGET in hdr, "A14 RemoteCall target enum exists")
mapping = re.search(r'else if \(\(KRWDuoSystemValueEquals\("hw.machine", "iPhone13,2"\).*?target = ' + TARGET + r';', hdr, re.S)
check(bool(mapping and "iPhone13,2" in mapping.group(0) and "iPhone13,3" in mapping.group(0) and "24A446" in mapping.group(0)), "target selection maps iPhone13,2/13,3 24A446")
block = re.search(r'if \(target == ' + TARGET + r'\) \{\s*static dispatch_once_t once;.*?offsets = kKRWDuoRemoteCallOffsets24A94425;(.*?)if \(TerminusResolvedProcTaskOffset\)', hdr, re.S)
check(bool(block), "A14 RemoteCall offsets block exists")
actual = {}
if block:
    for m in re.finditer(r'offsets\.(\w+)\s*=\s*(?:UINT64_C\()?(0x[0-9a-fA-F]+|0)', block.group(1)):
        actual[m.group(1)] = int(m.group(2), 0)
expected_offsets = {
 "allproc": 0xfffffff00ad34580, "pid_hash_descriptor": 0xfffffff00ad73288, "platform_task_policy": 0,
 "proc_list_next": 0, "proc_ro": 0x18, "proc_ro_ucred": 0x30, "proc_pid": 0x60, "proc_name": 0x55c,
 "proc_task": 0, "proc_pid_hash_link": 0xa0, "proc_uthlist": 0x90, "proc_sigacts": 0x190,
 "proc_sigmask": 0x548, "proc_sigignore": 0x54c, "proc_sigcatch": 0x550,
 "task_threads": 0x50, "task_map": 0x28, "task_itk_space": 0x310, "task_exc_guard": 0x5f4,
 "task_map_access_flags": 0x6c8, "task_shared_region_slide": 0x624,
 "vm_map_pmap": 0x58, "pmap_tte": 0, "pmap_ttep": 0x8, "pmap_min": 0x10, "pmap_max": 0x18, "pmap_pt_attr": 0x20,
 "thread_task_threads": 0x3f8, "thread_t_tro": 0x408, "thread_options": 0xc8, "thread_machine_flags": 0x100,
 "thread_control_port": 0x440, "thread_machine_user_state": 0x110, "thread_machine_kstackptr": 0x150,
 "thread_machine_cpu_data": 0x1b0, "thread_rop_pid": 0x1c8, "thread_jop_pid": 0x1d0,
 "thread_mutex_lck_mtx_data": 0x430, "thread_ctid": 0x4e0,
 "thread_mach_exc_os_reason": 0x3a8, "thread_mach_exc_type": 0x3ac, "thread_mach_exc_code": 0x3b0, "thread_mach_exc_subcode": 0x3b8,
 "thread_ipc_active": 0x423, "thread_ast": 0x424, "thread_size": 0x588,
 "cpu_active_thread": 0x30, "cpu_pending_ast": 0x4c, "uthread_siglist": 0xf4, "uthread_sigmask": 0xfc,
 "uthread_list": 0x118, "thread_zone_element_size": 0x788,
 "thread_ro_owner": 0, "thread_ro_task": 0x28, "thread_ro_exc_actions": 0x30,
 "arm_kernel_saved_state_sp": 0x60, "ipc_space_table": 0x48, "ipc_entry_object": 0, "ipc_entry_size": 0x18, "ipc_port_kobject": 0x50,
}
for key, value in expected_offsets.items():
    check(actual.get(key) == value, f"RemoteCall.{key}", f"got={actual.get(key)!r} expected={value:#x}")
check(set(actual) == set(expected_offsets), "RemoteCall table overrides every struct field", f"missing={sorted(set(expected_offsets)-set(actual))}")

backend = (CYANIDE / "kexploit/terminus_backend.m").read_text()
admission_start = backend.find('    // iPhone 12 (iPhone13,2) and iPhone 12 Pro')
admission_end = backend.find('    return false;', admission_start)
b = backend[admission_start:admission_end] if admission_start >= 0 and admission_end > admission_start else ''
check(bool(b), "H13 admission block found")
if b:
    code_only = "\n".join(line for line in b.splitlines() if not line.lstrip().startswith("//"))
    check('"iPhone13,2"' in code_only and '"iPhone13,3"' in code_only and '"24A446"' in code_only, "admission includes both H13 phones")
    check("TerminusSelfTest" not in code_only, "admission is not hidden behind TerminusSelfTest")
dm = (CYANIDE / "terminus/sources/krw/duo_milestone.m").read_text()
old = re.search(r'static BOOL RCIsOldKernelVALayout\(void\) \{(.*?)^\}', dm, re.S | re.M)
check(bool(old and TARGET in old.group(1)), "39-bit kernel VA predicate includes A14 target")
derive = re.search(r'static void RCDeriveProcTaskOffset\(uint64_t proc\) \{(.*?)\n\}', dm, re.S)
check(bool(derive and TARGET in derive.group(1)), "runtime proc_task derivation includes A14 target")
ku = (CYANIDE / "kexploit/kutils.m").read_text()
check('strncmp(profile, "iphone13,2-", 11) == 0' in ku and 'strncmp(profile, "iphone13,3-", 11) == 0' in ku, "39-bit kutils pointer canonicalization includes H13 rows")

print("SUMMARY", "PASS" if not bad else f"FAIL ({len(bad)})")
sys.exit(bool(bad))
