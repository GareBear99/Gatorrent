"""Waste/destructive-design regression checks (2026-12-12 audit)."""
import os, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
def src(name): return (ROOT/name).read_text()
checks=[]
def check(name, cond):
    checks.append((name,bool(cond))); print(('PASS' if cond else 'FAIL'),name)

s=src('enhanced_server_egging_system.py')
check('sparkles no 30s heartbeat', 'interval: float = 300.0' in s and 'backoff = min(1800.0' in s)
d=src('browser_dashboard.py')
check('dashboard 60s visible-only', '60000' in d and 'document.hidden' in d and '15000' not in d)
e=src('enhanced_pobw_clean_system.py')
check('pobw flask localhost only', "host='127.0.0.1'" in e and "host='0.0.0.0'" not in e)
check('pobw sparse partition no zero flood', 'f.truncate(size_bytes)' in e and 'remaining = size_bytes - current' not in e)
check('pobw stats DB change-only', '_last_stats_material' in e)
check('pobw page 30s visible-only', 'setInterval(updateCleanStats, 30000)' in e and 'document.hidden' in e)
check('siphon idle slow', '5 if self.active_siphons else 30' in src('egging_siphon_system.py'))
check('pobw integration idle slow', 'browser_update_interval = 30' in src('pobw_consensus_integration.py'))
m=src('Main.py')
check('no auto pip install at startup', "['-m', 'pip', 'install']" not in m and 'will not pip-install' in m)
check('no substring similar-folder deletion', 'Found similar folder' not in m)
check('deletion contained to download path', 'commonpath([abs_path, base])' in m)
check('hidden log refresh skipped', m.count('if not self.isVisible():')>=2)
# sparse behaviour
with tempfile.TemporaryDirectory() as td:
    path=os.path.join(td,'clean_storage.dat')
    with open(path,'ab') as f: f.truncate(250*1024*1024)
    st=os.stat(path)
    check('sparse 250MB logical, tiny allocated', st.st_size==250*1024*1024 and st.st_blocks*512 < 1024*1024)
check('yt-dlp dump-json 16MB cap', '16 * 1024 * 1024' in m)
check('yt-dlp stderr merged/capped no deadlock pipe', 'stderr=subprocess.STDOUT' in m and 'stderr_lines[-50:]' in m)
check('conversion timeouts', m.count('timeout=600')>=3)
check('media list rotation', 'Rotate at 5 MB' in m)
check('earning ledger streamed line cap', 'earning ledger line too large' in src('earning_ledger.py'))
failed=[n for n,ok in checks if not ok]
print(f"{len(checks)-len(failed)}/{len(checks)} passed")
raise SystemExit(1 if failed else 0)
