# PoE2 Chayula flame mute

Silences the sound **Path of Exile 2** plays when your **Acolyte of Chayula** picks up a **Purple Flame of Chayula**, the sounds of your **Wolf Pack** wolves dying and coming back, and the sounds of gaining and spending **charges**. It also gives the **Ranger the Druid's combat voice**. Keeps everything in place after game updates and Steam's *Verify integrity of game files*.

- Mutes only the few sound samples listed below. Every other sound, including the red and blue flames' own sounds, stays as it is.
- Never touches the running game, its memory or its network traffic: it only edits sound files on disk, while the game is closed.
- A small watcher puts the changes back within seconds whenever the game or Steam restores an original file.

**Pe scurt, în română:** oprește sunetul de la ridicarea flăcărilor mov (Monk, Acolyte of Chayula), sunetele lupilor din Wolf Pack când mor sau reapar și sunetele de charges. În plus, pune vocea din luptă a Druid-ului pe Ranger. Restul sunetelor rămân, iar după un update al jocului modificările se refac singure. Instalare: închide jocul, apoi dublu-click pe `install.cmd` (necesită Python 3). Dezinstalare: `uninstall.cmd`, care pune și sunetele originale la loc.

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

| `Wolf.bank` | `Vocal/DeathSG`, `KnockdownASG`, `KnockdownBSG` under `event:/Sound Effects/MonsterSounds/4.0/Part1/Act1/G1_2/Wolf/` | a wolf dies; enemy wolves use the same sounds |

The wolves' other sounds (howl, growl, bite, flinch, steps) stay.

### Charges

| Bank in `FMOD\Desktop` | Event | Note |
|---|---|---|
| `Four_Charges.bank` | `Misc/Charges/GainChargeSG`, `Frenzy_Charge_GainSG` | gaining a charge |
| `Four_Charges.bank` | `Misc/Charges/Charge_ConsumeSG` | spending charges |

Charge effects from the shop have their own banks and are not muted. If an older script already renamed `Four_Charges.bank` or `Wolf.bank` (`.poe2-muted`, `.poe2mute`), the bank counts as muted and is left alone.

## Ranger with the Druid's voice

The Ranger's combat voice (attacks, spells, pain, dodge, warcries, death) is replaced with the Druid's: 297 recordings in `DexFour_VocalEfforts.bank`, copied from the Druid's own bank in your game folder, `StrIntFour_VocalEfforts.bank`. Each one goes where the Druid has a sound with the same role.

- The Huntress uses the same bank, so her combat voice changes too.
- Spoken lines (comments, dialogue) are stored elsewhere and stay the Ranger's.
- To keep the Ranger's own voice, set `RANGER_DRUID_VOICE = False` at the top of `flame_mute.py` and run `install.cmd` again.

## Mute less

To mute less, remove entries from `TARGETS` at the top of `flame_mute.py`.

## Install

Needs Windows and [Python 3](https://www.python.org/downloads/) (no extra packages). Works with the Steam version; it finds the game in any Steam library.

1. Download this repository (*Code > Download ZIP*) and unpack it somewhere it can stay, for example `Documents\PoE2-ChayulaFlameMute`.
2. Double-click `install.cmd`, or run this in that folder:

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

shows each bank as `muted`, `original (not muted)` or `partly muted`, and which voice the Ranger has. It changes nothing. Everything the script does is written to `mute.log`; the original files are copied to `backup\` the first time each one is changed.

## Uninstall

Close the game, then double-click `uninstall.cmd`, or run:

```powershell
powershell -ExecutionPolicy Bypass -File uninstall.ps1
```

It removes the watcher and puts the original files back from `backup\`. If one is missing there: Steam > Path of Exile 2 > Properties > Installed Files > *Verify integrity of game files*.

## How it works

The sounds are FMOD Studio banks (`.bank`) with Vorbis samples inside an FSB5 block. For each targeted sample, every Vorbis audio packet is replaced by a silent packet of exactly the same length: the packet type, block mode and window bits stay, and every channel's floor is marked unused, so the decoder outputs exact zeros. The file keeps its size and every offset, so nothing else in the bank moves. For the voice, the bank's FSB5 block is rebuilt with the Druid's recordings; the names, the order and everything outside that block stay the same. If a game update changes the layout so that a bank no longer reads as expected, the script leaves that file untouched and writes the error to `mute.log`.

Tested with Path of Exile 2 on Steam (FMOD 2.03.11): the muted events render to exact silence through the game's own FMOD libraries, and the other events in the same banks render unchanged. `Wolf.bank` and `Four_Charges.bank` (added in 1.2.0) were checked by decoding every sample: the muted ones decode to exact silence, the others are unchanged. The voice (1.3.0) was checked the same way: every replaced recording decodes to the Druid's, the rest of the bank is unchanged.

## Note

Editing game files is against the game's terms of use, even for a sound. Use it at your own risk.

## License

[MIT](LICENSE)
