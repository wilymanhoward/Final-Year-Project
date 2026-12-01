# Session checklist (experimenter)

How to run one study session with the Quest 3 headsets, from setup to backing up the data. Controller buttons
are for the experimenter only; participants use their hands.

## Once per build

1. In Unity, open `Main.unity` and run, in this order:
   1. **FYP > Build Case Scenes (X + Y)**
   2. **FYP > Set Up Networking**
   3. **FYP > Set Up Evidence Board**
   4. **FYP > Set Up Headset UI**
   5. **FYP > Set Up Occlusion (Depth API)**
   6. **FYP > Set Up Briefing Detective** (after any new voice files)
   7. **Ctrl+S** (save the scene)

   Build Case Scenes rebuilds the clues and now networks the grabbable ones itself; still run the rest of the list
   after it (Set Up Networking re-checks everything; if Prepare Study Build says "X_K2 isn't networked", run it).
2. Run **FYP > Prepare Study Build**. Every line must say OK, and it switches the debug settings off (status-label
   messages, zone debug visuals, **Show Me As Partner**). **FYP > Restore Debug Settings** switches the messages back on
   for development. Never build for participants without running Prepare Study Build last.
3. Build And Run to **both** headsets: `…4M00Z6` = P01 (host), `…970B12` = P02 (client).

## Before the session (both headsets)

- [ ] Laptop on the **same network** as the headsets, preferably your **own phone hotspot** with a password: the
      receiver accepts uploads from any device on the network, so on open campus Wi-Fi a stranger's file could land in
      StudyData. Every upload is listed in `StudyData/receiver_log.csv` with the sender's IP; check that only the two
      headsets appear. Start the data receiver and leave its window open:
      `python tools/receive_data.py` (first time: allow Python through the Windows firewall on private networks).
      The setup panel's last line shows "Data: laptop <ip> ..." once a headset has found it.

- [ ] Batteries charged; the 5 x 5 m play area is clear; tape mark on the floor at the
      centre, with a strip showing which way the front wall is.
- [ ] Wi-Fi: both on the same network **with internet** (shared anchors go through Meta's cloud). If campus Wi-Fi
      fails, use a phone hotspot.
- [ ] Bluetooth on (team discovery).
- [ ] Settings > Privacy: "Share Point Cloud Data" / Enhanced Spatial Services on.
- [ ] **Floor height correct**: Settings > Physical space > Boundary > set the floor. A wrong floor puts the scene
      under or above the real floor; the app warns when your head looks too high or too low above the floor.
- [ ] Boundary: if the system boundary still shows, set up a large roomscale boundary.
- [ ] First launch of a new build: allow **spatial data** when the headset asks (needed for occlusion: a person in front
      of a desk hides it). If it was denied: Settings > Privacy > App permissions > Spatial data.

## Placing the scene (each headset, wearing it)

0. Once per headset (the host's matters): Quest **Settings > Physical space > Space setup**: scan the study room
   (walls + any real furniture). Redo it when furniture in the room moves.
1. Open the app and wait a few seconds for tracking to settle.
2. Stand in the room **facing the front wall**.
3. Press **A (Auto place)**: the app reads the room scan and puts the scene where both cases fit the walls and the real
   furniture, front towards the wall you face. The label ends with "Room check OK" or lists what doesn't fit.
   If you see "Floor looks wrong…", fix the floor (above), then press A again.
   Manual options (they only warn): **Place here** (setup panel, on the tape mark, anchor), B loads the last saved
   placement, X places it without an anchor (fallback). Each shows "Room check: ..." after placing.
4. Check the furniture stands on the real floor and no wall cuts through a prop.

## Per participant / run

1. Press **☰ (left controller)** to open the setup panel.
2. Set **Pair** and **Participant** codes (– / +) and the **Case X / Y** of this run (counterbalancing sheet).
3. Choose **Condition A / B**:
   - **A (solo)**: no network running ("no partner" on the panel). One partner plays while the other **waits outside
     the room**; then swap (same case, new run with the other participant code).
   - **B (team)**: host headset = **Host**; client headset = **Join**. Wait for "Host's placement loaded (shared
     anchor)" on the client and check that the scene lines up in both headsets. If the shared anchor fails: both press
     **X (Manual)** on the tape mark facing the same wall.
4. Press **ARM**. ARM is refused if the condition doesn't match the connection (the panel says why). The briefing card
   appears; in team runs it appears on both headsets.
5. Hand over the headset(s). The card moves in front of the participant; they poke **Begin briefing**, Inspector Hart
   appears and explains the case (about a minute; **Replay** afterwards if needed), then they poke **Start** (team runs:
   Start appears once both partners have heard the briefing). Without a detective in the scene the card shows the story
   as text instead. (Fallback: **Start now** on the panel / hold the right stick - logged as `heard=0` if it skips it.)
6. During the run: don't intervene. If a partner disconnects, the run continues and an `incident` row is logged.
   **To stop a run and go back to setup:** press **☰ (left controller)** - the setup panel opens even during a run - and
   tap **Abort run** twice (or hold the **left stick**). The run ends as `Aborted` (both headsets in a team run), the
   panel stays open, and you can set codes / place / ARM again. Network buttons wait until the run is over.
   To stop early: hold the **left stick** (= Aborted).
7. The run ends when the answer is submitted on the evidence board (or after 15 min). The card says "Case closed" /
   "Time is up"; it never says whether the answer was right.

## After the session

1. The run files arrive by themselves if the laptop receiver ran during the session (see "Before the session"):
   `StudyData/<date>/quest-<id>/`, one folder per headset, `StudyData/receiver_log.csv` lists every file. On each headset
   the setup panel's last line must say **0 waiting** before you switch it off.
   Backup / if something is still waiting: connect each headset by USB and run, from the repo root in Git Bash:

   ```
   bash tools/pull_data.sh
   ```

   Files go to `StudyData/<date>/<headset serial>/`. Neither way ever deletes anything on the headset.
2. Check the report: every run should have a summary, and no run should say **Interrupted**. If one does, the app was
   closed or crashed mid-run - note it in the session log.
3. Back up `StudyData/` (it is not in git).

## Quick checks in the data

- `session_start` has `start_source=participant_start` and a `run_armed` row follows it.
- `placement_check` at session start: `ok=1` and `head_m` about 1.5-1.8 (a standing participant).
- Team runs: `team=1` in `session_start`, `by=P01/P02` on clue and board rows, condition `B` in the filename.
- `briefing` row at session start: `heard=1` (and `partner_heard=1` in team runs); `replays` = how often it was replayed.
- `depth_occlusion` at session start: `status=active` (else `no_permission` = allow spatial data; `waiting` = no
  depth yet). Team runs: walk behind a desk - the desk should hide your partner's legs, not be drawn over them.
- Toss: a gentle toss flies about a metre, a hard throw is slowed to 2 m/s; both log `clue_thrown` (`capped=1` for
  the hard one). Tell participants not to run after objects.
- Clue gravity: a clue let go in the air drops onto the desk / floor and stays put; one dropped into a zone goes back
  home and logs `clue_reset` with `reason=in_zone`. Team runs: the partner sees it fall too.

- `board_order` row at session start: `left_to_right=` lists the 4 suspects; the culprit is not always first. The same
  pair/case/condition gives the same order on both headsets of a team.
- `hand_tracking_lost` rows: expect a few per run; dozens per minute means poor lighting or hands too fast/too close.
- `session_start` has `zone_point=feet_v1` (the contamination rule of this build; runs without it used the head).
- Merge everything for analysis: `python -I tools/analyze_runs.py StudyData` -> `StudyData/all_runs.csv` plus a means table.

## First test after the Case Y / briefing changes (headset-untested)

Do these once, solo (Condition A) first, then once as a team:

- [ ] **Room-scale boundary** drawn on both headsets (Settings > Physical space). This is the best guess for the grey
      screen; if the grey screen still appears, tell me and I'll add a switch to turn boundary suppression off.
- [ ] **Case Y scene**: body outline with the blood pool at the head end, torn green scarf scrap beside the body (no keris; empty cradle on the plinth), smashed clock, logbook on
      the reception table, bloody footprints from the pool to the door (nothing sitting under furniture), broken vase.
- [ ] **Case X briefing**: the detective stands about 2 m right of the display case, points at it with the finger out,
      and a gold trophy outline blinks in the empty case. Is it large enough to see from the start mark?
- [ ] **Case Y briefing**: the detective stands on open floor about 1 m right of the start mark, not on the blood, the
      footprints, the body outline or the desk. Team: same spot in both headsets.
- [ ] **Red edge flash**: step into a zone (blood pool, footprints, vase / glass, coffee ...); the edges of the view
      flash red for about 1 s. It also fires when a hand enters. Both eyes, no flicker. `error_contamination` row logged.
      Partner's entry should NOT flash your view.
- [ ] **Suspect cards** are in a different order for different pair/case/condition combinations.
- [ ] **Hand tracking** is Low (decided): Prepare Study Build shows "Hand tracking frequency Low (default)". Note how many
      `hand_tracking_lost` rows a run has, as a baseline.
- [ ] Full correct submission in each case: culprit + K1-K4 -> `answer_correct=1`, `perfect_submission=1`, evidence
      score 4 (Case Y keys: clock K1, logbook K2, scarf scrap K3, email K4).
- [ ] Team: taking a clue from the partner's hand (`clue_grab_taken`), a picked-up clue moves in the partner's view.

## First test after the partner / grab / zone changes (session 6)

**One headset first (no partner needed).** In Unity: **FYP > Debug: Show Me As Partner (toggle)** until it says ON, save,
**do not** run Prepare Study Build, Build And Run. Don't press Host or Join.

- [x] **Partner fingers**: your cyan double 1.5 m ahead copies open hand, fist and pointing on both hands (verified
      2026-10-29 after the bent-finger fix).
- [ ] **Partner head**: the cyan head is at your height, faces you, and nods / turns with you.
- [ ] **Lost hand**: hide one hand behind your back; the double's hand disappears within about half a second and comes
      back in place without streaking across.
- [ ] **Overlap**: where the double's fingers overlap the palm it looks like one even layer, not brighter patches.
- [ ] Switch it off again (toggle until it says OFF, or run Prepare Study Build) before anything else.

**Then on a normal build (Prepare Study Build run), solo:**

- [ ] **No grabbing before Start**: during placement, ARM and the detective's briefing, clues can't be picked up (no hover
      outline either). After Start they can; after the run ends they can't.
- [ ] **Placed clues stay put**: place the scene (A) a few times and walk around; the book and the other clues stay on their
      furniture, never float.
- [ ] **R3 notes** (sticky note on the monitor in X, noticeboard note in Y): can be taken off and read; let go within
      about 15 cm of their spot they snap back exactly; let go elsewhere they fall like other clues.
- [ ] **Feet estimate**: lean over a zone without stepping in - no red flash, no `error_contamination`; step one foot
      clearly inside - flash + `error_contamination` (`part=Head` = the estimated feet). Hands still count as before.
- [ ] `session_start` shows `zone_point=feet_v1`; the meta JSON has `"zonePoint": "feet_v1"`.

**Then as a team (two headsets, Host / Join):**

- [ ] Each of you sees the other's cyan head + hands where the real person is (check with occlusion off), also behind a
      desk or the display case. Your own body is never drawn.
- [ ] Partner's fingers move as theirs; a hand they hide disappears; when they leave (Stop on one headset) both their head
      and hands disappear within about a second.
- [ ] Nothing stutters (72 fps: `frame_dt_ms` about 14 in the log) with the markers on.

## First test of automatic placement (2026-11-04, headset-untested)

- [ ] Space Setup done on the host; A says "Placed automatically to fit the room" and "Room check OK".
- [ ] Walk the room: no prop, clue or the evidence board is inside a real wall or real furniture.
- [ ] Turn to face another wall and press A again: the scene turns to that wall (front = the wall you face).
- [ ] Place here on the tape mark too close to a wall: the label names the prop in the wall (warning only, still placed).
- [ ] Without a room scan (or with Spatial data denied): A says why and falls back to Place here / Manual.
- [ ] Log: `placement_set` has `method=auto_anchor` and `room_fit=ok;room_problems=0;room_warnings=0`.
- [ ] Team run: the client still joins the host's anchor (no room check on the client).

## First test of the Case X poisoning (2026-11-05, headset-untested)

- [ ] Case X shows the taped outline (on his side) by the front desk, hand towards the spilled coffee; the briefing
      detective stands clear of it.
- [ ] Coffee machine on the front desk; the display pane is smashed; K3 is a white mug on its side under the display.
- [ ] Briefing card title "Last Coffee at Kite"; the detective says the new lines (or shows them as text until the
      X_case_01..03 voice clips are recorded).
- [ ] Clue texts: wet "BEST MANAGER" mug, glove ("fired Kumar"), sketch ("Rizal stole my design"), note ("promised me").

## First test of the finger-joint log + moving props (2026-11-11, headset-untested)

- [ ] Rebuild; do a short run while moving the fingers (open/close, pinch, point) and pick up / drop a few clues.
- [ ] Next to the run log there is `{run}_hands.csv` (about 1 MB per minute); `python -I tools/check_logs.py StudyData`
      shows no hands errors; untracked hands are empty rows, not frozen poses.
- [ ] Frame time still fine: `frame_dt_ms` in the run log stays around 13.9 ms (72 fps) as before.
- [ ] In the viewer (`python -I tools/viewer_server.py`, plug the headset in): the run panel says "Hands: real finger
      movement from the joint log"; with Follow, the replay fingers open/close and pinch like you did; clues move.
- [ ] Team run: both headsets write their own `_hands.csv`; the run opens with both players' fingers moving.

## First test of the floor by touch (2026-11-19, headset-untested)

Rebuild after FYP > Set Up Everything.
1. Before placing: setup panel > Fix floor. The label asks to "crouch and hold one hand flat on the floor"; do it for 1 s.
   Label: "Floor set by touch - now place the scene". Then Place here / Auto place: no "Floor looks wrong" refusal, and
   the virtual floor is level with the real one (put the hand flat on it again to compare).
2. With the scene placed: Fix floor + touch again -> "Floor fixed: scene moved N cm ..." or "Floor checked ...".
3. Take the headset off for a few minutes (no run going), put it on: the label asks for a hand on the floor within ~2 s;
   touch -> the scene moves onto the real floor. During a run nothing is asked.
4. If the floor ends up ~1 cm high or low after a touch, tell Claude (the hand thickness offset is 8 mm, a guess).
5. Run log: `placement_check` ends with `floor_check=touch`; a touch during a run (Fix floor) writes `floor_corrected`.

## First test after the team order / panel / stamp fixes (2026-11-26, headset-untested)

Rebuild BOTH headsets (older builds can't arm or start a team run with the new one); run Build Case Scenes first.
1. Give the two headsets different pair codes, connect, ARM on the host: the client's codes switch to the host's pair
   code, and both evidence boards show the suspects in the same order (`board_order` rows match in both CSVs).
2. During a run, with hand tracking: look at the left palm and pinch (the menu gesture) - the setup panel must NOT open.
   With the left controller: hold the menu button 1.5 s - the panel opens (abort still works). Between runs a press opens it.
3. Find and tag a clue: the TAGGED stamp sits under the description, not on it.

## Keep the headset awake for the handover (2026-12-01, headset-untested)

1. Website > Live: on the headset's tile press **Keep awake** (it turns blue: "Kept awake").
2. Set up as usual (floor touch, placement), take the headset off and hand it over: it must not go dark, and the floor and
   scene must not move.
3. After the session press it again (normal sleep). Don't leave a kept-awake headset with its lenses in sunlight.

## Set the codes from the laptop (2026-11-18, headset-untested)

Rebuild the headset first. Start the website (`python -I tools/viewer_server.py`), plug the headset in (or make it wireless).
1. Live page: under the headset's picture, set Pair / Participant / Case / Condition and press Send to headset.
2. In the headset (game running, no run going): within ~2 s the label says "Set from the laptop: ..."; the setup panel shows
   the new codes. ARM + run: the CSV file name has the new pair/participant/condition/case.
3. Send again during a run: nothing changes until the run ends, then the label appears.

## Live view of the headsets (website, optional)

- [ ] Laptop: `python -I tools/viewer_server.py`, open http://localhost:8000 in Chrome or Edge -> Live.
- [ ] Each headset once per boot: plug in by USB with the game running, press **Make wireless** on its tile, unplug.
      Same Wi-Fi as the laptop (if campus Wi-Fi blocks it, use a phone hotspot). After a headset reboot, repeat.
      If a tile disappears (Unity Build and Run restarts adb, or the headset slept), it reconnects within ~10 s once awake.
- [ ] Team run: two tiles side by side. "Headset view" = flat picture like Meta's cast, "Both eyes" = raw lens view,
      "Full screen" for the monitor.
- [ ] Only watch live; nothing is recorded. Check the ethics approval covers live video of participants.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Scene under/over the floor | Re-set the Quest floor, place again with A |
| "Anchor failed - use Manual" | Press A again; or X (Manual) on the tape mark |
| Client "Could not reach …" | Same Wi-Fi? Host started? Campus client isolation -> phone hotspot |
| "Anchor sharing failed: no internet …" | The Wi-Fi needs internet; or both use X on the tape mark |
| "…'Share Point Cloud Data' is off" | Settings > Privacy > turn it on, then Host again |
| Panel doesn't open | ☰ is on the **left** controller; the panel is hidden during a run |
| ARM refused | Read the reason on the panel (condition vs. partner, placement, floor height) |
| "X_K2 isn't networked" in Prepare Study Build | Run the whole menu list again after Build Case Scenes (Set Up Networking...) |
| Your own cyan double appears in a study build | Show Me As Partner is still ON: run Prepare Study Build, rebuild |
| Partner's hand floats / fingers bent wrong | Rebuild **both** headsets (the fixes are on both sides); send a screenshot if it stays |
