"""PoE2 Chayula flame mute.

Silences the sound Path of Exile 2 plays when an Acolyte of Chayula picks up a
purple flame (Purple Flame of Chayula), the sounds of Wolf Pack wolves dying and
coming back, and the sounds of gaining and spending charges. Keeps them silent after game updates and Steam "Verify integrity
of game files".

The sounds live in FMOD Studio banks in <game>\\FMOD\\Desktop. Each targeted
sample is Vorbis inside FSB5. Every Vorbis audio packet of it is replaced by a
silent packet of the same length: type, mode and window bits are kept, and every
channel's floor becomes "unused", so the decoder outputs exact zeros. The file
size and all offsets stay the same, and nothing else in the bank changes.

Usage:
    python flame_mute.py           mute now (exit code 0 ok, 1 locked by the game, 2 error)
    python flame_mute.py --status  show what is muted; changes nothing
    python flame_mute.py --watch   keep watching, and mute again whenever the game
                                   or Steam puts an original bank back
    --game "<game folder>"         if the game is not found on its own

While the game runs it keeps the banks locked, so a bank is muted the moment
the game closes. The originals are copied to backup\\ next to this script.
"""
import hashlib
import os
import re
import struct
import sys
import time

# bank file -> name prefixes of the samples to silence
TARGETS = {
    # Ascendancy/Monk/Acolyte/BreachWalk: CollectSG (pickup, any flame colour) and
    # EPK_ChaosSG (purple). EPK_LifeSG / EPK_ManaSG (red / blue flames) stay.
    "Four_BreachWalk.bank": ["Collect_", "EPK_Chaos_"],
    # ReservationGems/ActivationSurge/Activate_ChaosPurpleSG (other colours stay)
    "Four_ActivationSurge.bank": ["Activate_ChaosPurple_"],
    # ReservationGems/ManaRemnants: Collect_FlashSG, Collect_OrbSG, Collect_BeamSG
    # (AppearSG and Idle_LoopSG stay)
    "Four_ManaRemnants.bank": ["Collect_Flash_", "Collect_Orb_", "Collect_Beam_"],
    # Primal/WolfCompanion (Wolf Pack): Vocals/DeathSG, Effects/SummonSG (a wolf appears)
    # and Effects/UnsummonSG (it vanishes). Howl, growl, bite, steps and the rest stay.
    "Four_WolfCompanion.bank": ["Death_", "Summon_", "Unsummon_"],
    # Monsters/Act1/G1_2/Wolf: Vocal/DeathSG, KnockdownASG, KnockdownBSG. Shared with
    # enemy wolves; their attacks, howls, growls and steps stay.
    "Wolf.bank": ["Death_", "Wolf_Vocal_Knockdown"],
    # Misc/Charges: GainChargeSG, Frenzy_Charge_GainSG, Charge_ConsumeSG (the whole bank)
    "Four_Charges.bank": ["Charge_"],
}

# Older scripts silenced a bank by renaming it. While only the renamed file exists,
# the game has no such sound, so the bank counts as muted.
RENAMED = (".poe2-muted", ".poe2mute")

GAME_FOLDER = "Path of Exile 2"
HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(HERE, "backup")
LOG = os.path.join(HERE, "mute.log")
BANK_DIR = None  # <game>\FMOD\Desktop, from --game or found on its own
VORBIS = 15


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 200_000:
            with open(LOG, "r", encoding="utf-8", errors="replace") as f:
                tail = f.readlines()[-200:]
            with open(LOG, "w", encoding="utf-8") as f:
                f.writelines(tail)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if sys.stdout:
        print(line)


def steam_libraries():
    roots = []
    try:
        import winreg
        for hive, key, value in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(os.path.normpath(winreg.QueryValueEx(k, value)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    roots.append(r"C:\Program Files (x86)\Steam")
    libs = []
    for root in roots:
        libs.append(root)
        try:
            with open(os.path.join(root, "steamapps", "libraryfolders.vdf"),
                      encoding="utf-8", errors="replace") as f:
                for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                    libs.append(m.group(1).replace("\\\\", "\\"))
        except OSError:
            pass
    return libs


def find_banks(game=None):
    """<game>\\FMOD\\Desktop, or None if the game is not found."""
    if game:
        candidates = [game]
    else:
        candidates = [os.path.join(lib, "steamapps", "common", GAME_FOLDER)
                      for lib in steam_libraries()]
        candidates += [os.path.join(os.environ.get(v, ""), "Grinding Gear Games", GAME_FOLDER)
                       for v in ("ProgramFiles(x86)", "ProgramFiles")]
    first = next(iter(TARGETS))
    for c in candidates:
        d = os.path.join(c, "FMOD", "Desktop")
        if os.path.isfile(os.path.join(d, first)):
            return d
    return None


def parse_fsb5(data):
    i = data.find(b"FSB5")
    if i < 0:
        raise ValueError("no FSB5 in the bank")
    ver, nsamp, shsize, ntsize, dsize, codec = struct.unpack_from("<6I", data, i + 4)
    if codec != VORBIS:
        raise ValueError(f"codec {codec}, not Vorbis")
    hdr = 0x3C if ver == 1 else 0x40
    p = i + hdr
    samples = []
    for _ in range(nsamp):
        raw = struct.unpack_from("<Q", data, p)[0]
        p += 8
        more = raw & 1
        off = ((raw >> 7) & 0x7FFFFFF) * 32
        while more:
            c = struct.unpack_from("<I", data, p)[0]
            more = c & 1
            p += 4 + ((c >> 1) & 0xFFFFFF)
        samples.append({"off": off})
    nt = i + hdr + shsize
    dstart = nt + ntsize
    for k, s in enumerate(samples):
        o = struct.unpack_from("<I", data, nt + 4 * k)[0]
        e = data.index(b"\0", nt + o)
        s["name"] = data[nt + o:e].decode("ascii", "replace")
        nxt = samples[k + 1]["off"] if k + 1 < nsamp else dsize
        s["start"] = dstart + s["off"]
        s["end"] = dstart + nxt
    return samples


def silent_packet(pkt):
    """Silent Vorbis audio packet of the same length. Two modes: bit 1 is the mode
    (0 short, 1 long block); a long block has 2 window bits after it. Every bit after
    those is 0, so each channel's floor is unused and the channel is silent."""
    b0 = pkt[0]
    if b0 & 1:
        raise ValueError("not an audio packet")
    keep = 4 if (b0 >> 1) & 1 else 2
    out = bytearray(len(pkt))
    out[0] = b0 & ((1 << keep) - 1)
    return bytes(out)


def patch_bank(path, prefixes):
    """Reads a bank and returns (old, new, changed ranges, target sample names)."""
    with open(path, "rb") as f:
        data = f.read()
    samples = parse_fsb5(data)
    targets = [s for s in samples if any(s["name"].startswith(pr) for pr in prefixes)]
    if not targets:
        raise ValueError(f"no samples named {prefixes}")
    new = bytearray(data)
    changes = []
    for s in targets:
        p, end = s["start"], s["end"]
        packets = 0
        while p + 2 <= end:
            n = struct.unpack_from("<H", data, p)[0]
            if n in (0, 0xFFFF):
                break
            if p + 2 + n > end:
                raise ValueError(f"{s['name']}: packet runs past the sample")
            pkt = data[p + 2:p + 2 + n]
            sp = silent_packet(pkt)
            if sp != pkt:
                new[p + 2:p + 2 + n] = sp
            p += 2 + n
            packets += 1
        if packets == 0:
            raise ValueError(f"{s['name']}: no packets")
        if new[s["start"]:s["end"]] != data[s["start"]:s["end"]]:
            changes.append((s["start"], s["end"]))
    return data, bytes(new), changes, [s["name"] for s in targets]


def backup_original(name, data):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    h = hashlib.sha256(data).hexdigest()[:12]
    dst = os.path.join(BACKUP_DIR, f"{name}.{h}.original")
    if not os.path.exists(dst):
        with open(dst, "wb") as f:
            f.write(data)
        log(f"backup of the original: {dst}")


def renamed_away(path):
    return not os.path.exists(path) and any(os.path.exists(path + s) for s in RENAMED)


def patch_one(name, prefixes, log_locked=True):
    """Returns 'ok', 'already', 'locked' or 'error'."""
    path = os.path.join(BANK_DIR, name)
    if renamed_away(path):
        return "already"
    try:  # reading works while the game runs: an already muted bank needs no write
        if not patch_bank(path, prefixes)[2]:
            return "already"
    except Exception:
        pass  # real errors are reported below
    try:
        f = open(path, "r+b")  # the game keeps the bank locked while it uses it
    except FileNotFoundError:
        log(f"{name}: missing (game moved or uninstalled?)")
        return "error"
    except PermissionError:
        if log_locked:
            log(f"{name}: locked (game running?), will mute it when the game closes")
        return "locked"
    with f:
        try:
            old, new, changes, names = patch_bank(path, prefixes)
        except Exception as e:  # layout changed by a game update: touch nothing
            log(f"{name}: NOT changed, error: {e}")
            return "error"
        if not changes:
            return "already"
        if len(changes) == len(names):
            backup_original(name, old)  # every target sample was still original
        for a, b in changes:
            f.seek(a)
            f.write(new[a:b])
        f.flush()
        f.seek(0)
        ok = f.read() == new
    log(f"{name}: muted {len(changes)}/{len(names)} samples ({', '.join(names)})"
        + ("" if ok else " - CHECK FAILED"))
    return "ok" if ok else "error"


def game_arg(argv):
    if "--game" in argv:
        i = argv.index("--game")
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def resolve(argv):
    global BANK_DIR
    if BANK_DIR is None:
        BANK_DIR = find_banks(game_arg(argv))
    return BANK_DIR


def main(argv=()):
    if not resolve(argv):
        log("Path of Exile 2 not found; pass --game \"<game folder>\"")
        return 2
    rc = 0
    for name, prefixes in TARGETS.items():
        res = patch_one(name, prefixes)
        if res == "locked":
            rc = max(rc, 1)
        elif res == "error":
            rc = 2
    return rc


def status(argv=()):
    if not resolve(argv):
        print("Path of Exile 2 not found; pass --game \"<game folder>\"")
        return 2
    print("Game sounds:", BANK_DIR)
    rc = 0
    for name, prefixes in TARGETS.items():
        if renamed_away(os.path.join(BANK_DIR, name)):
            print(f"  {name}: muted (renamed by an older script)")
            continue
        try:
            _, _, changes, names = patch_bank(os.path.join(BANK_DIR, name), prefixes)
            if not changes:
                state = "muted"
            elif len(changes) == len(names):
                state = "original (not muted)"
                rc = 1
            else:
                state = f"partly muted ({len(names) - len(changes)}/{len(names)} samples)"
                rc = 1
        except FileNotFoundError:
            state, rc = "missing", 2
        except Exception as e:
            state, rc = f"unknown layout ({e})", 2
        print(f"  {name}: {state}")
    return rc


def single_instance():
    import ctypes
    k = ctypes.windll.kernel32
    global _MUTEX
    _MUTEX = k.CreateMutexW(None, False, "Local\\PoE2ChayulaFlameMute")
    return k.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def watch(argv=(), interval=3):
    """Every few seconds, checks whether the game or Steam changed a bank. Once the
    file is stable (unchanged for one round), mutes it again. Retries locked banks."""
    if not single_instance():
        return 0
    log("watcher started")
    warned = False
    while not resolve(argv):
        if not warned:
            log("Path of Exile 2 not found; pass --game \"<game folder>\". Checking every minute.")
            warned = True
        time.sleep(60)
    last = {}
    pending = set(TARGETS)
    locked = set()
    while True:
        for name, prefixes in TARGETS.items():
            try:
                s = os.stat(os.path.join(BANK_DIR, name))
                sig = (s.st_mtime_ns, s.st_size)
            except OSError:
                sig = None
            if sig != last.get(name, "start"):
                first = name not in last
                last[name] = sig
                pending.add(name)
                if not first:
                    continue  # give Steam one round to finish writing
            if name in pending and sig is not None:
                res = patch_one(name, prefixes, log_locked=name not in locked)
                if res == "locked":
                    locked.add(name)
                else:
                    pending.discard(name)
                    locked.discard(name)
        time.sleep(interval)


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--watch" in args:
        sys.exit(watch(args))
    if "--status" in args:
        sys.exit(status(args))
    sys.exit(main(args))
