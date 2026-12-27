# Terminus validation

The Terminus backend in Cyanide is gated by exact machine/build rows in
`Cyanide/kexploit/terminus_backend.m`. It currently admits:

| Device | iOS | Build | Status |
| --- | --- | --- | --- |
| iPhone 11 / 11 Pro / SE (2nd gen) | 27.2.1 | `24B156` | iPhone 11 Pro: Terminus KRW, kernel-header read, bulk session, and fast SpringBoard lookup validated. RemoteCall init is being ported to the Terminus H12 max/exact carriers; the latest build is awaiting a clean on-device run. `iPhone12,1` / `iPhone12,8` use the same A13 offsets and have allproc anchors, but have not been run in Cyanide. |
| iPhone 17 Pro Max (`iPhone18,2`) | 27.0.1 | `24A446` | Candidate, not yet runtime-validated in Cyanide |
| iPhone 12 (`iPhone13,2`) / 12 Pro (`iPhone13,3`) | 27.0.1 | `24A446` | H13 KRW and carriers validated on a physical iPhone 12; exact combined-IPSW iPhone13,3 row derived. A14/H13 RemoteCall table statically ported and both rows admitted; RemoteCall/SpringBoard/tweaks are hardware-validation candidates. |

## Build

```sh
cd Cyanide
CONFIG=Release ARCHS=arm64e ./build.sh
```

The IPA is written to `build/Cyanide-<version>.ipa`.

## iPhone 11 Pro (27.2.1, `24B156`)

1. Install the IPA and open Cyanide. The first run needs network access: the
   Terminus KASLR resolver downloads the exact `24B156` kernelcache from the
   Apple firmware CDN. Later runs reuse the cached image and slide.
2. Tap **Run** and watch the log. A successful startup includes:
   - `[TERMINUS] starting profile=iphone12,3-24B156`
   - `[TERMINUS] ... KASLR ...`
   - `[TERMINUS] KRW_API INIT ready slide=... base=...`
   - `[TERMINUS] KRW_API bulk_session_begin PASS`
   - `[TERMINUS] kernel header probe com.apple.kernel ... magic=0x100000cfeedfacf`
   - `[+] Terminus kernel_base:  ...`
   The `iPhone12,3` target is an ANE per-operation profile, not a socket-carrier
   target. Cyanide opens Terminus's acknowledged bulk `host_statistics64`
   session for reads. Do not expect a `SOCKET_CARRIER` line.
3. The first process lookup used to walk allproc and exceed the 12-second
   RemoteCall init watchdog. The iPhone12,3 profile now resolves SpringBoard
   from `kernproc` (`0xfffffff007c82d90` + slide): `kernproc->le_prev` is
   launchd, and SpringBoard is normally one hop away. The boot anchor found
   `kernproc=0xffffffe20e21a410`, `tail=launchd`, then SpringBoard
   `proc=0xffffffe20e902c30 pid=37` in about 0.5 s.
4. Our own proc still uses the allproc head (`0xfffffff00ad68200` + slide).
   `task_self()` now lazily calls the Terminus `proc_self()` path; without
   that, RemoteCall failed with `invalid self task task=0`.
5. The `proc_find` PID hash descriptor for `24B156` is
   `0xfffffff00ada7058`; the bucket link is `proc+0xa0` and the pid sits at
   `link-0x40`. The separate table at `0xfffffff00ada7068` is a `struct pid`
   hash, not the `proc` hash; do not substitute it for `proc_find`.

## RemoteCall on A13/H12

The RemoteCall init is now past the proc lookup and self-task check. The
remaining work is carrier-specific:

- The H12 max carrier needs both 32-bit lanes of the target qword nonzero. A
  32-bit exact store for the JOP bit at `thread+0x100` is rejected, leaving the
  target unchanged and tripping the 12 s init watchdog.
- The target's `TH_IN_MACH_EXCEPTION` bit at `thread+0xc8` must be cleared with
  `krw_kwrite64_exact(...,0)` and restored with
  `krw_kmax64(...,(1ULL<<32)|options)`, matching the Terminus demo.
- The TRO-dance helper's options, mutex and saved TRO slot must use the max /
  exact / write-buffer carriers rather than raw 16/32-bit writes.

The latest build ports those writes from the Terminus demo into
`Thread.m`, `kutils.m` and `RemoteCall.m`. The next clean on-device run should
retry the `-TerminusSelfTest YES -TerminusRemoteCallSelfTest YES` probe.

## Bulk-session lease (important)

`Documents/bulk_session.open` is written before `krw_kread_bulk_session_begin`
and removed only after `krw_kread_bulk_session_end` succeeds. A clean SIGTERM
shutdown removes it. If Cyanide is killed while a run or the kernel session is
still active, the marker remains and the next launch refuses to initialize
Terminus until the device is rebooted. This guard is deliberate: a stale bulk
host_statistics64 session left by a killed run caused the next `krw_init` to
panic during exact-scratch setup.

## Recommended first SpringBoard test

Use **SBCustomizer** (Settings → Home Screen → SBCustomizer):

- Set **Home columns** to `5` for a five-column Home Screen. Set **Dock icons**
  to `5` (4–7) for a five-icon Dock.
- SBCustomizer is RemoteCall-only and verifies each setter, so a renamed iOS 27
  SpringBoard class or selector fails in the log instead of writing blindly.
- StatBar, NSBar, NiceBarLite, AxonLite, Themer, Live Wallpaper and GravityLite
  depend more heavily on SpringBoard view classes; test them only after the
  basic RemoteCall arm and SBCustomizer layout change work.

The first arm is now fast (the SpringBoard tail lookup is a few reads), but the
H12 carrier writes still need the clean run above. If Cyanide goes to the
background, the arm is refused by design.

## iPhone 17 Pro Max (27.0.1, `24A446`) — candidate

Use the same steps. The expected profile is `iphone18,2-24A446`. The kernel
addresses, bulk cache slots and H18 carrier geometry were derived from the
exact `24A446` kernelcache and the device's native H18 models; the HWX CPU
subtype is 10. The profile has **not** been run on hardware yet.

If the ANE model admission fails, the log will stop before any kernel write.
The candidate should remain disabled in `terminus_backend.m` until the
on-device read/write/proof and cleanup pass.

## iPhone 12 / 12 Pro (27.0.1, `24A446`) - validated H13 KRW and A14 RemoteCall

The profile is `iphone13,2-24A446`. Its kernel addresses, H13 carriers
(`read_h13_template` / `zero_h13_template`), HWX subtype 4 and kernel I/O
geometry were validated on a physical iPhone 12 with the Terminus H13 fork on
2026-12-27: KASLR PASS, `write64_exact` PASS, KBULK PROBE PASS and KRW_API
PROBE PASS, capabilities `0xbff`. The derivation record is
`device_profiles/iphone13,2-24a446.json`.

For the initial H13 bring-up `terminus_backend_target_supported()` admitted
only `TerminusSelfTest`. The diagnostic was launched with
`-TerminusSelfTest YES` (without `-TerminusRemoteCallSelfTest`) and logs
`[TERMINUS] starting profile=iphone13,2-24A446`, complete `krw_init`, open the
bulk read session, and report `self-test: ... magic=0x100000cfeedfacf PASS`.
The `TerminusPidHashSelfTest` and `TerminusVMDump` launch flags still contain
offset constants for other builds; do not use them on this device.

**Cyanide 2.0.0 self-test, 2026-12-27:** the H13 row was run on the same
physical iPhone 12 through a test build whose only change was defaulting
`TerminusSelfTest` so a sideloaded launch could reach the diagnostic. The run
passed: `profile=iphone13,2-24A446`, KASLR slide `0x34470000`, base
`0xfffffff03b47c000`, `KRW_API INIT ready ... capabilities=0xbff` in 25.8 s,
`write64_exact PASS`, `bulk_session_begin PASS`, and
`self-test: ... magic=0x100000cfeedfacf PASS` in 28.7 s. This validates the
H13 profile, both H13 carriers, the compiler-clone transport, KASLR download
and the KRW diagnostic inside Cyanide. It does not validate Cyanide's normal
process-viewer, RemoteCall or tweak paths: after the diagnostic returns they
still reported `KSAFE kernel proc not found` / `SpringBoard proc=0` at that
time because the A14 RemoteCall table had not yet been derived.

### iPhone13,3 / A14 RemoteCall port (runtime-validated 2026-12-27)

The exact `iPhone13,2,iPhone13,3_27.0.1_24A446_Restore.ipsw` was inspected via
HTTP range requests. Its `BuildManifest.plist` has an `iPhone13,3` / `D53pAP`
identity whose `KernelCache` path is `kernelcache.release.iphone13`; the
member's SHA-384 equals the manifest `Digest`. Decoding the IM4P `krnl`
payload (LZFSE `bvx2`) yields a 66,535,424-byte fileset whose SHA-256 is
`76e0da7892f11a1ff7265cf217306c1211434682a2f398f6bfd7a042d7611fd4` — the same
raw kernelcache as the runtime-validated `iPhone13,2` H13 KRW row. The
evidence is recorded in `device_profiles/iphone13,3-24a446.json`.

`OffsetFinder2` on that kernel derives `staticKernelBase=0xfffffff00700c000`,
`imageSize=0x3eb4000`, `textExecBase=0xfffffff00a158000`, the host-statistics
and bulk slots, `scratchBase=0xfffffff00ad79000`, H13 subtype 4, read planes
237/238, write planes 93/94 and post-object link `0x2710`. The native
`read_h13_template.hwx` / `zero_h13_template.hwx` hashes equal the H13
carriers validated on iPhone13,2. `transport.m` already routes both
`iPhone13,2` and `iPhone13,3` on `24A446` through the h13/h13g compiler-clone
load path from Cyanide PR #18.

`offsets_24a94425.h` now contains
`KRWDuoRemoteCallTarget24A446H13Phone13_3`, selected for both H13 phones on
`24A446`. The table was derived against the exact raw kernelcache; where the
first `rcfinder` pass (ported from A15 `iPhone14,2`) repeated an untyped A15
offset, the A14 instruction was checked directly:

| Field | A14 value | Evidence |
| --- | --- | --- |
| `allproc` | `0xfffffff00ad34580` | 11 code xrefs; `proc_iterate` loads this head at `0xfffffff00a6c4500` and walks its link list |
| `pid_hash_descriptor` | `0xfffffff00ad73288` | `proc_find` ADRP+LDR at `0xfffffff00a67f8c0`; p_pid mixer and `proc_pid_hash_link=0xa0` follow |
| `platform_task_policy` | `0` | unresolved; optional policy bypass skipped as on the validated A15 row |
| `proc_task` | `0` + runtime derivation | `proc_ro=0x18`; `RCDeriveProcTaskOffset` resolves `proc_ro->pr_task` |
| `task_itk_space` | `0x310` | loads feed `ipc_space+0x48` table accesses at five code sites |
| `task_exc_guard` | `0x5f4` | `thread_create` tests task+`0x5f4` with mask `0x9` before using task->map; also updated in task init/port paths |
| `task_shared_region_slide` | `0x624` | `task_init` writes `-1` there; shared-region code stores the slide there and pairs it with task+`0x628` |
| `thread_task_threads` | `0x3f8` | `thread_create` links thread+`0x3f8`/`+0x400` into task+`0x50`/`+0x58`; `+0x3f8` is next |
| `thread_t_tro` | `0x408` | typed current-thread loads; `machine_switch_context` and `thread_create` agree |
| `thread_control_port` | `0x440` | PAC discriminator `0x3b2` authenticates thread+`0x440`; stored by `thread_create` |
| `thread_machine_user_state` / `cpu_data` | `0x110` / `0x1b0` | PAC state chain and `machine_switch_context` |
| `thread_rop_pid` / `thread_jop_pid` | `0x1c8` / `0x1d0` | `machine_thread_create` writes the initialized JOP key at `+0x1d0`, eight bytes below the A15 location; ROP is `+0x1c8` |
| `thread_mutex_lck_mtx_data` / `ctid` | `0x430` / `0x4e0` | typed current-thread sites; `thread_create` clears mutex and loads/stores ctid there |
| `thread_mach_exc_*` | `0x3a8, 0x3ac, 0x3b0, 0x3b8` | guard path stores `w25,w24,x23,x22` at those offsets (A15 locations minus 8) |
| `thread_ipc_active` / `ast` | `0x423` / `0x424` | `thread_create` bit update and guard-path `ldset` |
| `thread_size` / zone element | `0x588` / `0x788` | `threads` zone init receives `0x788`; struct size inferred as zone size minus 0x200; informational fields only |

The complete 60-field override table and remaining candidate notes are in
`device_profiles/iphone13,3-24a446.json` and guarded by
`tests/terminus-profiles/test_iphone13_3_24a446.py`. `RCIsOldKernelVALayout`
includes the new target, so pointer canonicalization uses mask
`0x7fffffffff` / sign `0x4000000000`; `kutils_decode_kernel_ptr` recognizes
both H13 profile prefixes. Both `iPhone13,2` and `iPhone13,3` are now admitted
without `TerminusSelfTest`.

**On-device validation, iPhone13,3 / 24A446, 2026-12-27 21:56:14 UTC:** the
Cyanide 2.0.1 offset probe reported `terminus target supported: YES`, profile
`iphone13,3-24A446`, subtype 4, capabilities `0xbff`, static kernel base
`0xfffffff00700c000`, and RemoteCall target present. H13 K/R/W bring-up
reported `terminus_backend_start rc=0 ready=YES`, slide `0x34af8000`, kernel
base `0xfffffff03bb04000`, capabilities `0xbff`. The standalone
`krw_run_probe` / `krw_run_bulk_probe` lines returned `-5: bulk probe requires
no pre-existing session` because the backend session was already open; those
two subprobes are not claimed as PASS. The backend K/R/W session itself
succeeded and carried the RemoteCall below.

The RemoteCall probed both target processes through the static
`pid_hash_descriptor`: self PID `37778` resolved to proc `0xffffffdfca317a00`,
and PID `37` resolved to SpringBoard proc `0xffffffdfc3338200`. It derived
`proc_task_offset=0x768` at runtime and identified `thread_ro_task=0x28`.
The effective static table values used were `allproc=0xfffffff00ad34580`,
`pid_hash=0xfffffff00ad73288`, `proc_pid=0x60`, `proc_name=0x55c`,
`task_itk_space=0x310`, `task_threads=0x50`, `thread_t_tro=0x408`,
`thread_task_threads=0x3f8`, `thread_control_port=0x440`, `thread_ast=0x424`,
and `thread_size=0x588`. The informational backend `allproc` / `kernproc`
fields printed `0x0`; the effective RemoteCall table and PID-hash path used
the correct static values.

The probe result is **PASS**:

```
RC DUO RESULT function=getpid value=29430 expected=29430
RC DUO PASS function=general-session pid=29430 thread=0xffffffddf6b030f0 restore=state,fields,task-guard handler=retained replaceable_same_boot=1
RC DUO RESTORE fields=exact state=no-ptrauth-first-exception handler=retained
RC DUO RESTORE verified=1 repeat_exception=0
RC DUO CLEANUP target_handler_retained=1 reason=threads-ro-rotated reboot_required=1 pid=29430
```

The raw report is `device_profiles/iphone13,3-24a446-ondevice-offset-report.txt`.
This validates the statically corrected A14/H13 RemoteCall table for the
general-session path into SpringBoard on the exact iPhone13,3 / 24A446 build,
including 39-bit pointer canonicalization, PID-hash lookup, runtime `proc_task`
resolution and exact field restore. Cleanup retained the target handler and
reported `reboot_required=1` (`threads-ro-rotated`), so repeated use in the
same boot is not claimed. SpringBoard overlay, memory-tweak application and
other Cyanide offsets beyond this probe still need separate hardware tests;
`task_map_access_flags=0x6c8` remains diagnostic-only and `proc_sigmask=0x548`
retains its typed-majority confidence note.

To reproduce the static extraction from Windows/Linux (range requests, no
full IPSW download):

```sh
python3 tools/terminus/extract_iphone13_3_24a446.py --cache-dir build/iphone13_3
python3 tests/terminus-profiles/test_iphone13_3_24a446.py
```

The script verifies the iPhone13,3 / D53pAP manifest identity, checks the
member against the manifest's SHA-384 digest, decodes `krnl` + LZFSE and runs
the vendored OffsetFinder2 with H13 flags to emit the C row and log. Supplying
`--ref-kernelcache` additionally runs `tools/terminus/rcfinder` for a
first-pass RemoteCall draft; the manually verified A14 corrections are the
ones compiled in `offsets_24a94425.h` and asserted by the static test.

## What is not yet ported

- Terminus persistence across app launches. Cyanide re-exploits on every
  launch on iOS 27; the old launchd-anchored socket recovery is disabled.
- Cyanide offsets outside the RemoteCall/primitive set. Tweak-specific
  structures still inherit nearby iOS 26 values where no iOS 27 measurement is
  available, so individual tweaks need validation separately.
- The other Terminus profiles (`iPad16,1`, `iPhone19,2`, `iPhone19,4`) are not
  admitted by Cyanide until their Cyanide offsets are ported.

## Community Terminus PR profiles (ported 2026-12-27, untested in Cyanide)

Ported from Revealer-team/Terminus pull requests. Each was runtime-validated
by its PR author on the physical device (except where noted); none has been
run with Cyanide. Offsets were trusted from the PR, not re-derived from the
kernelcache here. Treat every row as a candidate until a tester posts a clean
Terminus Offset Probe.

| Device | iOS | Build | RemoteCall | Source | Upstream evidence |
| --- | --- | --- | --- | --- | --- |
| iPhone 15 Pro (`iPhone16,1`) | 27.0.1 | `24A446` | yes (shares the `iPhone16,2` block and kernelcache) | PR #33 | KRW proof + animated SpringBoard overlay, `getpid=37`, exact restore |
| iPhone 17 (`iPhone18,3`) | 27.0.1 | `24A446` | yes (shares the `iPhone18,2` block and kernelcache) | Cyanide PR #16 | KRW probe passed on the phone (`capabilities=0xbff`); no SpringBoard run reported |
| iPhone 17 (`iPhone18,3`) | 27.2.1 | `24B156` | yes (own block) | PR #34 | KRW proof + SpringBoard overlay on two boots |
| iPhone Air (`iPhone18,4`) | 27.2.1 | `24B156` | yes (own block) | PR #38, Fluidity PR #4 | KRW proof and SpringBoard animation changes in Fluidity on the phone |
| iPhone 14 Pro (`iPhone15,2`) | 27.2 | `24B119` | no | PR #37 | KRW proof on device (`capabilities=0xbff`) |
| iPhone 14 Pro (`iPhone15,2`) | 27.2.1 | `24B156` | no | PR #37 | offsets-verified, on-device validation pending |
| iPhone 16 Pro Max (`iPhone17,2`) | 27.0.1 | `24A446` | yes (shares the `iPhone17,1` profile, block and kernelcache) | Cyanide PR #10 | none on this phone; the PR author reports a SpringBoard session and a tweak on `iPhone17,1` |
| iPhone 16 Pro Max (`iPhone17,2`) | 27.2.1 | `24B156` | no | C4rl0sG fork | none — no device logs or evidence in the fork |

Notes:

- `iPhone16,1` reuses the kernel-R/W profile, RemoteCall block and completed
  model-load acceptance of `iPhone16,2` / 24A446 (identical kernelcache,
  sha256 `71d3232a…feea6f243`). Its only device-specific change is a larger
  KASLR squeeze headroom (1536 MiB), because the 15 Pro jetsams earlier than
  the Pro Max during the disclosure fill.
- `iPhone18,4` takes its RemoteCall block from RomashkaTea/Fluidity PR #4.
  `rcfinder`, ported from `iPhone18,3` / 24B156 on Apple's exact kernelcache
  (sha256 `d2847124…c359270`), gives the same globals and thread fields.
- Both `iPhone15,2` rows carry a kernel-R/W profile but **no RemoteCall offset
  table**, so SpringBoard tweaks cannot inject yet; kernel read/write and the
  offset probe run. RemoteCall offsets for these still have to be derived (see
  `tools/terminus/rcfinder`).
- `iPhone15,2` is A16 (HWX subtype 6) and reuses the existing subtype-6
  carriers shared with `iPhone15,3`; no new templates were added.
- `iPhone17,2` / 24A446 uses the `iPhone17,1` / 24A446 values throughout: both
  of Apple's kernelcaches have sha256 `fa07057b…876e5f95`. The fork's row for
  this build used a one-map zero and direct exact writes, which do not fit this
  ANE driver.
- `iPhone17,2` / 24B156 (16 Pro Max) came from the external
  `C4rl0sG/Cyanide-terminus-16-pro-max` fork, **not** an upstream Terminus
  PR, and the fork carries no test logs or evidence record — treat it as the
  least trusted row here. A18 Pro, HWX subtype 9; `read_s9_template.hwx` is
  byte-identical to ours and `zero_s9_template.hwx` is a new carrier whose
  sha256 matches the profile. No RemoteCall offsets were ported.
