<!--docmeta
title: BNL cluster runbook
genre: guide
status: stable
area: deployment
owner: soumyajit
updated: 2026-12-16
summary: The site runbook every port shares: hosts, toolchain, activation, SSH, tmux practice.
-->
# inst.bnl.gov Compute Cluster — Resources & Access

> **Vendored.** This file is spec2si-flowkit's `site/CLUSTER.md`, copied into every port as
> `deployment/bnl/CLUSTER.md` by `sync.py` and hash-gated: edit it in the flowkit and re-vendor. It holds what is
> true of the SITE. What is true of one port (its tool wrapper, PDK pin, work area, which host it verified each
> tool on) is in that port's `deployment/bnl/PORT.md`.

Reference for the BNL Instrumentation Division (`inst.bnl.gov`) Linux cluster: the
hosts available over SSH, their hardware, the shared `/u` NFS namespace, and how to
activate the Cadence/EDA toolchain once you are logged in.

Two classes of machine share one NFS-mounted home under `/u`:

1. **RHEL workstations with the ASIC (Cadence) toolchain** — `asicdesign`, `pmos`,
   `asic1 … asic10`, and the SDR lab machine `sdr1` (§2a).
2. **Ubuntu workstations without ASIC tools but with stronger GPUs** — `exxact`,
   `dgx-spark`.

*Hardware snapshot taken 2026-07-10; live load / logged-in users are transient and
not recorded here. Re-probe for current specs if hosts are added or reimaged.*

---

## 1. SSH access

Direct, key-based SSH works to any live host **while on the BNL network** — no
gateway/bastion hop is needed for the login itself (only the EDA tool *environment*
needs the manual setup in §4):

```bash
ssh <user>@<host>.inst.bnl.gov          # e.g. ssh smandal@asic6.inst.bnl.gov
```

**Short aliases.** Drop this into `~/.ssh/config` (Windows: `%USERPROFILE%\.ssh\config`)
so `ssh asic6` expands to the full user@FQDN:

```sshconfig
Host asicdesign pmos asic1 asic2 asic3 asic4 asic5 asic6 asic7 asic8 asic9 asic10 exxact dgx-spark sdr1
    HostName %h.inst.bnl.gov
    User smandal
    IdentityFile ~/.ssh/id_ed25519
    StrictHostKeyChecking accept-new
    ServerAliveInterval 30
```

- Home directories are the **same on every host** (NFS from `ionfs0`, see §3), so
  files created on one machine appear on all others.
- The RHEL hosts print a long federal "NOTICE TO USERS" login banner — strip it when
  parsing SSH output in scripts.
- When scripting remote commands from Windows, pipe scripts as **LF** line endings
  (`bash -s`); CRLF triggers `$'\r': command not found`. Wrap SSH calls in a hard
  wall-clock timeout — SSH `ConnectTimeout` covers only TCP connect, not an
  auth/NFS-login stall.
- **The account's remote login shell is `tcsh`** (every host here except
  `exxact`/`dgx-spark`, which are Ubuntu/bash) — and the earlier advice at
  this point, "make the remote command string tcsh-safe" (backticks not
  `$(...)`, `|&` not `2>/dev/null`), turned out **not enough**: it still
  let broken commands through in production, because the quoting has to
  survive multiple shell layers (Bash tool -> `wsl bash -lc` -> tcsh, or
  PowerShell's own nested-quote mangling) before tcsh ever sees it — so
  even command *content* that is genuinely tcsh-safe is unreliable once
  hand-quoted inline. **Do not hand-quote a remote command at all.**
  Write it to a file and pipe it over stdin instead:
  `ssh <host> bash -s < script.sh`. A bash-ism sent inline fails with
  `Illegal variable name` / `Ambiguous output redirect` **even though the
  login itself succeeded** — don't mistake it for an auth failure.
- **Don't make the remote command tcsh-safe: stop sending one.** Writing the
  commands to a file and piping it (`ssh <host> bash -s < script.sh`) needs no
  escaping at any layer, and from Windows there are three of them (Bash tool →
  `wsl bash -lc` → tcsh). Every host logs into tcsh **except `exxact` and
  `dgx-spark`**.

#### The inline-ssh guard (agent sessions)

Enforced, not merely documented — because documenting it was not enough. The
rule was written in this file and in the agent's memory and was still violated
twice in one session on 2026-08-26: `ssh asic7 hostname` works, so the habit is
rewarded before it is punished, and the eventual error looks like a local
quoting slip rather than a remote shell difference.

A `PreToolUse` hook (`~/.claude/hooks/no-inline-ssh-tcsh.sh`, wired from
`~/.claude/settings.json`, user level so it covers every spec2si repo) denies
`ssh <tcsh-host> '<quoted remote command>'` at the moment it is attempted and
replies with the correct pattern. Untouched: `bash -s`, unquoted remote words,
`scp`/`rsync`, and the two bash hosts. Add a new bash-login machine to
`BASH_HOSTS` in that script; review or disable via `/hooks`. It lives on the
laptop rather than in this repo, so a second workstation needs its own copy,
and it only sees agent `Bash` calls — a repo script that shells out inline is
unaffected.

### Off the VPN: the `ssh.bnl.gov` tunnel (BACKUP route only, 2026-12-07)

**The VPN is the primary route. Use this only when the VPN is not connected** (being on
the VPN cuts the laptop off from its local network, so it is not always on). The symptom
that you are off it: `Could not resolve hostname asic6.inst.bnl.gov`. Public BNL names still
resolve; the `inst.bnl.gov` ones do not.

**The gateway needs a human.** `ssh.bnl.gov` accepts `publickey,keyboard-interactive`, but
our cluster key is not registered there. Login is the BNL password and then a Duo push, so
the tunnel is started BY HAND and kept open in a terminal:

```powershell
ssh -m hmac-sha2-256 -C -N -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -L 127.0.0.1:2206:asic6.inst.bnl.gov:22 -L 127.0.0.1:2207:asic7.inst.bnl.gov:22 -L 127.0.0.1:2208:asic8.inst.bnl.gov:22 -L 127.0.0.1:2209:asic9.inst.bnl.gov:22 -L 127.0.0.1:2210:asic10.inst.bnl.gov:22 -L 127.0.0.1:5902:asic6.inst.bnl.gov:5900 smandal@ssh.bnl.gov
```

- **`127.0.0.1:22NN`** goes to asicN's sshd, for asic6–asic10 (2206–2210). Every
  connection through it logs in to that host with the normal key and no prompt, so there is
  one gateway login per tunnel, not one per command.
- **Why these five.** They are the most-used hosts, measured on 2026-12-07:
  - tracked-job records: asic6 1352, asic7 529, asic8 381, asic10 335, asic9 282, and ~235–252
    each for asic1–5, which look like calibration sweeps;
  - ssh calls in agent sessions: asic6 29k, asic7 7.9k, asic8 1.6k, asic10 1.3k, asic9 448,
    and under 50 each for the rest except exxact (331);
  - the `tsmc65` profile defaults to asic8.

  To add a host, add one `-L` here and one `Match` block (below).
- **`127.0.0.1:5902`** goes to asic6's VNC; it answers `RFB 005.000`.
- ⛔ **Not `ProxyJump ssh.bnl.gov`.** That hits password + Duo on EVERY connection: scripted
  and BatchMode calls fail, and the repeated gateway logins risk the account lock.
  (BNL ITD says users may "put their SSH keys on the gateway". Whether a key there also
  skips Duo is unconfirmed: ask itdhelp before relying on it.)

**Routing is automatic, in `~/.ssh/config`** (Windows: `%USERPROFILE%\.ssh\config`). The
block goes ABOVE the `Host asic…` block, because the first value obtained wins:

```sshconfig
Match host asic6 exec "powershell -NoProfile -NonInteractive -File C:/Users/super/.ssh/tunnel_up.ps1 -HostName asic6.inst.bnl.gov -Port 2206"
    HostName 127.0.0.1
    Port 2206
    HostKeyAlias asic6.inst.bnl.gov
# ... the same four lines for asic7 / 2207, asic8 / 2208, asic9 / 2209, asic10 / 2210
```

One block per host, because `Port` takes no `%` tokens. ssh skips a block's `exec` when its
`host` doesn't match, so the check runs only for the host being connected to.

`~/.ssh/tunnel_up.ps1` decides. It exits 0, meaning use the tunnel, only when the internal
name does NOT resolve (off the VPN) AND the local port is listening. Otherwise it exits 1
and ssh goes direct, so on the VPN nothing changes even with a tunnel left open:

```powershell
param([string]$HostName = 'asic6.inst.bnl.gov', [int]$Port = 2206)
try { [void][System.Net.Dns]::GetHostAddresses($HostName); exit 1 } catch { }      # resolves -> on the VPN -> direct
try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $Port); $c.Close(); exit 0 } catch { exit 1 }
```

`HostKeyAlias` makes ssh check the key it already stores for `asic6.inst.bnl.gov`, not a
new one for `127.0.0.1`. The check costs ~0.3 s per connection.

- **Who picks it up.** Git Bash `ssh` and Windows `ssh.exe` both read this file, and the
  tracked-jobs transport is `winssh` (`transport_mode` in both `.tracker-local` profiles).
  So `ssh asic6`, scp and `deployment.bnl.jobs.workflow` all follow it with no change to any
  command. ⚠ WSL's ssh reads its OWN `~/.ssh/config`: a profile on transport `wsl` would
  need the block there too.
- **Verified 2026-12-07** (`ssh -G` resolution, then real logins):

  | VPN | tunnel | route |
  |---|---|---|
  | off | up | 127.0.0.1:2206 (Git Bash and `ssh.exe`) |
  | on (simulated with a resolving name) | up | direct |
  | off | down (closed port) | direct, and it fails as before |

  Real check: plain `ssh asicN bash -s` through the five-forward tunnel reached
  `asic6` … `asic10.inst.bnl.gov`, each reporting its own hostname. asic5 stayed direct. A
  tracked campaign was then collected through it: `pll_sync-g4x4-1`, engineering pass.
- **asic6–asic10 only.** Off the VPN, any other host (asic1–5, asicdesign, pmos, exxact,
  dgx-spark) still fails with "Could not resolve hostname". A host whose forward isn't in
  the running tunnel falls back to direct and fails the same way. A tracker profile on
  `host_policy: auto` may pick such a host when off the VPN: pass `--host asic6` (or 7–10)
  then.
- **A drop kills the tunnel**: a network change, sleep, or the gateway timing out. It does
  not restart itself, because the re-login needs password + Duo. The ServerAlive options
  make a dead link exit within ~90 s instead of hanging; until you restart it, connections
  to asic6 are refused at once rather than stalling. Cluster jobs are unaffected (they run
  detached; see §5 and `docs/tracked_jobs.md`). `collect` resumes by task key, and an
  uncertain launch is reconciled by repeating `start` with the SAME key. Each restart is one
  gateway login: keep them few.
- **To undo**: delete the `Match` block. A pre-change copy is
  `~/.ssh/config.bak-20261207`.

### First-time setup on a new machine (SSH key enrollment)

Getting a new computer onto the cluster is a **key-enrollment** task, learned the hard
way (2026-07-10). The mental model: the cluster trusts *public keys*, one per machine,
listed in `~/.ssh/authorized_keys`; that file lives on the **shared NFS home**, so a
key added once is trusted on **every host at once**.

> **Do every step below from WSL, and only WSL.** On a Windows box there are
> *three separate SSH clients*, each with its own private `~/.ssh` that the
> others cannot see: **WSL's** (`~/.ssh` inside the Linux filesystem), **native
> Windows OpenSSH's** (`%USERPROFILE%\.ssh`, what runs when you type `ssh` in
> PowerShell or `cmd`), and **Git Bash's** (its own bundled copy, not wired for
> the cluster at all — see `C:\dev\GIT-AUTH-SETUP.md`). **The flow tooling shells
> out through WSL**, so a key generated/enrolled anywhere else will let you `ssh
> asic6` by hand from a plain PowerShell window while the flow itself still
> fails with `Permission denied` — that split is the single most common
> "it works for me but not the flow" report. If you've already been testing
> logins from PowerShell/cmd and they worked, that proved nothing about WSL:
> open a WSL terminal and start fresh from step 1 there.

1. **Use a dedicated, UNENCRYPTED automation key** — do not reuse a passphrase-protected
   key for scripted/non-interactive access. A passphrase-locked key *cannot sign under
   `BatchMode`*: SSH offers the public half (server says *"Server accepts key"*) but
   then fails to sign — the tell-tale trace is `we did not send a packet, disable method`
   → `Permission denied`. It looks like a server rejection but is a **local** inability
   to unlock the key. Generate one with an empty passphrase:
   ```bash
   ssh-keygen -t ed25519 -N "" -C "inst-cluster-automation" -f ~/.ssh/id_inst
   ```
   (Keep your interactive/passphrase-protected key separate — this one is automation-only.)
2. **Enroll its public key** from any host you can already reach (a **password** login is
   enough — force it past a nagging key prompt with `ssh -o PubkeyAuthentication=no`),
   then append the `.pub` line once — NFS propagates it everywhere:
   ```bash
   # on the cluster:
   mkdir -p ~/.ssh && chmod 700 ~/.ssh
   echo 'ssh-ed25519 AAAA... inst-cluster-automation' >> ~/.ssh/authorized_keys
   chmod 600 ~/.ssh/authorized_keys
   ```
3. **Permissions matter (`StrictModes`).** `$HOME` must not be group/other-writable, and
   `~/.ssh` = `700`, `authorized_keys` = `600`. If these are loose, sshd will *match the
   key yet still deny* (same "accepts key" then "Permission denied", but with no
   client-side signing error). Fix: `chmod g-w,o-w ~ ; chmod 700 ~/.ssh ; chmod 600 ~/.ssh/authorized_keys`.
4. **Point the host aliases at the new key.** Edit (or create) **WSL's**
   `~/.ssh/config` — not `%USERPROFILE%\.ssh\config` — starting from the alias
   block in §1, and change exactly two things: swap `IdentityFile` to the
   automation key from step 1, and add `IdentitiesOnly yes` so `ssh asic6`
   uses *only* that key and never stalls on an unrelated key's passphrase
   prompt. The full block should read:
   ```sshconfig
   Host asicdesign pmos asic1 asic2 asic3 asic4 asic5 asic6 asic7 asic8 asic9 asic10 exxact dgx-spark sdr1
       HostName %h.inst.bnl.gov
       User smandal
       IdentityFile ~/.ssh/id_inst
       IdentitiesOnly yes
       StrictHostKeyChecking accept-new
       ServerAliveInterval 30
   ```
   Verify from the **same WSL shell**: `ssh -o BatchMode=yes asic6 true && echo OK`.

**Diagnosing a failed login** (run `ssh -vvv … <host> true` and read the tail):

| Symptom | Meaning | Fix |
|---|---|---|
| `Permission denied (publickey)` right after signing, no "accepts key" | key **not enrolled** on the cluster | step 2 |
| `Server accepts key` → `we did not send a packet, disable method` | key is enrolled but **passphrase-locked** + BatchMode | step 1 (unencrypted key) or load it into `ssh-agent` |
| `Server accepts key` → `Permission denied` (client signed fine) | server-side: **bad perms** (`StrictModes`) or account/PAM policy | step 3; if perms are clean, check the auth log / admin |
| `Illegal variable name` / `Ambiguous output redirect` | login **succeeded**; a remote command was hand-quoted inline | stop hand-quoting — pipe it over stdin instead (`ssh host bash -s < script.sh`); not an auth problem |
| Manual `ssh asic6` from **PowerShell/cmd** works, but the flow (or any WSL-run `ssh`) fails with `Permission denied` | key/config only exist in **native Windows** `~/.ssh`, not **WSL's** `~/.ssh` — they are different files | redo steps 1–4 from inside a **WSL** shell |
| WSL `ssh` **times out / hangs** (no "accepts key", no denial) while native Windows `ssh.exe` to the same host succeeds instantly | WSL has lost network egress to BNL — not an auth problem at all | see [WSL has no network on the Windows laptop](#wsl-has-no-network-on-the-windows-laptop--root-cause--fix-2026-07-17) below |
| `Could not resolve hostname asicN.inst.bnl.gov` from **every** client (Git Bash `ssh`, `C:\Windows\System32\OpenSSH\ssh.exe`, `wsl ssh`) | the **Cisco VPN is not connected**: `~/.ssh/config` maps the hosts to `%h.inst.bnl.gov` with no jump host, and those names resolve only over the VPN (2026-11-06: adapter `Ethernet 3` Disabled, laptop on a phone hotspot) | check `& 'C:\Program Files (x86)\Cisco\Cisco Secure Client\vpncli.exe' state` (or the adapter: `Get-NetAdapter`); connect the VPN — switching ssh clients cannot help |

### WSL has no network on the Windows laptop — root cause + fix (2026-07-17)

For a long time WSL on the Windows laptop lost **all** TCP egress (not just
BNL) — `ssh asic6` timed out from WSL while Windows-side `ssh.exe` worked.
Two workarounds accreted: `sync.local`'s `SYNC_RSH=ssh.exe` fallback for
scripts, and an interactive-shell alias `ssh -> ssh.exe` in WSL
`~/.bash_aliases` (aliases don't expand in non-interactive shells, so
scripts/rsync always ran the native `/usr/bin/ssh` and kept failing — that
split is why the two workarounds both exist). The **VPN-connected** case is
now diagnosed and durably fixed:

- **Root cause:** AnyConnect sets its virtual adapter's **interface metric
  to 1**, hijacking every route including the WSL2 NAT subnet's return
  path. WSL packets enter the tunnel and are dropped. (DNS still works —
  it proxies through the Windows resolver — which makes the symptom
  confusing: names resolve, nothing connects.)
- **Fix (elevated PowerShell):** raise the metric so normal route
  selection resumes —
  ```powershell
  Get-NetAdapter | Where-Object InterfaceDescription -Match 'Cisco AnyConnect' |
    Set-NetIPInterface -InterfaceMetric 6000
  ```
- **Durability:** AnyConnect resets the metric on **every reconnect**. A
  scheduled task `WSL-VPN-Metric-Fix` (runs as SYSTEM, triggered by
  NetworkProfile event 10000 = any network connect) re-applies the command
  above automatically. Registered 2026-07-17; note a non-elevated
  `Get-ScheduledTask`/`schtasks` query reports *Access is denied* — that is
  ACL visibility, not absence.
- **Health check** when WSL networking regresses:
  `Get-NetIPInterface -InterfaceAlias 'Ethernet 3' -AddressFamily IPv4` —
  metric 1 means the task did not fire; re-run the fix. Interim fallback is
  unchanged: `SYNC_RSH=ssh.exe` (rsync tunnels through Windows ssh).
- **Dead end, documented so nobody retries it:** WSL **mirrored networking
  mode** (`networkingMode=mirrored` in `.wslconfig`) does NOT work on this
  hardware (MediaTek Wi-Fi 7 + AnyConnect miniport) — WSL comes up with
  loopback only, no mirrored adapters. `.wslconfig` keeps NAT +
  `dnsTunneling=true`.
- **OPEN: the no-VPN case.** The failure was historically observed even
  when **directly on the BNL network with the VPN disconnected** — the
  metric-1 hijack does not explain that mode. It cannot be network-side
  (WSL NAT egress is SNAT'd through the host IP; the network only sees
  the laptop), so the candidates are host-local: Cisco Secure Client's
  filter drivers staying active with the tunnel down (typical of
  always-on/posture deployments), or WSL's NAT going stale on a network
  change (known bug; `wsl --shutdown` clears it). **Test next time the
  laptop is direct-connected:** `wsl bash -c 'curl -sI https://www.bnl.gov
  | head -1; command ssh asic6 true && echo OK'` (`command ssh` bypasses
  the alias). If it passes, the interactive `ssh -> ssh.exe` alias in
  `~/.bash_aliases` can be retired; if it fails, the differential
  diagnosis continues from the candidates above.

---

## 2. Host inventory

### 2a. RHEL 8.10 ASIC workstations (Cadence toolchain — see §4)

| Host | CPU | Threads | RAM | GPU | Notes |
|------|-----|:------:|:---:|-----|-------|
| `pmos` | 2× Xeon E5-2450 @2.1 GHz | 32 | **377 GB** | — | biggest RAM; headless compute |
| `asicdesign` | 2× Xeon E5-2440 @2.4 GHz | 24 | 188 GB | — | headless compute |
| `asic1` | Xeon W-2155 @3.3 GHz | 20 | 125 GB | — | |
| `asic2` | Xeon W-2155 @3.3 GHz | 20 | 125 GB | Quadro RTX 4000 8 GB | |
| `asic3` | Xeon E5-2680v3 @2.5 GHz | 24 | 62 GB | GTX 970 4 GB | |
| `asic4` | Xeon E5-2680v3 @2.5 GHz | 24 | 62 GB | GTX 970 4 GB | `magic` present |
| `asic5` | — | — | — | — | **currently down** (no SSH response) |
| `asic6` | **Ryzen 9 9950X3D** 16C | 32 | 123 GB | RTX 4000 Ada 20 GB | fastest single-thread |
| `asic7` | Xeon W-2155 @3.3 GHz | 20 | 125 GB | Quadro P4000 8 GB | |
| `asic8` | Xeon W-2155 @3.3 GHz | 20 | 125 GB | Quadro P4000 8 GB | |
| `asic9` | Xeon W-2155 @3.3 GHz | 20 | 125 GB | Quadro P4000 8 GB | |
| `asic10` | Xeon W-2265 @3.5 GHz | 24 | 125 GB | RTX A4000 16 GB | |

| `sdr1` | Core i9-10940X 14C @3.3 / 4.8 GHz | 28 | 125 GB | Quadro RTX 4000 8 GB — **no NVIDIA driver** (nouveau), no CUDA | SDR lab desktop: UHD installed, `ens1` 192.168.10.1/24 (USRP default subnet); 650 GB local `/home`; users at the console — ask before long runs. Login shell tcsh, like the asic hosts. Probed 2026-12-16 |

`asic11`+ do not exist in DNS — the range is **`asic1`–`asic10`**. `sdr1` has the same `/u` mounts and
`env/asic_tools_t28.csh` works there (Spectre 25.1, Calibre 2024.1, IC251, PVS), but it draws from the same
licence pools, so it adds CPUs and no seats.

### 2b. Ubuntu 24.04 GPU workstations (no ASIC tools)

| Host | CPU | Threads | RAM | GPU | Local disk | Notes |
|------|-----|:------:|:---:|-----|:----------:|-------|
| `exxact` | 2× EPYC 7413 24C | 96 | **504 GB** | **8× RTX A6000 48 GB** (384 GB VRAM) | 1.3 TB | primary ML/training box |
| `dgx-spark` | GB10 Grace-Blackwell (ARM) | 20 | 120 GB unified | GB10 Blackwell | 3.6 TB NVMe | ⚠️ `nvidia-smi` currently fails (driver not communicating) — fix before GPU use |

### Picking a host

- **CPU-heavy EDA / simulation:** `asic6` (fastest cores) or `pmos` (32T / 377 GB).
- **GPU training / ML:** `exxact` (8× A6000). `dgx-spark` once its driver is fixed.
- Check load first (`uptime`) and avoid hosts someone else is actively using.
- ⚠ **There is no per-tool host.** `asic_tools.csh` puts the whole toolchain — Spectre, Genus, Innovus, Virtuoso *and* Calibre — on `PATH` on every ASIC host (§4). An old "use asic7 for Calibre" note survived in `remote_task.sh`'s help text long after the constraint was fixed, and was still being followed because that is the entry point everyone is pointed at. **Pick a host on load, not on tool.**

---

## 3. Shared storage — autofs `/u`

`/u` is an autofs (mount-on-demand) namespace, identical on every host. `df /u`
shows the local root until you touch a subdirectory and trigger the mount.

| Path | NFS backend | Purpose |
|------|-------------|---------|
| `/u/home` | `ionfs0:/disks/disk1/home` | home directories (73 TB, ~44 TB free) — same everywhere |
| `/u/cad` | `ionfs0:/disks/disk2/cadtools/asic` | **Cadence / ASIC tool tree + PDKs** (see §4) |
| `/u/apps` | `ionfs0:/disks/disk2/applications` | general applications |
| `/u/cliosoft` | `ionfs0:/disks/disk1/cliosoft` | Cliosoft SOS design management |
| `/u/scratchdisk` | `scratch:/disks/scratch-linear` | shared scratch space |

Because home is shared, a Python venv, build, or dataset created on `exxact` is
directly visible on the ASIC hosts and vice-versa.

### Where work lives — the one rule

**Every cluster-side artifact lives in `$REMOTE_ANALOG/work/<task>/`**
(`~/Documents/ms_pilot/analog/work/`), one directory per task, matching the
per-task dirs already there (`comparator_dynamic/`, `chip_lvs/`, `drc_gds/`,
`char_switch/`, `char_mom/`, `custom_mom/`, …). Creating a directory anywhere
else in the home (or a scratch OA library outside a task dir) is a defect —
it makes work untraceable. Rule of thumb: if you are about to type `mkdir ~/…`,
stop and use `remote_task.sh` (in spec2si-tsmc65 `deployment/bnl/`) instead, which creates and runs
inside the canonical task dir and covers the whole put/run/get cycle:

```bash
remote_task.sh char_switch --put deck.scs -- spectre deck.scs -raw ./psf
remote_task.sh custom_mom  -- calibre -lvs -hier deck.lvs   # any host: Calibre is everywhere
remote_task.sh custom_mom  --get lvs.rep
```

Each task's cluster-side location is documented in the repo doc that owns it
(e.g. `spec2si-tsmc65/hybrid_adc/custom_mom/README.md` → `work/custom_mom/`), so there is one
place to look for where anything is.

---

## 4. Activating the Cadence / EDA toolchain

The Cadence tools are **not on `PATH` by default** — this is the "manual step" that
prior work relied on. The tool tree lives under **`/u/cad/cds`** and is activated by
sourcing a pair of **csh/tcsh** setup scripts. There is **no** `environment-modules`
system installed; activation is script-sourcing only.

The canonical scripts are committed under `spec2si-tsmc65/dig_flows/`:

- `spec2si-tsmc65/dig_flows/resources/pdk_setup.csh` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`) — TSMC 65 nm
  PDK paths (`TSMC_PDK`, `TSMC_DIG_LIBS`), `OPTION 1p9m6x1z1u` (9-metal stack), under
  `/u/cad/pdk-2020/CERN-IMEC/TSMC65`.
- `spec2si-tsmc65/dig_flows/resources/asic-setup.csh` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`) — puts
  Cadence (Virtuoso, Genus, Innovus, PVS/Quantus, Spectre/MMSIM, Tempus, …), Mentor
  **Calibre**, Synopsys **HSPICE**, and **Magic** on `PATH`, and sets the license
  servers (see below). It first sources a **`custom.setup`** in the working directory
  (tool-version variables like `VIRTUOSO_VER`, `GENUS_VER`, `INNOVUS_VER`), falling
  back to `/u/cad/common/default.setup`. Without one of these it exits without
  initializing.

### Recommended pattern

Create a `startup` file (csh) in your working directory that sources both, then
source it before invoking any tool:

```csh
#!/bin/csh
setenv SOS_CDS_EXIT YES
setenv USER `whoami`
source ./pdk_setup.csh
source ./asic-setup.csh      # note: filename uses a hyphen
```

```tcsh
tcsh                 # the setup scripts are csh — use a csh/tcsh shell
source ./startup
genus -overwrite     # or: innovus -stylus, virtuoso, calibre, magic ...
```

### License servers (`iolicense2.inst.bnl.gov`)

Set automatically by `asic-setup.csh`:

| Tool family | `LM_LICENSE_FILE` entry |
|-------------|-------------------------|
| Cadence | `7183@iolicense2.inst.bnl.gov` |
| Mentor / Calibre | `7184@iolicense2.inst.bnl.gov` |
| Synopsys / HSPICE | `7180@iolicense2.inst.bnl.gov` |
| xgdsplot | `7186@iolicense2.inst.bnl.gov` |

### One-step helper: `asic_tools.csh`

`spec2si-tsmc65/dig_flows/resources/asic_tools.csh` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`) wraps the
`cd` + `source pdk_setup.csh` + `source asic-setup.csh` dance into a single command,
then either runs a tool or drops you into an activated shell. Run it as an executable
(it `exec`s a shell — do **not** `source` it):

```bash
# interactive activated tcsh (needs a TTY -> ssh -t):
ssh -t asic6 '~/Documents/LDRD_2025/dig_flows/resources/asic_tools.csh'

# run one tool in a given work dir, then exit:
ssh asic6 'cd /path/to/work && ~/Documents/LDRD_2025/dig_flows/resources/asic_tools.csh genus -files run.tcl'
```

It defaults to the LDRD_2025 resources folder (which has the populated
`custom.setup`); point `$ASIC_RES` at a different resources folder to override.
The activation itself lives in
`asic_env.csh` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`), the **sourceable**
form. Use it where the environment must land in the current shell, e.g. a
Virtuoso `startup` script. `asic_tools.csh` sources it and then `exec`s.

### One setup, one folder per process

`asic-setup.csh` is shared by every process. A process is a folder holding only
what differs:

| File | Role |
|------|------|
| `custom.setup` | tool versions (`*_VER`), read by `asic-setup.csh` from the cwd |
| `pdk_setup.csh` | PDK paths, sourced **before** `asic-setup.csh` |
| `pdk_post.csh` (optional) | sourced **after** it: anything `asic-setup.csh` would clobber |

`asic_env.csh` uses the folder's own `asic-setup.csh` if it has one, else the
one in the parent. The folders are:

- `spec2si-tsmc65/dig_flows/resources/` = **TSMC 65 nm** (the default).
- `spec2si-tsmc65/dig_flows/resources/tsmc28/` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`) = **TSMC 28 nm**
  HPC+/ULL iPDK (ONR_ADFT). It uses IC/Spectre/PVS/DDI 23.1 and Calibre
  `aok_cal_2024.1` (the TSMC28 decks need 2024.1). Its `pdk_post.csh` is the
  PyCell runtime (PycellStudio 2016.06), because `asic-setup.csh` sets
  `PYTHONHOME=/usr` unconditionally.

```bash
ssh -t asic8 'env ASIC_RES=~/Documents/LDRD_2025/dig_flows/resources/tsmc28 ~/Documents/LDRD_2025/dig_flows/resources/asic_tools.csh'
```

A TSMC28 workarea launches Virtuoso with
`tsmc28/startup` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`), copied into the
workarea. This replaces the per-workarea `toolsetup.cal2024` (a flattened
environment dump: its `*_VER` variables were inert, and it overwrote `PATH`
wholesale) and `tsmc_pycell_env.csh`. Compared in clean shells, the two
setups resolve the same binary for all 16 tools checked. `PYTHONHOME`,
`OA_PLUGIN_PATH`, `LM_LICENSE_FILE` and the set of `LD_LIBRARY_PATH` entries
also match. The old file's `MGC_LIC_FILE` also listed `1717@asic4`, which does
not answer.

⛔ **`asic-setup.csh` aborts on a variable it uses unguarded.** tcsh stops a
sourced script at the first undefined variable. The echoes before that point
look normal, but the `set path` loop near the end never runs, so `which virtuoso`
says "Command not found". Two variables that do this:
- `VMANAGER_VER`: listed as *optional*, but used unguarded in the current script.
- `IP_HUB_VER`: used by the Dec-2024 copies in other workareas.

The older copies also read `$LD_LIBRARY_PATH` before initializing it. Set
every `*_VER` the script references in `custom.setup`, including the "optional"
ones.

### Verified working example (2026-07-10, on `asic6`)

A known-good copy of the setup scripts + a populated `custom.setup` lives on the
shared NFS at `/u/home/smandal/Documents/LDRD_2025/dig_flows/resources/`. Sourcing
them headless activates the toolchain and both tools launch:

```tcsh
cd /u/home/smandal/Documents/LDRD_2025/dig_flows/resources
source pdk_setup.csh
source asic-setup.csh            # reads ./custom.setup for tool versions
which genus    # -> /u/cad/cds/DDI251/GENUS251/bin/genus
which innovus  # -> /u/cad/cds/DDI251/INNOVUS251/bin/innovus
genus   -version   # Genus(TM) Synthesis Solution, Version 25.11-s095_1  -> Normal exit
innovus -version   # Innovus v25.11-s102_1 (64bit), NanoRoute 25.11, DB v18.20.674
```

`custom.setup` pins the toolchain to Cadence **DDI 25.1** (`DDI_VER 251` ⇒ Genus =
Innovus = Joules 25.1), plus Virtuoso/Spectre 25.1, PVS/Quantus 24.1, Xcelium (AMS)
26.03, and Siemens Calibre 2024.1. Over headless SSH, Genus prints `No DISPLAY … 
Reverting to shell mode` — expected and correct for batch runs. (Note: that specific
Genus *build* carried a `12/1/2025` build-expiry banner — unrelated to the FlexLM
license — so refresh the build if it lapses.)

### Full flow procedures

The end-to-end synthesis + P&R procedures that consume this environment are
documented separately — do not duplicate them here:

- `spec2si-tsmc65/dig_flows/CERN_digital_flow_formatted.md` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`)
  — the generic CERN/IMEC digital flow setup (step 9 covers `startup` / `asic_setup.csh`).
- `spec2si-tsmc65/dig_flows/aiml65p2_flow/README.md` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`) — the
  customized per-step Genus/Innovus flow for `aiml65p2_top` (§1 prerequisites, §3–4
  resumable synth/P&R).

---

## 5. Persistent sessions (tmux) — survive VPN / SSH drops

SSH from a laptop over VPN drops often, and a dropped connection kills every
process in that session. **Run all non-trivial cluster work inside `tmux`** so a
disconnect can't abort a synthesis, P&R, or long simulation — reattach and it's
still there. (A dropped `ssh` during this repo's own smoke-test P&R is exactly why
this is here; the job only survived because it was `nohup`'d.)

**Availability**
- Ubuntu GPU hosts (`exxact`, `dgx-spark`): system `tmux` at `/usr/bin/tmux`.
- RHEL ASIC hosts: **no system tmux**. A user build lives in `~/local/bin` (shared
  NFS → present on every ASIC host), built from source by
  `spec2si-tsmc65/dig_flows/resources/build_tmux.sh` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`) (ncurses +
  libevent + tmux 3.5a into `~/local`, no root). Rerun it after a host reimage or for
  a new host class.

**PATH (one-time).** `~/local/bin` is not on PATH by default. For the tcsh login
shell, add to `~/.tcshrc`:

```csh
set path = ($HOME/local/bin $path)
setenv TERMINFO_DIRS "$HOME/local/share/terminfo:/usr/share/terminfo"
```

(shared home ⇒ this covers all ASIC hosts at once). Until then, invoke it by full
path: `~/local/bin/tmux`.

**Workflow**

```bash
ssh asic6                      # or in one shot: ssh -t asic6 'tmux new -As aiml'
tmux new -As aiml              # attach session 'aiml' if it exists, else create it
#   inside: cd /path/to/work && ~/Documents/LDRD_2025/dig_flows/resources/asic_tools.csh genus -files run.tcl
#   detach without stopping the job:  Ctrl-b  then  d
```

Reattach after a VPN/SSH drop — the job kept running:

```bash
ssh asic6
tmux ls                        # list live sessions
tmux attach -t aiml            # or just: tmux new -As aiml
```

Rule of thumb: the first command after `ssh`-ing to a cluster host is
`tmux new -As <name>`; never launch Genus/Innovus/long sims outside tmux.

## 6. Analog simulation (Spectre)

The Cadence **Spectre** circuit simulator (MMSIM) comes up with the same
`asic-setup.csh` activation as the digital tools — `which spectre` →
`/u/cad/cds/SPECTRE251/bin/spectre` (**25.1**), licensed as
`Virtuoso_Multi_mode_Simulation` from `iolicense2` (`7183@…`). It runs headless
(batch) over SSH, so `asic_tools.csh` drives it directly.

> **Automating Spectre** (Python-driven parametrization / sweeps / corners / Monte
> Carlo, framework options, and result extraction beyond the bare CLI below) is
> covered in `SPECTRE_AUTOMATION.md` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`), including a
> verified pure-stdlib prototype at
> `spec2si-tsmc65/dig_flows/resources/spectre_demo.py` (spec2si-tsmc65; on the cluster under `~/Documents/LDRD_2025/`).

**Run a netlist**

```bash
ssh asic6 'cd /path/to/work && ~/Documents/LDRD_2025/dig_flows/resources/asic_tools.csh \
    spectre rc_test.scs -format psfascii -raw psf +log spectre.log'
```

- `-raw psf` puts results in `psf/`; `-format psfascii` makes them plain text
  (default is binary `psfbin`; `nutascii`/`sst2` are other parseable options).
- One output file per analysis, named after the analysis statement — e.g. a `dc`
  op-point block named `opInfo` → `psf/opInfo.dc`; a `tran` named `tranAns` →
  `psf/tranAns.tran.tran`. Spectre ends with a `spectre completes with N errors`
  line — check it (and the exit code) for pass/fail.

**A self-contained smoke-test netlist** (built-in primitives, **no PDK models**, so
it runs anywhere and the answer is analytic — RC low-pass, τ = R·C = 1 ns):

```spectre
simulator lang=spectre
global 0
Vin (in 0)   vsource dc=1 type=pulse val0=0 val1=1 delay=2n rise=100p fall=100p width=100n period=200n
R1  (in out) resistor r=1k
C1  (out 0)  capacitor c=1p
opInfo  dc
tranAns tran stop=10n step=5p errpreset=conservative
save in out
```

**Getting the results out.** PSF-ASCII is easy to parse — the `VALUE` section of a
`.tran` file is repeating `"time" … / "out" …` lines. One-liner to a CSV:

```bash
awk '/^VALUE/{v=1;next} /^END/{v=0} v{k=$1;gsub(/"/,"",k);
     if(k=="time")t=$2; else if(k=="out")print t","$2}' psf/tranAns.tran.tran > vout.csv
```

For richer post-processing, Cadence also ships a Python PSF reader. Reference:
*Spectre Circuit Simulator Reference* (in `references/`).

**Verified (2026-07-10, `asic6`):** the netlist above ran in ~1.8 s, `0 errors`;
DC op point `out = 1 V` (exact) and the transient matched `1 − e^{-(t-t₀)/τ}` to
< 0.5 mV across the rise. Artifacts: `/u/home/smandal/Documents/spectre_test/`.

> **PDK-based sims** (real TSMC 65 nm devices via `include` of the CERN-IMEC models
> under `/u/cad/pdk-2020/…`, using the `TSMC_PDK` env the setup exports) work the
> same way, but their netlists/outputs are **foundry-NDA — keep them on the cluster,
> never in this repo**.

## 7. Known issues

- **`asic5`** — down at last probe (no SSH response).
- **`dgx-spark`** — `nvidia-smi` fails ("couldn't communicate with the NVIDIA
  driver"); the GPU is unusable until the driver is repaired.
- The GPU Ubuntu hosts (`exxact`, `dgx-spark`) **do not** have the Cadence tools —
  use them for ML/GPU work only; run EDA on the RHEL hosts.
