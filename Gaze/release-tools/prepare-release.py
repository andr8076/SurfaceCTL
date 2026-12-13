from pathlib import Path
import hashlib, subprocess, shutil, re
stage=Path(__file__).resolve().parent
base=stage.parent
old=base/"thread-adaptation"
source=base/"source"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
tests=(stage/"tests.log").read_text()
for name in ("eight_thread_trial_then_fresh_four_thread_baseline",
             "thread_preference_requires_completion_and_tail_evidence",
             "incomplete_observation_does_not_strand_trial",
             "full_unsuccessful_window_falls_back_but_can_retry",
             "workload_ranges_never_drop_high_load_observations",
             "all_workload_slot_stores_are_distinct_and_legacy_is_preserved",
             "busy_start_requires_baseline_and_unknown_never_explores"):
    assert name+" ... ok" in tests,name
assert re.search(r'test result: ok\. \d+ passed; 0 failed;',tests)
assert 'test result: FAILED' not in tests
assert 'Finished' in (stage/"build.log").read_text()
assert not re.search(r'not found|undefined symbol',(stage/"linkage.log").read_text())
prior=sha(old/"gazed")
new=sha(stage/"gazed")
assert sha(Path("/usr/bin/gazed"))==prior and prior!=new
guard=(old/"gaze-ui-update-guard").read_text()
assert guard.count(prior)==2
(stage/"gaze-ui-update-guard").write_text(guard.replace(prior,new))
(stage/"gaze-ui-update-guard").chmod(0o755)
patch=subprocess.check_output(["git","diff","--binary"],cwd=source)
for name in ["crates/gazed/src/users/adaptive.rs","crates/gazed/src/users/approved_memory_prototype.rs","crates/gazed/src/daemon/scheduling.rs","crates/gazed/src/daemon/latency.rs","crates/gaze-vision/examples/surface-inference-bench.rs","crates/gaze-vision/examples/surface-scheduler-bench.rs","crates/gaze-vision/examples/surface-tuning-bench.rs"]:
    result=subprocess.run(["git","diff","--no-index","--binary","/dev/null",name],cwd=source,stdout=subprocess.PIPE)
    assert result.returncode==1
    patch+=result.stdout
(stage/"gaze-0.6.1-surfacectl.patch").write_bytes(patch)
for f in ("adaptive-report","adaptive-enrollment"):shutil.copy2(old/f,stage/f)
installer=(old/"install.sh").read_text()
older=re.search(r'^old=([a-f0-9]{64})$',installer,re.M).group(1)
installer=installer.replace("old="+older,"old="+prior)
old_guard=re.search(r'\[\[ \$\(sha256sum "\$guard" \| cut -d\' \' -f1\) == ([a-f0-9]{64}) \]\]',installer)
assert old_guard
installer=installer.replace(old_guard.group(1),sha(old/"gaze-ui-update-guard"))
def edit(old,new):
    global installer
    assert installer.count(old)==1, old
    installer=installer.replace(old,new)
edit("thread-adaptation-preinstall","workload-adaptation-preinstall")
edit('[[ ! -e "$threads" && ! -L "$threads" && ! -e "$pending" && ! -L "$pending" ]]',
     '[[ -f "$threads" && ! -L "$threads" && $(stat -c \'%u:%a\' "$threads") == "0:644" && $(cat "$threads") == enabled ]]\n[[ ! -e "$pending" && ! -L "$pending" ]]')
edit('    rm -f "$threads" "$pending"', '    rm -f "$pending"')
edit('# Enable the bounded native thread experiment.\nprintf "enabled\\n" > "$backup/thread-marker"\nreplace "$backup/thread-marker" "$threads" 644',
     '# Keep all existing opt-in markers and performance histories unchanged.')
edit('echo "Adaptive native CPU startup profiles installed."',
     'echo "Workload-aware adaptive thread observations installed."')
edit('echo "Eligible lock-screen unlocks will record separate thread and slot performance histories."',
     'echo "Eligible observations are grouped by workload and slots; exclusions are explicitly logged."')
(stage/"install.sh").write_text(installer)
(stage/"install.sh").chmod(0o755)
files=["gazed","gaze-ui-update-guard","gaze-0.6.1-surfacectl.patch","adaptive-report","adaptive-enrollment"]
(stage/"SHA256SUMS").write_text("".join(sha(stage/f)+"  "+f+"\n" for f in files))
subprocess.run(["bash","-n",str(stage/"install.sh")],check=True)
subprocess.run(["sha256sum","-c","SHA256SUMS"],cwd=stage,check=True)
print("Prepared release",new)
