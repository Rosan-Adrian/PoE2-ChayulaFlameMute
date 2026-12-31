"""PoE2 Chayula flame mute.

Silences the sound Path of Exile 2 plays when an Acolyte of Chayula picks up a
purple flame (Purple Flame of Chayula), the sounds of Wolf Pack wolves dying and
coming back, and the sounds of gaining and spending charges. Keeps them silent after game updates and Steam "Verify integrity
of game files". It also gives the Ranger the Druid's combat voice (see
RANGER_DRUID_VOICE).

The sounds live in FMOD Studio banks in <game>\\FMOD\\Desktop. Each targeted
sample is Vorbis inside FSB5. Every Vorbis audio packet of it is replaced by a
silent packet of the same length: type, mode and window bits are kept, and every
channel's floor becomes "unused", so the decoder outputs exact zeros. The file
size and all offsets stay the same, and nothing else in the bank changes.

For the voice, the Druid's recordings are copied from his bank into the Ranger's
bank. The events, their volume and their timing stay the Ranger's.

Usage:
    python flame_mute.py           mute now (exit code 0 ok, 1 locked by the game, 2 error)
    python flame_mute.py --restore put the original sounds and the Ranger's voice back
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

# The Ranger speaks with the Druid's voice in combat (attacks, spells, pain, dodge,
# warcries, death). The Huntress uses the same bank, so hers changes too.
# False: the Ranger's own voice (put back from the backup at the next run).
RANGER_DRUID_VOICE = True
RANGER_BANK = "DexFour_VocalEfforts.bank"
DRUID_BANK = "StrIntFour_VocalEfforts.bank"

# Ranger recordings -> Druid recordings with the same role (taken from the events
# that play them in the two banks)
VOICE_GROUPS = {
    "Dex4_Efforts_AttackBetween": "StrInt_Efforts_SoftEfforts",
    "Dex4_Efforts_AttackComboFast_A": "StrInt_Efforts_AttackComboFastA",
    "Dex4_Efforts_AttackComboFast_B": "StrInt_Efforts_AttackComboFastB",
    "Dex4_Efforts_AttackComboFast_C": "StrInt_Efforts_AttackComboFastC",
    "Dex4_Efforts_AttackComboFast_D": "StrInt_Efforts_AttackComboFastD",
    "Dex4_Efforts_AttackComboFast_E": "StrInt_Efforts_AttackComboFastFinal",
    "Dex4_Efforts_AttackComboShort": "StrInt_Efforts_AttackComboShort",
    "Dex4_Efforts_AttackComboSlow_A": "StrInt_Efforts_AttackComboSlowA",
    "Dex4_Efforts_AttackComboSlow_C": "StrInt_Efforts_AttackComboSlowC",
    "Dex4_Efforts_AttackComboSlow_D": "StrInt_Efforts_AttackComboSlowD",
    "Dex4_Efforts_AttackComboSlow_E": "StrInt_Efforts_AttackComboSlowFinal",
    "Dex4_Efforts_AttackJump": "StrInt_Efforts_Jump",
    "Dex4_Efforts_AttackLand": "StrInt_Efforts_Land",
    "Dex4_Efforts_AttackShort": "StrInt_Efforts_AttackShort",
    "Dex4_Efforts_AttackThrow": "StrInt_Efforts_AttackThrow",
    "Dex4_Efforts_Breath": "StrInt_Efforts_Breath",
    "Dex4_Efforts_Charge": "StrInt_Efforts_Charge",
    "Dex4_Efforts_Cough": "StrInt_Efforts_Cough",
    "Dex4_Efforts_CrossbowFast": "StrInt_Efforts_CrossbowFast",
    "Dex4_Efforts_CrossbowHeavy": "StrInt_Efforts_CrossbowPower",
    "Dex4_Efforts_DeathClone": "StrInt_Efforts_DeathClone",
    "Dex4_Efforts_DeathCrushed": "StrInt_Efforts_DeathExplode",
    "Dex4_Efforts_DeathGeneric": "StrInt_Efforts_DeathGeneric",
    # the Druid has no separate deaths for these
    "Dex4_Efforts_DeathElectrocute": "StrInt_Efforts_DeathGeneric",
    "Dex4_Efforts_DeathFire": "StrInt_Efforts_DeathGeneric",
    "Dex4_Efforts_DeathFreeze": "StrInt_Efforts_DeathGeneric",
    "Dex4_Efforts_DeathPoison": "StrInt_Efforts_DeathGeneric",
    "Dex4_Efforts_Dodge": "StrInt_Efforts_Dodge",
    "Dex4_Efforts_EscapeP1": "StrInt_Efforts_GallowsP1",
    "Dex4_Efforts_EscapeP2": "StrInt_Efforts_GallowsP2",
    "Dex4_Efforts_Flinch": "StrInt_Efforts_Flinch",
    "Dex4_Efforts_FlinchShortClosed": "StrInt_Efforts_ShortFlinchClosed",
    "Dex4_Efforts_Ha": "StrInt_Efforts_Ha",
    "Dex4_Efforts_HaLong": "StrInt_Efforts_HaLong",
    "Dex4_Efforts_LeverLarge": "StrInt_Efforts_LeverLarge",
    "Dex4_Efforts_LeverSmall": "StrInt_Efforts_LeverSmall",
    "Dex4_Efforts_Soft": "StrInt_Efforts_SoftEfforts",
    "Dex4_Efforts_SpellLong": "StrInt_Efforts_SpellLong",
    "Dex4_Efforts_SpellMedium": "StrInt_Efforts_SpellMedium",
    "Dex4_Efforts_SpellShort": "StrInt_Efforts_SpellMedium",
    "Dex4_Efforts_Warcry": "StrInt_Efforts_Warcry",
    "Dex_SavageHit": "StrInt_Efforts_Flinch",
    "Dex_Efforts_Gasp_01":"StrInt_Efforts_Breath",
}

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


# ---- Ranger with the Druid's voice
class Bank:
    """An FMOD Studio bank split around its FSB5 block (the recordings)."""

    def __init__(self, data):
        self.data = data
        self.sndh = data.find(b"SNDH")
        if data[:4] != b"RIFF" or self.sndh < 0 or struct.unpack_from("<I", data, self.sndh + 4)[0] != 12:
            raise ValueError("the bank layout changed (header)")
        self.fsb, self.fsb_size = struct.unpack_from("<2I", data, self.sndh + 12)
        # the "SND " chunk holds the FSB5 block after some padding and ends the file
        self.snd = data.rfind(b"SND ", 0, self.fsb)
        if (data[self.fsb:self.fsb + 4] != b"FSB5" or self.fsb + self.fsb_size != len(data)
                or self.snd + 8 + struct.unpack_from("<I", data, self.snd + 4)[0] != len(data)
                or struct.unpack_from("<I", data, 4)[0] + 8 != len(data)):
            raise ValueError("the bank layout changed (sound block)")
        i = self.fsb
        ver, count, shsize, ntsize, dsize, codec = struct.unpack_from("<6I", data, i + 4)
        if ver != 1 or codec != VORBIS:
            raise ValueError("the bank layout changed (codec)")
        p, heads = i + 0x3C, []
        for _ in range(count):
            start = p
            raw = struct.unpack_from("<Q", data, p)[0]
            p += 8
            more = raw & 1
            while more:
                c = struct.unpack_from("<I", data, p)[0]
                more = c & 1
                p += 4 + ((c >> 1) & 0xFFFFFF)
            heads.append((raw, data[start + 8:p]))
        if p != i + 0x3C + shsize:
            raise ValueError("the bank layout changed (sample headers)")
        self.names_block = data[p:p + ntsize]
        base = p + ntsize
        if base + dsize != len(data):
            raise ValueError("the bank layout changed (sample data)")
        offs = [((raw >> 7) & 0x7FFFFFF) * 32 for raw, _ in heads] + [dsize]
        self.samples = []
        for k, (raw, extra) in enumerate(heads):
            o = struct.unpack_from("<I", self.names_block, 4 * k)[0]
            name = self.names_block[o:self.names_block.index(b"\0", o)].decode("ascii", "replace")
            self.samples.append((name, raw, extra, data[base + offs[k]:base + offs[k + 1]]))

    def rebuilt(self, samples):
        """The same bank with other recordings; `samples` keeps this bank's order and names."""
        heads, body = bytearray(), bytearray()
        for _, raw, extra, audio in samples:
            if len(body) % 32 or len(body) // 32 > 0x7FFFFFF:
                raise ValueError("sample data is not aligned")
            raw = (raw & ~(0x7FFFFFF << 7)) | ((len(body) // 32) << 7)
            heads += struct.pack("<Q", raw) + extra
            body += audio + b"\0" * (-len(audio) % 32)
        names = self.names_block
        names += b"\0" * (-(0x3C + len(heads) + len(names)) % 32)   # the audio starts on a 32-byte boundary
        old = self.data
        fsb = (old[self.fsb:self.fsb + 12] + struct.pack("<3I", len(heads), len(names), len(body))
               + old[self.fsb + 24:self.fsb + 0x3C] + heads + names + body)
        new = bytearray(old[:self.fsb] + fsb)
        struct.pack_into("<I", new, 4, len(new) - 8)
        struct.pack_into("<I", new, self.sndh + 16, len(fsb))
        struct.pack_into("<I", new, self.snd + 4, len(new) - self.snd - 8)
        return bytes(new)


def group(name):
    """Dex4_Efforts_Ha_03 -> Dex4_Efforts_Ha"""
    return re.sub(r"_?\d+$", "", name)


def druid_voice(ranger, druid):
    """-> (new Ranger bank, number of recordings replaced)"""
    pool = {}
    for s in sorted(druid.samples):
        pool.setdefault(group(s[0]), []).append(s)
        pool.setdefault(s[0], [s])   # VOICE_GROUPS may also name one exact recording
    turn, targets = {}, {}
    for name in sorted(s[0] for s in ranger.samples):   # in name order, so 01 gets 01
        if group(name) in VOICE_GROUPS:
            source = pool.get(VOICE_GROUPS[group(name)])
            if not source:
                raise ValueError(f"the Druid's bank has no {VOICE_GROUPS[group(name)]}")
            k = turn.get(group(name), 0)
            turn[group(name)] = k + 1
            targets[name] = source[k % len(source)]
    missing = set(VOICE_GROUPS) - set(turn)
    if missing:
        raise ValueError("the Ranger's bank has no " + ", ".join(sorted(missing)))
    out = []
    for name, raw, extra, audio in ranger.samples:
        if name in targets:
            _, raw, extra, audio = targets[name]
        out.append((name, raw, extra, audio))
    return ranger.rebuilt(out), len(targets)


def voice_audio(ranger):
    return [s[3].rstrip(b"\0") for s in ranger.samples if group(s[0]) in VOICE_GROUPS]


def has_druid_voice(ranger, druid):
    mine = voice_audio(ranger)
    return bool(mine) and set(mine) <= {s[3].rstrip(b"\0") for s in druid.samples}


def is_original_voice(ranger):
    """The Druid has fewer recordings, so with his voice some of them repeat."""
    mine = voice_audio(ranger)
    return len(set(mine)) == len(mine)


def voice_backup():
    """The newest backup of the Ranger's own voice, or None."""
    try:
        found = [os.path.join(BACKUP_DIR, n) for n in os.listdir(BACKUP_DIR)
                 if n.startswith(RANGER_BANK + ".") and n.endswith(".original")]
    except OSError:
        return None
    return max(found, key=os.path.getmtime) if found else None


def read_file(path):
    with open(path, "rb") as f:
        return f.read()


def voice_one(want_druid, log_locked=True):
    """Puts the Druid's or the Ranger's own voice in place.
    Returns 'ok', 'already', 'locked' or 'error'."""
    path = os.path.join(BANK_DIR, RANGER_BANK)
    try:
        ranger = Bank(read_file(path))
        druid = Bank(read_file(os.path.join(BANK_DIR, DRUID_BANK)))
        if has_druid_voice(ranger, druid) if want_druid else is_original_voice(ranger):
            return "already"
        if want_druid:
            new, count = druid_voice(ranger, druid)
            if not has_druid_voice(Bank(new), druid):
                raise ValueError("the new bank did not pass the check")
        else:
            src = voice_backup()
            if not src:
                raise ValueError("no backup of the Ranger's voice; use Steam's Verify integrity of game files")
            new = read_file(src)
        with open(path, "r+b") as f:   # the game keeps the bank locked while it runs
            if want_druid and is_original_voice(ranger):
                backup_original(RANGER_BANK, ranger.data)
            f.write(new)
            f.truncate()
            f.flush()
            f.seek(0)
            ok = f.read() == new
    except PermissionError:
        if log_locked:
            log(f"{RANGER_BANK}: locked (game running?), will change it when the game closes")
        return "locked"
    except (OSError, ValueError, struct.error) as e:
        log(f"{RANGER_BANK}: NOT changed, error: {e}")
        return "error"
    log(f"{RANGER_BANK}: " + (f"Druid voice, {count} recordings" if want_druid else "the Ranger's own voice is back")
        + ("" if ok else " - CHECK FAILED"))
    return "ok" if ok else "error"


# ---- muting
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


def apply_one(name, log_locked=True):
    if name == RANGER_BANK:
        return voice_one(RANGER_DRUID_VOICE, log_locked)
    return patch_one(name, TARGETS[name], log_locked)


def restore(argv=()):
    """Puts back the originals: for each muted bank, the backup that gives exactly
    the muted file, so a backup from an older game version is never used."""
    if not resolve(argv):
        log("Path of Exile 2 not found; pass --game \"<game folder>\"")
        return 2
    codes = {"locked": 1, "error": 2}
    rc = codes.get(voice_one(False), 0)
    for name, prefixes in TARGETS.items():
        path = os.path.join(BANK_DIR, name)
        try:
            now, _, changes, _ = patch_bank(path, prefixes)
            if changes:
                continue   # not muted
            olds = [os.path.join(BACKUP_DIR, n) for n in os.listdir(BACKUP_DIR)
                    if n.startswith(name + ".") and n.endswith(".original")]
            src = next((o for o in olds if patch_bank(o, prefixes)[1] == now), None)
            if not src:
                log(f"{name}: no backup for this version; use Steam's Verify integrity of game files")
                rc = 2
                continue
            with open(path, "r+b") as f:
                f.write(read_file(src))   # same size: muting never changes it
            log(f"{name}: original sounds are back")
        except PermissionError:
            log(f"{name}: locked (game running?); close the game and try again")
            rc = max(rc, 1)
        except FileNotFoundError:
            pass   # renamed by an older script, or never backed up
        except ValueError as e:
            log(f"{name}: NOT changed, error: {e}")
            rc = 2
    return rc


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
    for name in [*TARGETS, RANGER_BANK]:
        res = apply_one(name)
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
    try:
        ranger = Bank(read_file(os.path.join(BANK_DIR, RANGER_BANK)))
        druid = Bank(read_file(os.path.join(BANK_DIR, DRUID_BANK)))
        is_druid = has_druid_voice(ranger, druid)
        state = "Druid voice" if is_druid else "the Ranger's own voice"
        if is_druid != RANGER_DRUID_VOICE:
            rc = max(rc, 1)
    except (OSError, ValueError, struct.error) as e:
        state, rc = f"unknown ({e})", 2
    print(f"  {RANGER_BANK}: {state}")
    return rc


def single_instance():
    import ctypes
    k = ctypes.windll.kernel32
    global _MUTEX
    _MUTEX = k.CreateMutexW(None, False, "Local\\PoE2ChayulaFlameMute")
    return k.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def signature(name):
    """Changes when the game or Steam writes the bank (for the voice, either bank)."""
    sig = []
    for n in ([RANGER_BANK, DRUID_BANK] if name == RANGER_BANK else [name]):
        s = os.stat(os.path.join(BANK_DIR, n))
        sig.append((s.st_mtime_ns, s.st_size))
    return sig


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
    names = [*TARGETS, RANGER_BANK]
    pending = set(names)
    locked = set()
    while True:
        for name in names:
            try:
                sig = signature(name)
            except OSError:
                sig = None
            if sig != last.get(name, "start"):
                first = name not in last
                last[name] = sig
                pending.add(name)
                if not first:
                    continue  # give Steam one round to finish writing
            if name in pending and sig is not None:
                res = apply_one(name, log_locked=name not in locked)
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
    if "--restore" in args:
        sys.exit(restore(args))
    if "--status" in args:
        sys.exit(status(args))
    sys.exit(main(args))
