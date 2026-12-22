# PoE2 Chayula flame mute

Silences the sound **Path of Exile 2** plays when your **Acolyte of Chayula** picks up a **Purple Flame of Chayula**, and the sounds of your **Wolf Pack** wolves dying and coming back. Keeps them silent after game updates and Steam's *Verify integrity of game files*.

- Changes only the few sound samples listed below. Every other sound, including the red and blue flames' own sounds, stays as it is.
- Never touches the running game, its memory or its network traffic: it only edits sound files on disk, while the game is closed.
- A small watcher puts the silence back within seconds whenever the game or Steam restores an original file.

## What gets muted

### Purple Flame of Chayula

The pickup of a purple flame plays several sounds at once, so all of these are silenced (FMOD events under `event:/Sound Effects/Skills/4.0/`):

| Bank in `FMOD\Desktop` | Event | Note |
|---|---|---|
| `Four_BreachWalk.bank` | `Ascendancy/Monk/Acolyte/BreachWalk/CollectSG` | pickup, plays for every flame colour |
| `Four_BreachWalk.bank` | `…/BreachWalk/EPK_ChaosSG` | purple flame |
| `Four_ActivationSurge.bank` | `ReservationGems/ActivationSurge/Activate_ChaosPurpleSG` | purple variant only |
| `Four_ManaRemnants.bank` | `ReservationGems/ManaRemnants/Collect_FlashSG`, `Collect_OrbSG`, `Collect_BeamSG` | |

`CollectSG` plays for red and blue flames too, so their pickup is quieter as well; their own sounds (`EPK_LifeSG`, `EPK_ManaSG`) stay.

### Wolf Pack

| Bank in `FMOD\Desktop` | Event | Note |
|---|---|---|
| `Four_WolfCompanion.bank` | `Primal/WolfCompanion/Vocals/DeathSG` | a wolf dies |
| `Four_WolfCompanion.bank` | `Primal/WolfCompanion/Effects/SummonSG` | a wolf appears |
| `Four_WolfCompanion.bank` | `Primal/WolfCompanion/Effects/UnsummonSG` | a wolf vanishes |

The wolves' other sounds (howl, growl, bite, flinch, steps) stay.

To mute less, remove entries from `TARGETS` at the top of `flame_mute.py`.

## Install

Needs Windows and [Python 3](https://www.python.org/downloads/) (no extra packages). Works with the Steam version; it finds the game in any Steam library.

1. Download this repository (*Code > Download ZIP*) and unpack it somewhere it can stay, for example `Documents\PoE2-ChayulaFlameMute`.
2. In that folder, run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File install.ps1
   ```

   If the game is not found, add `-GamePath "D:\SteamLibrary\steamapps\common\Path of Exile 2"`.
3. If the game was running, close it and start it again. While it runs it keeps the sound files locked; they are muted the moment it closes.

The installer adds a scheduled task, **PoE2 Chayula flame mute**, for your user (no admin rights). It starts the watcher at logon and checks every 2 minutes that the watcher is still running.

## Check

```powershell
python flame_mute.py --status
```

shows each bank as `muted`, `original (not muted)` or `partly muted`, and changes nothing. Everything the script does is written to `mute.log`; the original files are copied to `backup\` the first time each one is muted.

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File uninstall.ps1
```

Then, to get the sounds back right away: Steam > Path of Exile 2 > Properties > Installed Files > *Verify integrity of game files*.

## How it works

The sounds are FMOD Studio banks (`.bank`) with Vorbis samples inside an FSB5 block. For each targeted sample, every Vorbis audio packet is replaced by a silent packet of exactly the same length: the packet type, block mode and window bits stay, and every channel's floor is marked unused, so the decoder outputs exact zeros. The file keeps its size and every offset, so nothing else in the bank moves. If a game update changes the layout so that a bank no longer reads as expected, the script leaves that file untouched and writes the error to `mute.log`.

Tested with Path of Exile 2 on Steam (FMOD 2.03.11): the muted events render to exact silence through the game's own FMOD libraries, and the other events in the same banks render unchanged.

## Note

Editing game files is against the game's terms of use, even for a sound. Use it at your own risk.

## License

[MIT](LICENSE)
