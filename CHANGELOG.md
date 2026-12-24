# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/); versions follow [Semantic Versioning](https://semver.org/).

> **The program used to be called MyHouse** (until 7 November 2026). Entries below that say *Mirto* for
> dates before then are not a mistake: the name was changed throughout rather than left half-and-half.

## [0.6.0] – 2026-12-22

### Found by using it

Four days with the library open on the screen. Every entry below starts with something Marco saw
and could not explain, and in three cases out of four the thing that was broken was not the one
that looked broken.

- **The library reads what Mirto already knows, instead of asking the node again.** Marco, looking
  at a window with one category out of three: *"the action library lives in Mirto, why are you
  talking about the node? did you even look at the code?"* He was right. The ready-made actions are
  built by Mirto; what is needed from the node is **which commands it has**, and the engine already
  holds that — it reads it when the node announces itself and re-reads it when it changes. The
  settings window was not using it: it kept a copy of its own, requested from the node on every
  opening, and until that copy arrived it threw the whole node away with a `continue`. The first
  opening after a restart always came before the answer, so the burglar alarm, the doorbell, the
  deterrents and the prank were simply not there.
  Measured before changing anything, instead of assumed: with the commands alone and **no**
  speakers, all six proposals come out. The outputs choose which speaker to use, not whether an
  entry exists — that `continue` was not protecting anything. A guardian now requires whoever
  builds the library to ask the engine, and it runs in the container rather than only on the Mac.
- **"I already have this one" is decided by one key, in one place.** With *Christmas is coming*
  installed, the **doorbell** disappeared from the library. Two places were deciding whether two
  actions are the same thing, with two different keys: the library looked at command, kind, when,
  sounds and targets; the already-imported filter looked only at command and when. `audio_generato|
  sempre` is shared by the doorbell, Christmas and the portable doorbell — and `dissuasore|sempre`
  by all three deterrents, so importing one would have made the other two vanish, with nobody ever
  noticing, because an entry that disappears leaves no trace. It was never two defects: it was one
  table written twice.
- **What you already have is shown switched off, not hidden.** Marco: *"in the pranks you have to
  allow for christmas to exist and to say it is already installed"*. Whoever looked for *Christmas
  is coming* and did not find it could not tell whether they had already taken it or Mirto does not
  have it — two very different things that an absence does not distinguish. The same now goes for
  the sound alerts, which filtered the same way: two categories of one window behaving in two ways
  are not learned, they are guessed.
  The first attempt gave those entries no checkbox at all, reasoning that a box you cannot click
  should not be there. The result was worse than the problem: with no box the text started further
  left than every other row, and it read as a misaligned line rather than as something you have.
  They now carry a **ticked** and dimmed box, and the import skips them — what is *shown* and what
  is *taken* are two different questions, and a test demands exactly that, in the state where the
  defect would be born.
- **The checkboxes in lists and trees are Mirto's own.** Marco: *"the checkboxes are hard to see and
  not aligned with the text, you lose track of what the checkbox refers to"*. The stylesheet gave
  big blue boxes to `QCheckBox`, and a tree is not a QCheckBox: its boxes are sub-elements of the
  view, and they were the only ones in Mirto still drawn by Qt — small, dark, borderless. They now
  have the size and colours of every other box, sit at the **top left** because an entry here is two
  lines tall and a box centred between them says nothing about which one it belongs to, and are
  22px rather than 18 for the same reason. One rule was missing too: on a ticked **and** disabled
  box the disabled rule won, and it would have drawn an empty grey box — the opposite of what it
  means.
- **A node that is not answering says so, and "I haven't read it yet" is not "it is not answering".**
  The library can be short of two categories out of three for a good reason, and it used to be
  short in silence. The warning existed and had become unreachable: it fired only when the list was
  empty, and since the sound alerts are always in it, the list is never empty. There are two
  warnings now — red for a node that has been asked and is silent, neutral for one still being
  read — and which of the two it is comes from the engine's own `node_online`, the same fact the
  Nodes page shows, rather than from a cache that is empty for both reasons.
- **The deterrent's kind no longer names who it is aimed at.** It read "Deterrent (birds and
  animals)", and a prank uses that output to play a joke **on a person**: under "Actions triggered
  by recognising people" you could read a line that contradicted itself. Who it is for is said by
  the "for: …" beside it, which is the only place where it is true case by case.
- Three buttons on every row of the action tree used to open the **first** action in the list.
  `clicked` carries an argument, and a `lambda k=i:` receives it in place of `k`, so `k` became
  `False`, which is zero. The rest of the program had been writing `_c=False` in seventeen places;
  this one was copied from the cards, where the signal is one of ours and carries nothing. A
  guardian now catches it, and the code was changed so the guardian can see it.

## [Unreleased]

- **The action library is grouped by what *starts* an action, not by what it does.** Marco, looking
  at his own screen: *"Sound alerts: you can't tell what's inside it."* It was one row holding three
  sounds — glass, siren, screams — and you found out which only by importing it. The library had
  already been turned once, on 26 October, from node commands to purposes; this turns it on the same
  axis again, to **what sets it off**, which is the question you have when you open it.
  Three branches that expand: **sounds** (one entry per recognisable sound, ten of them),
  **people** (burglar alarm, doorbell, portable doorbell, Christmas is coming, *switch something on
  at home*, prank) and **animals** (three separate deterrents — cats, dogs, birds — where there used
  to be one that arrived aimed at pigeons; whoever wanted it for the neighbour's cat had to import
  it, open it, remove the birds and tick the cat, which is the work they came to the library to
  avoid).
  One entry per sound **reverses the decision of 7 December**, and the reason is the context rather
  than taste: that day the library was flat, and twelve rows in a row were twelve rows to read.
  Inside a branch that expands they are not, and the cost of the single row had shown itself. Apart
  they can also be switched off one at a time. The smoke alarm stays the only one that jumps the
  alert silence, because that is a field of the step, not of the target.
  **Switch something on at home** hands over the trigger — a person, house open, one step — and
  leaves the device to be attached; it is born switched off, because an action that is on and does
  nothing is worse than one that is off. It is only offered where a smart home is configured: a test
  that already existed rejected the first version, which offered it everywhere.
- **The action list is a tree: device, then type, then the actions.** Marco: *"group them by the node
  they belong to, with a tree that expands on the devices to show the categories and the actions
  underneath, with their state and their buttons."* In a flat list they read fine while there were
  four of them; the question in front of that screen is almost always *what does this node do*, not
  *how many actions do I have*. An action that touches two devices appears under both — asking which
  one it belongs to has no answer.
- **A doorbell stays silent while the house is armed, when there is only one node.** With a single
  speaker the burglar alarm comes first: a chime where the siren should be confuses whoever hears it
  and whoever gets the alert — the same defect as the prank of 26 October. With two or more nodes it
  keeps ringing, because the speaker doing the doorbell is not the one doing the alarm. Being
  silenced does not eat its daily count.

## [0.5.0] – 2026-12-19

### Found by using it

A week of running 0.4.0 on a real house. Every entry below starts with something that did not work
when Marco needed it, and most of them had been broken for longer than anyone had noticed.

- **The SmartHome settings page keeps its configuration under the checkbox.** It used to open with
  the broker, the search button, the device lists and the explanations all in view, to everyone —
  including the many who do not use home automation and had to understand a page full of settings
  before being able to say "not for me". Unticking hides, it does not undo: the broker address
  stays where it was and adopted devices stay adopted.
- **The audio in the node's recordings no longer drifts away until it is gone.** Marco, 19 December:
  *"the video that arrives on Telegram has no audio."* Measured along the whole chain, stage by
  stage: the stream the node publishes **did** contain the audio, but with its timestamps 36 seconds
  *behind* the video, and MediaMTX's fmp4 recorder discards whatever falls before the start of the
  file. The segments were written with the track announced and not one sample in it; Mirto copied
  them faithfully and cut mute clips, with nothing to notice it by.
  36 seconds out of 367,588 — the muxer had been up for four days — is 98 parts per million: the
  difference in speed between the camera's crystal, which timestamps the video, and the system
  clock, which timestamps the audio. Neither is wrong; they are simply not the same clock.
  `aresample=async` now resamples the audio just enough to **chase** the video's timing, instead of
  letting it run away. Underneath it, the recorder watches **the product**, not the symptom: every
  ten minutes it decodes the last closed segment, and if the announced track turns out to be empty it
  has the muxer start over. That net is not pinned to the cause, because three diagnoses were thrown
  out by testing them that day — it was not the clip assembly, not the muxer's command, not the
  microphone dropping chunks. A net pinned to a cause only holds while the cause stays the same.
  That net bit back the same afternoon, and the fix is part of this entry: it judged a **stub** —
  the few tenths of a second MediaMTX leaves behind whenever it is restarted — as mute, restarted a
  muxer that was working, recording fell back to the path without the microphone, and the clips went
  silent again. It now measures the video's **duration**, not the file's size (a low-bitrate camera
  writes minute-long segments smaller than a good camera's stub, and a size threshold would have
  switched the net off exactly where it is needed), requires two mute verdicts ten minutes apart
  before touching anything, and leaves a newborn muxer alone. The reason it slipped through: every
  test of the loop replaced the verdict with a fake, so the real judgement — the one that meets real
  files — was tested nowhere. It now faces files built on purpose: full, announced-but-empty, no
  track at all, a restart stub, and an unreadable file.
  Two things that kept everyone calm for four days are gone too: ffmpeg's complaints are now read
  **while it is still running** (they used to be read only once it died, and this one never died —
  a pipe that fills also blocks whoever writes to it), and "mute segments" is now something the node
  can say out loud in its status, instead of a state that existed where nobody could see it.
- **Closing Mirto no longer claims the cameras go dark when a node holds the archive.** It used to
  say "cameras stay off until you reopen it" to everybody. With a node recording on its own, that
  is false twice over: closing Mirto stops the alerts and the actions, not the recording — and the
  lie was aimed at exactly the person who had done the most important thing. Now the farewell names
  the cameras that keep going, and says the videos will be there on reopening. Whoever records on
  the Mac still gets the old warning, because for them it is true.
  The question it asks is "is the node recording?", not "whose archive is it?" — the first version
  asked the latter and Marco threw it out the same afternoon, looking at his own screen: *"if the
  node is recording, it's wrong."* Whose archive it is, is a **decision** about who should record
  first, and at that moment it said "the Mac" while the Mac's recorder had been stuck for days and
  the node was writing a segment a minute. A node with recording on writes its segments **always**,
  even while the Mac holds the archive; closing Mirto does not stop it. A node that has not said so
  does not count as a yes: promising that a camera keeps recording is a promise someone leans on
  while leaving the house.
- **The audio file sent by Telegram carries its date**, in the same format as a clip. A video and a
  sound arriving in the same chat without the time are indistinguishable the next day, and most of
  the meaning of a noise is in the when.

- **The mirror now looks back as far as the node actually keeps, not a fixed three hours.** Marco
  deliberately shut the laptop for a night to test the recovery, and in the morning the night was
  missing: the mirror only ever asked the node for the last three hours, so anything older was
  never requested again — a hole that could never be filled. The window is now the node's own
  retention (77 hours on his stick), bounded by when that node started holding the archive. On the
  17th this pulled back 770 minutes — twelve hours and fifty minutes of video that existed only on
  the node — in a little over an hour, oldest hours last: 1317 segments, and the empty nights
  filled in.
- **A downloaded segment now carries the time of the minute it contains, not the time it was
  downloaded.** The archive works out where a recording ends from the file's modification time, so
  a copied file stamped with its download time quietly disabled that check, and coverage could not
  be trusted.
- **An alternative node address is opened with the credentials of the normal stream.** Without
  them the node answered 401, and MediaMTX says 401 both for "not authorised" and for "no such
  path" — so the log looked like a password problem when it was an address problem.

- **`/clip` on Telegram now asks the node for the minutes the local copy does not have yet, and
  never refuses outright.** Marco: *"video and audio have never worked when I was out of the
  house"*. Video had nothing to do with being out of the house either. His camera is recorded by
  the node and **copied** to the Mac, and a copy always lags by minutes — on the evening of the
  18th it was ten minutes behind. `/clip 30` asked for the last thirty seconds, which a copy never
  has, and answered "not recording right now": true and useless, while the camera was recording
  perfectly a metre away. The command now tops up from the node (the same path *Review* has always
  used to open a minute that is only on the node, and which can fetch even the segment still being
  written), and whatever it does send carries its age in the caption. Refusing was the worst
  answer: somebody asking for video from outside wants to see, not to be right.

- **`/ascolta` on Telegram now uses the node that actually has the microphone.** Marco: *"video and
  audio have never worked when I was out of the house"*. Audio had nothing to do with being out of
  the house: the command looked for an enabled action of kind "audio", he had twelve actions and
  none of that kind, so it answered "Audio not available" **every time** — while Mirto was
  listening to that node's microphone at that very moment and saying so on the System page. An
  action is for making a node *do* something; listening to a microphone that is already there, and
  that the node declares, is not something to configure. The truth about which node has a
  microphone now lives in one place, the same one the sound listener uses. A node explicitly
  excluded from listening is still excluded: that is a choice about a microphone inside a home, and
  a command must not get around it.

- **The day's summary in *Review* has a line of its own.** It used to sit at the end of the button
  row, where it had to shorten to make room: with *Delete…* beside it, "77 hours · 4 min only on
  the node" read as "rs · 4 min only on the node". A number read half way is worse than no number,
  because it looks like a different number. The line now wraps instead of truncating, and hides
  itself when there is nothing to say, so it leaves no gap.

- **The fence editor writes in the picture which side is watched.** Marco drew a fence the wrong
  way round without noticing and said: *"you have to give clear messages"*. Dimming the outside is
  not a message — it reads just as easily as "this is the highlighted part". Now a label sits
  inside the fence ("Mirto looks here") and another on the dimmed part ("not watched"), and with no
  fence at all the picture says so too. The inside label is placed at the point farthest from every
  edge, not at the centroid: the centroid of an L-shaped or crescent fence falls *outside* it, and
  the label would have said the exact opposite of what it means. Labels are clamped inside the
  picture — anchored to a corner on the left, "not watched" used to run off the edge and read "ed".

- **The fence editor works on vertices you can grab, not a freehand stroke.** Marco, after trying
  the first version: *"the drawing is nearly impossible because the vertices can't be modified"*.
  A freehand stroke is either right on the first try or redrawn from scratch, and it leaves
  hundreds of points that can be neither seen nor grabbed. Four gestures now: click to place a
  point, drag a point to move it, drag an edge to insert one in the middle, right-click a point to
  remove it. The handles are drawn, because a vertex you can't see is one you don't know you can
  take. Right-click stops removing at three points, so a fence never vanishes without being asked
  to. Hit-testing is in screen pixels, not fence coordinates: on a 16:9 picture a normalised radius
  would be an ellipse, and a vertex would be easier to grab from the side than from above.

- **`/video` on Telegram now picks a camera that can actually produce a clip.** Marco had two
  cameras with recording switched on: the one that had been recording for days, and the Mac's own
  camera, switched on but stopped since 12 December. `/foto` picks the first camera that gives a
  frame, so it worked; `/clip` picked the first camera with the switch on — the stopped one — asked
  it "are you recording right now?", and it said no. Two different questions, and with two cameras
  they diverge. Checked against the facts before touching the code: running `segments_in`'s own
  arithmetic over the 3553 real segments for every second of two hours, the recording camera would
  have answered yes 100% of the time, so it was never the one refusing.
- **The refusal now says which camera.** It used to say "this camera is not recording right now" and
  not say which, which is why an afternoon went into wondering why a camera that was visibly
  recording claimed it wasn't — it wasn't that one. The refusal is also written to the log now: it
  wasn't, so the reason existed only inside the Telegram chat.
- Asking by name is still honoured even when that camera is stopped: somebody who writes
  `/video mac` wants to be told the Mac is stopped, not handed another camera's video.

- **You can now draw a fence on a camera's picture, and Mirto only looks inside it.** Marco put a
  camera up and wanted the gate watched, not the street that shares the frame with it. The fence is
  a **freehand polygon**, not a rectangle, because a driveway or a crooked gate does not fit in a
  rectangle without bringing half the road in with it; a person counts if their box merely
  **touches** it, so somebody half in and half out is in; and it governs the **motion detector**
  too, not just the AI — what moves outside does not even wake the recogniser, so branches and
  passing cars stop costing CPU. **Recording is untouched**: videos and event clips always contain
  the whole frame. The fence says where to *look*, not what to *keep*.
- Detections outside the fence are discarded **before** the confirmation window, not after:
  otherwise a person walking past in the street fills the window and takes the place of the one
  entering the garden a second later, and the event that matters arrives late or not at all.
- The fence is read **on every frame**, so a line you move is in force from the next frame, with no
  restart; saving it does not reopen the camera, which would be a few seconds' hole in the
  surveillance every time. Points are stored normalised (0–1), so a fence drawn on a small preview
  still holds at full resolution and survives a change of resolution. Fewer than three points is no
  fence at all and means *watch everything* — a half-erased fence can never blind a camera.

- **A computer now copies a node's recordings instead of pulling its live stream.** The second copy
  that makes Mirto worth having without a cloud — steal the node and the video is on the computer,
  steal the computer and it is on the node — was built by recording the node's **live stream** over
  the house Wi-Fi, 24 hours a day. On a weak link that breaks every two minutes, and trying to make
  the video *smaller* instead broke the node's encoder outright. The answer was in the question
  Marco asked that evening: the node already writes those minutes to its own disk, so copy the
  **files**. A live stream must be punctual; a copy only has to be complete eventually — it slows
  down and resumes instead of snapping, recovers a gap instead of losing it, and asks the camera's
  encoder for nothing at all. The link does not need to be fast, it needs to be fast *on average*:
  1.5 Mbit/s of video over a link that measured 45 is 3% of it. And what lands on the computer is
  **full quality**, not the 640×360 the small stream would have given.
- It needed no new concept, which is how you know it was the right shape: the node names its
  segments `%Y%m%d-%H%M%S` and the computer's own recordings use exactly that name, and segments are
  discovered *from the filenames in a folder*. Written into the camera's folder, a node's segment
  simply **is** a local recording — counted against disk usage, pruned by the retention you set,
  visible on the timeline, cut by the export. What it was missing was that the existing downloader
  wrote into a **cache** pruned after two days, so the second copy quietly deleted itself; and that
  nothing ever ran it except a person scrubbing a timeline.
- The rules it follows, each one from a defect: it runs in its own thread, because a download over a
  bad link takes minutes and the heartbeat it would otherwise sit in is where the health warnings
  live — Mirto would fall silent about its own faults while copying. It keeps a mark of how far it
  got, so it never re-downloads what the retention just deleted (and never asks the node for minutes
  it already has). It leaves alone the segment the node is still writing, because a truncated file in
  an archive stays truncated forever. It stops when the disk is nearly full, rather than making the
  cleanup delete older recordings to make room for it. It respects the recording switch, because a
  switch that doesn't switch off isn't one. And it only copies for cameras set to «record
  everything»: with «event clips only» you asked *not* to keep a continuous archive here.
- **…and what the node knows about its Wi-Fi now reaches the screen.** Band, antenna, noise and SNR
  were measured every minute and lived only in the node's own log — on screen you got «Wi-Fi
  «Home» · 47%», which is the half that doesn't explain anything. The band is the single strongest
  thing we learned in a day of chasing dropouts (every one of 184 lost minutes on 2.4 GHz, none on
  5 GHz, with the router moving the node between them under one network name), and the antenna
  identifies *which* access point — a laptop had silently moved onto a repeater's radio, same name,
  different radio, which would explain twenty minutes of silence while staying invisible. The
  network line now reads «Wi-Fi «Home» · 5 GHz · signal 47% · router at 2 ms», and the node's status
  has a **Radio** row with the frequency, the access point, the noise and the SNR. On a node on
  cable no band is shown, because naming one for a wired link points you somewhere there is nothing
  to find; and where the radio cannot report noise, that half stays empty — a zero would read as a
  destroyed channel, which is the opposite of the truth.

## [0.4.0] – 2026-12-12

### Found by using it

The first things that came out of running 0.3.0 on a real house, not on a test bench.

- **A node that dies at night can now say why.** Raspberry Pi OS keeps the system log in memory and throws
  it away at every boot. On the night of 6 December the node here vanished from the network at 01:45 and
  came back at 08:44 only because someone power-cycled it — seven hours — and when we went to read what had
  happened there was nothing: `journalctl --list-boots` showed a single boot, the one after. The installer
  now sets `Storage=persistent`, so the logs survive a reboot. It is worse on a device you hand to someone
  else: when a tester's node dies, the first thing you ask for is the log, and you would find out together
  that it does not exist.
- **With a low ceiling, deliberately.** journald would take up to 10% of the disk — six gigabytes on a 64 GB
  card — and every write wears the microSD, which is exactly what you suspect when a node stops answering.
  Capped at 200 MB, rotated in 20 MB files, kept a month: weeks of a quiet node, and a bounded cost.
- It goes in `install.sh` rather than in the first-boot script, so nodes already in the field get it at their
  next update instead of only new cards. Node 0.12.2.
- **…and the log has to be on disk before the night it is wanted.** `Storage=persistent` went in on
  6 December at 13:14, and the night after was lost just the same: restarting journald does not move the
  running boot's log out of `/run/log/journal`, so on-disk logs begin at the *next* boot. Two nights
  investigated, two nights without a record. The installer now asks for the flush, so a node updated at
  one in the afternoon can account for that same night — which matters most on a tester's node, where the
  update and the fault to explain are usually the same day.
- **A node that drops off the network now puts itself back.** Mirto's own log tells what the node's could
  not: on the evening of 5 December the node left and rejoined the network about ten times, coming back on
  its own seven times out of ten, and the drop at 01:45 is simply the one it never recovered from. So it
  was alive and off the air, not crashed. The cause outside the node is worth chasing — the computer
  watching it may be asleep, the house router may stutter — but it does not change whose job this is:
  **getting back on the network is the node's**. Nobody climbs a ladder to reboot a camera. A guard now
  runs every minute and climbs: re-associate the radio after 3 minutes without the router, restart the
  network manager after 6, reboot the node after 10 — and never more than one reboot an hour, because if
  it is the house router that is off, rebooting every ten minutes does not switch it back on and only
  wears the card while the house has no camera.
- **The settings pages lost their styling twice, and both times for the same reason.** Marco, 6
  December: *«you've lost the styles again»*. When the window is shorter than a page's content, Qt does
  not clip — it distributes the height it has, and the boxes overlap and eat each other's borders. All
  nine tabs now scroll, and three pages that had built a scroll area of their own are down to one
  scrollbar: two nested ones meant two bars and a page that moved in jerks. A guardian asks the source
  for the tabs rather than a list, so a tenth page cannot be added without scrolling.
- **The guide moved onto the fields, and the box stayed where it was the only instruction.** Marco, 6
  December: *«the guide takes up too many rows and should be handled with tooltips on the labels and
  just a pointer at the bottom of the page»*; on the 7th, after seeing it: *«ok I've seen Generale and
  it works»*. Reading the ten boxes one by one turned up two families, not one: three explained
  **fields** (Recording, AI ▸ Cameras, the other-categories window) and seven are **procedures** that
  start from an empty list — Telegram («open @BotFather, /newbot, copy the token…»), Email, SMS,
  Schedule, Presence, Nodes, SmartHome. On those the box is the only instruction there is, and turning
  it into tooltips would hide it from exactly the person reading it. So: the tooltip where there is a
  knob to understand, the box where there is something to do in order — and guardians on both halves,
  because either one quietly turning into the other is a thing nobody would notice.
- **A table instead of five paragraphs on the Actions page**, and the texts read again by someone who
  did not write the program. Marco, 8 December: *«the actions page has a description at the top that
  takes up too much room, condense it into a nice informative table»* and *«read the texts again,
  they only make sense to us who developed it»*. To find out whether the doorbell rings with the house
  open you had to read all five paragraphs and hold them in your head at once; in columns the answer
  is one column away. «No usage limit» became «no limits: if someone is in the house, it has to
  sound»; «the node imposes its limits» became «the device that sounds decides, not Mirto».
- **One row per group in the AI grid.** Marco, 8 December: *«put the various objects on one row, Bear
  for instance»*. Six fixed columns left «Bear» alone on a row of its own and split the objects in
  two: half-rows that look like a layout mistake, because they are one. The longest group decides the
  columns now, so a category learned tomorrow brings its own.
- **One line of that broke two things, and every test was green.** The small-stream branch landed
  inside `_copy_once` carrying `indirizzo = piccolo`, and `indirizzo` is not what says *what to record*:
  it is what the loop below compares against `source.info.url` to ask «has the camera changed address?»
  — and that stays the big stream. With the small one written into it the comparison never matched, so
  the recorder believed it was facing a camera that changed address every single time, restarted, and
  started over. In Marco's log: «started» and «stopped» every forty seconds, and **zero files written in
  forty minutes** — while all that reopening of RTSP sessions on a thin link is most likely why the live
  view went dark too. The same insertion also swallowed the audio branch's own `-map 0:a:0?`, so asking
  for the audio stream no longer mapped any audio.
  The tests written for that change were all green: they checked `_url_piccolo()` and the *order of the
  lines in the source*. **None of them built the command that is actually handed to ffmpeg**, and that
  is exactly where the defect was. There is now one that runs `_copy_once` for real and captures the
  command, for all three cases; both shipped defects turn it red.
- **And the Mac now records that small stream instead of the big one** (node API 1.15). The node
  *declares* the small path next to the camera; Mirto copies it and never composes it, because a path
  built on this side would be a second place saying the same thing, and the day the node renamed it the
  recording would point at an address that is plausible and mute. One thing it does not do: override
  somebody's explicit choice. If a node is publishing the microphone alongside the video — off by
  default, turned on per node by a person — that stream wins over the small one. We pick the small
  stream to make a recording fit a thin link; a human picked the audio. Taking the audio away to save
  bandwidth, without saying so, is how you teach someone to stop trusting the program.
  A test caught a defect in this on the first run: `x if basso else y or "/"` binds the `or` to the
  wrong branch, so a node without a small stream produced `rtsp://host:8554/None` — an address that
  looks right and answers nothing.
- **Mirto no longer keeps its own faults to itself.** Marco, 12 December, after a whole night: the
  recording of one camera had been broken for **eight hours** and had restarted twenty-six times. Mirto
  knew every single time, and every single time it said nothing — the warning went through
  `notify_text`, and the alarm was off: `Sistema disinserito: avviso non inviato (⚠️ Registrazione di
  Porta ferma…)`. The gate makes sense for «someone is at the door»: at home with the alarm off, nobody
  wants a message for every person who walks past. It makes no sense for «I am not recording». Two
  different categories pushed down one channel, and the day you arm the system and need the footage,
  there is none and nobody told you: **a surveillance program that hides its own faults is worse than
  one that doesn't detect them**, because silence reads as «all fine». There is now a health channel
  that never looks at the armed state — camera unreachable, node not answering, recording stopped, disk
  full, and «somebody else paired with your node», which with the alarm off matters *more*, not less.
  With a brake, because removing the gate alone would have been the usual remedy turning into the
  fault: that same day the camera went offline and back 71 times, and seventy-one messages teach you
  not to read messages. The same fault speaks once a quarter of an hour — and a test keeps that quarter
  of an hour from quietly becoming eleven days, which would be the same defect wearing a number instead
  of a gate.
- **The retry that never backed off was wrong by four seconds.** `if time.monotonic() - t0 > 120:
  backoff = 2.0` — an attempt that lasted more than two minutes counted as healthy and reset the wait.
  In the log, the attempts lasted **124 seconds**: MediaMTX drops a slow reader shortly after two
  minutes. So every attempt qualified as a success, the wait went back to two seconds, and the loop
  hammered for eight hours — and each hammer-blow refilled the very channel that was causing the
  failure. The ladder was there and never climbed a single rung, which is what makes it worth writing
  down: nothing looked wrong in the code. An attempt now counts as healthy only if it lasts ten
  minutes, and after five short attempts in a row the recording **gives up and says so**, retrying
  every quarter of an hour instead of every two seconds. The decision is a pure function, so it is
  tested exactly instead of running a loop and hoping about timing; one test replays those eight hours
  and counts the restarts — about 140 before, under 60 now.
- **The queue that threw the reader out.** `writeQueueSize` was the default 512, and when it fills
  MediaMTX does not slow down: it **disconnects the reader**. That was the thread: queue full → reader
  dropped → ffmpeg sees the end of the stream and exits with code 0 → Mirto restarts it two seconds
  later → again, every two minutes, 113 sessions an hour, 2,500 «reader is too slow» an hour and 171 MB
  of warnings on the node. A bigger queue absorbs the hiccups instead of ejecting whoever is reading.
- **A small second stream from the node's camera, for the Wi-Fi that can't carry the big one.** The
  node keeps recording full quality to its own disk, where the camera hangs off a ribbon cable and no
  radio is in the path; the Mac records this one, which fits any link. Both copies that R5 promised are
  kept — steal the Mac and the video is on the Raspberry, steal the Raspberry and the clips are on the
  Mac — without filling the channel. The sensor's own ISP produces it, so there is no transcoding and no
  extra CPU, and it is `hardwareH264` rather than M-JPEG, which is what `auto` means for a secondary
  stream and which weighs *more* than H.264, not less. The shape of the config was not guessed: MediaMTX
  itself was asked, on the real node, and answered that a second path with `rpiCameraSecondary: true`
  is valid while `rpiCameraSecondary*` keys on the primary path are an «unknown field».
- **And the installer now has the config validated before it goes into the house.** A wrong key means
  MediaMTX doesn't start, which means the camera is off — and you'd find out because you can't see
  anything, possibly the next day. The check reads MediaMTX's own sentence rather than its exit code,
  because a rejected config came back with exit code 0.
- **Signal alone is half a measurement, and on 12 December it was the half that didn't matter.** The node
  lost its router for 190 minutes out of 656, and the signal during those minutes was *identical* to the
  good ones: −74.5 dBm against −74.4, median −75 either way. A warning built on dBm — the one proposed on
  9 December — would have said nothing all night. Signal says how loudly the router is heard, not how free
  the air is to answer it. The beat now carries the noise floor and the gap between the two, which is the
  number that actually predicts whether packets get through: `rumore=-92 dBm snr=18` means a clear channel,
  so if packets are dropping it is our own video; `rumore=-80 dBm snr=5` means someone else is sitting on
  the channel. Marco, looking at those holes: *«could it be thieves in the area with a jammer?»* — the
  right question to ask of a surveillance product, and a jammer raises the noise without touching the
  signal, so it was a question our beat could neither confirm nor deny. Now it can. Read with
  `survey dump` and never `scan`: a scan leaves the channel to walk all of them, and doing that every
  minute would mean creating the very hole we are looking for — a remedy must not be able to become the
  fault, and neither must a measurement.
- **What the Mac leaves lying around is not a sound.** In the sound library on Marco's node, the
  evening of 9 December: a sound called `__natale` that nobody put there — sitting next to his son's
  piano, marked as *ours*, and therefore impossible to remove. It was the Mac's `tar`: for a file with
  extended attributes it ships a `._name.wav` next to it, the AppleDouble holding what a plain tar
  can't carry. It isn't a WAV — the node's own log said «file does not start with RIFF id» — but
  `glob("*.wav")` picks it up, because unlike the shell, pathlib's `*` matches names starting with a
  dot, and `nome_di_suono()` turned it into a plausible name. Fixed at three gates: the transfer no
  longer ships them (`COPYFILE_DISABLE=1`), the installer no longer installs them, and the node
  discards them itself — **a file whose name starts with a dot is not a sound**, whoever left it
  there. The rule now lives in one place (`file_di_libreria`): it was a `glob` written in two, and the
  two of them got it wrong together. It could only be seen on real hardware, since that file doesn't
  exist in the repository — it is born during the transfer.
- **An update that doesn't update the guard hasn't updated it.** After a node update that went
  through — the din-don arrived, the junk sound was gone — the guard was still beating the old line,
  without `nome=` or `porta8443=`. `enable --now` starts a unit that is stopped and leaves a running
  one alone, and the guard is a `while` loop inside a bash: the new script was on disk while the old
  one kept running in memory, and would have until the node next rebooted. Installed and switched
  off is the worst way for a fix to exist, because the log simply looks like a node that's fine. The
  installer now restarts it.
- **An update you can only narrate can't be checked.** Marco ran the node update, wrote «done», and
  nothing had arrived: the din-don was missing and the guard was still beating the old line. There was
  no way to find out where it had stopped, because everything that happened had scrolled past in the
  Terminal and was gone — while the guard's own check has been leaving a file since 7 December, and a
  file can be read afterwards. The update now transcribes itself into `privato/`, with `script` rather
  than a pipe so the password prompt still works, and it ends by writing down what the node actually
  looks like: version, every sound with its length, the services, who is listening on which port, the
  last beats of the guard. Asking «did it work?» and being told «done» is not an answer about a
  machine; a file is.
- **A doorbell that follows you around the house.** Marco, 9 December: *«I want a doorbell action in
  the library too, but playing from the Bluetooth speaker, because it's portable»*. The reason is in
  that last word: a wired speaker stays where it's plugged in, a Bluetooth one goes to the kitchen or
  the garden with you, and a bell that follows whoever is at home is **a different purpose**, not a
  setting on the same one. So it's an entry of its own in the library, not a checkbox on the old
  doorbell. The node and Mirto could already play from a chosen speaker — that's been in since
  24 October, and the step dialog has had the «Which speaker» dropdown ever since. What was missing
  was the library knowing how to do it by itself instead of leaving it to be set by hand on each node.
  The entry appears **only on a node that has a Bluetooth speaker**: a requested output never falls
  back, so on a node without one the bell would simply not ring, which for a doorbell is the worst
  possible failure — it says nothing, and whoever imported it finds out the day somebody comes to the
  door. And the speaker's key is copied from what the node declares rather than composed here,
  because an address written in two places becomes two addresses the day a new speaker is paired.
- **A din-don the node composes itself.** Asked for in the same breath, with a link to a video. That
  file can't be shipped — it's someone else's, and a sound that lands on *every* node is distribution
  in every sense, which is why `node/suoni/README.md` has a «whose is it» column. Half of it already
  existed: `chime_pcm()` has played two notes since 17 October, but it's the **test** chime for the
  audio output — two bare sine waves whose job is to tell you *whether* the speaker works. A doorbell
  is a struck piece of metal, and three things make it recognizable that a sine wave hasn't:
  inharmonic partials (1 · 2.76 · 5.40 · 8.93, the same ratio as the Christmas bell — it's what tells
  a bell from a flute), the high ones dying **before** the fundamental as they do in struck metal, and
  the second note starting while the first is still ringing. Two notes in a row are a lift chime;
  overlapping, they're a din-don. E–C, a falling major third: the house doorbell of half the world,
  and it falls, which is why it doesn't read as an alarm.
- **The first version of it was wrong, and a test found it, not an ear.** The tails were twice as
  long and the sound barely decayed: at 0.4 s it was still at 74% of its peak. The cause wasn't the
  notes but the level — with long tails the tail is almost the whole sound, so the average energy
  drops, the gain that matches it to the other generated sounds rises, and the soft limiter flattens
  the attacks right into the tail. What came out was a drone with two bumps. Every other test was
  green (right length, not silence, level in line with the others); the only one that caught it is the
  one that looks at the **shape** of the envelope. Shortened, the ding falls to half before the dong
  arrives.
- **The library row no longer claims seconds for a sound that plays once.** It said «60 s» for the
  Christmas action too — the default of a key that action doesn't even have, so the row showed a
  number nobody would ever execute. Same confusion between duration and repetitions that cut the
  melody short on 6 December, this time dressed up as a label. And the row now says **which speaker**
  when the action picks one: without that, two library entries differing *only* in the speaker showed
  two identical lines — the same reason «when it's armed» joined that row on 26 October.
- **One more test that would have aged.** The node's declared sound list was asserted against a
  hand-written array, so it went red the moment a sound was added — today, with the din-don. A test
  that breaks when the program grows teaches you to fix the test instead of reading it; it now asks
  `GENERATED_SOUNDS`, which is the truth, and so it holds for the sound somebody adds tomorrow.
- **A sound we ship has to be named after the one it replaces.** Marco, the evening of 9 December:
  *«are you sure it's playing the file I gave you? it doesn't sound like it to me»*. It wasn't. The
  morning's fix had put the piano recording in the right command, under the wrong **name**:
  `jingle_bells`, while the «🎄 Christmas is coming» action asks for the sound called `natale` — which
  the node synthesizes from a few lines of maths. Two different sounds living side by side. The file
  was there, it showed up in the list as ours, it reported the right length, and the action went on
  playing the synthesizer. Everything green, everything wrong, and half a day lost on a rename.
  The library loads **after** the synthesized sounds precisely so that a file can take a name's place;
  with a different name it takes nothing. Two tests now look at the library and the actions
  **together** — the one place where this defect could live, and the one place nothing was looking:
  every sound a shipped action asks for must exist on the node, and where we ship a file it must be
  the file that plays, not the maths. Both red against this morning's state.
- **A sound of the house is not a deterrent.** Marco, 9 December: *«I reopened Mirto but the Christmas
  sound in the action is still the old one»*. Not a cache to clear: the library had been hooked onto
  `load_sounds`, which is the **deterrent's** function and nothing else's — so the piano recording
  landed among the cries that scare birds, and the «🎄 Christmas is coming» action, which is a
  different command, was never even offered it. Wrong in both directions at once, and invisible:
  no test asked **which command** it ended up in, only that it existed. The two commands are not
  interchangeable, and the difference is not technical — a deterrent is never used at people and is
  governed by the node's limits, while generated audio is «sounds, not alarms». Library files go
  there now, a test holds it, and the settings page still lists them: whoever reads that page does
  not know which command holds a sound, and should not have to.
- **The guard was watching one half of itself, and on 8 December it was the wrong half.** For twenty
  minutes nothing could reach the node while the node saw the house router the whole time: its log
  for those twenty minutes reads `risponde=si buco=0min` — a guard calling a node healthy that nobody
  could call. Asking «do I get out?» cannot see a fault that is on this side of the radio. The guard
  now asks a second question every minute, **«can anyone find me and talk to me?»**: does my own
  `.local` name still resolve, and is anything listening on the door Mirto knocks at? When the router
  answers and one of those two says no, the same ladder climbs, but each remedy aimed at its own
  cause — restart what announces the name, or restart the node — and a reboot only after ten minutes,
  sharing the other ladder's memory so the two cannot make two reboots in one hour.
  The question I wanted to ask was «has anyone talked to me?», and it was a trap: at night the
  computer is off and nobody talks to the node for eight hours, so a remedy hung on silence would
  reboot the house every hour *precisely when all is well*. What the node measures is its own doors,
  which do not depend on who is at the other end. And it writes `-`, not `no`, where it had no way to
  ask: a guard that mistakes «I don't know» for «it's broken» is worse than no guard.
  And it holds its tongue while an install is running: `install.sh` stops the node and copies it over,
  so for a few minutes the door is shut *by design*, and restarting the node in the middle of that
  would bring up a half-copied node — the same shape of mistake as `device disconnect`. The installer
  lights a flag in `/run` and blows it out on its last line; the guard ignores a flag older than
  twenty minutes, so an install that dies halfway cannot silence it for good.
- **The beat now says which antenna, not just which network.** The evening of 8 December the Mac had
  put itself on the repeater's `_ext` network — same house, another radio — and with only the SSID in
  the log two different antennas write the same line, so a hop from one to the other, which would
  explain a twenty-minute hole, stays invisible. The BSSID says *which* antenna and the frequency says
  whether it was on the band that goes through walls or the one that does not.
- **A remedy must not be able to become the fault.** The guard re-associated the radio with `nmcli
  device disconnect` followed by `connect`. But `disconnect` puts the card into «manually
  disconnected», and in that state NetworkManager stops reconnecting on its own: if the `connect` that
  follows fails — because at that exact moment the router is being moved, say — the radio stays down by
  decision, not by fault, and stays there until someone lifts it. `nmcli connection up` on the active
  profile re-associates when it is up and connects when it is down, and can never leave the card in
  that state. Owned up to it on 8 December when Marco asked whether the update had broken something:
  it had not, but this was a risk taken and not mentioned.
- **The logs no longer need `sudo` to be read.** Marco, 8 December, after the fourth password of the
  day: *«I want to give you access to run these commands yourself»*. The short road is not more power,
  it is removing the `sudo` from where it was never needed: the journal is readable through membership
  of the `systemd-journal` group, which exists for exactly this. Every diagnosis of those three days
  went through a hand-typed password. The installer adds whoever installed the node — `$SUDO_USER`,
  not a name written here, which would be wrong on the first node installed by someone else.
- **The node's sound library can now hold files, not just mathematics.** Marco, 8 December, with his
  son at the piano: *«I want this to be the sound for Mirto, so we put it in the repo, I'm not
  uploading anything by hand, it's part of the library»*. Until then the «ours» sounds were only the
  ones the node composes for itself — no files, no licence to check, as `load_generated` says — and a
  sound recorded at home could only be uploaded by hand, node by node. A sound we want on every node
  is part of the program. So `node/suoni/` ships with the node, through all three roads at once (the
  installer, the public image, and the update Mirto sends), and its sounds read as «ours»: not yours
  to remove, because they come back with the next update — and the node says so in those words rather
  than a bare refusal.
- **And a shipped sound is a thing we distribute**, so two guardians that ask the folder rather than a
  list someone wrote: each file must fit what the node itself accepts from anyone else (30 seconds,
  2 MB, mono 22 kHz 16-bit — we do not get to be the exception), and each must be written down in
  `node/suoni/README.md` with who made it and under what right. The first sound in there is a 7.5 s
  piano «Jingle Bells»; its melody (Pierpont, 1857) is public domain and the recording is the
  family's, under the project's licence.
- **Eight sound-alert actions where there should have been two.** Moving the ten sound checkboxes into
  actions (6 December) was meant to convert once and then stop: the migration deleted the two old keys
  and bailed out if they were missing. But they also sat in the defaults, and defaults are merged into
  the file at every read — so `forget` removed them from the file and the next read found them again.
  The migration ran at every start: by the next morning the house's config held «Sound alerts», «(2)»,
  «(3)», «(4)» and four smoke alarms. The comment in the defaults promised the opposite («delete those
  actions and they will not come back tomorrow»), and nobody had tried a second start. **A default
  value cannot be the seed of a migration: there is no way to finish one.** The keys are out of the
  defaults, the migration is a migration again — once, for whoever has something to migrate — and the
  test now saves and reopens the file, because reopening is what brought the defaults back.
- **Two rows in the action library instead of ten.** Marco, 7 December: *«I'd like the audio alerts to
  all appear in one row, twelve rows for twelve similar events is pointless … can I pick more than one
  sound that fires the action? if so make only one row, it's one action made of several recognitions
  with the same output for all»*. He can: an action's targets are a list, and in the editor the sounds
  are a grid of checkboxes, each with its own threshold. So one row — glass, siren, screams, the three
  Mirto used to warn about — and the other six are a checkbox each, right there. The smoke alarm keeps
  a row of its own, and not out of pedantry: it is the only one that overrides the alert pause, and
  that is a field of the step, not of the target. In one row with the others, a barking dog would
  override the pause too — and a pause is what you ask for after a false alarm.
- **YAMNet was not credited anywhere**, and that is not cosmetics: its Apache 2.0 license asks for
  exactly that. Marco, 7 December: *«I'd like YAMNet to be credited, maybe in the AI tab?»*. It was in
  neither `NOTICE` nor `THIRD_PARTY_NOTICES.md` nor the interface — and with it the bird-species model
  and the two name lists that come with them were missing too: the credits listed YOLOX alone, the
  first model Mirto ever had, and the other three arrived later without passing through there. It is
  the typical defect of a hand-written list: not wrong, **old**. So the new guardian does not check
  three names someone thought of today — it asks `ASSETS`, the list of models Mirto downloads, and
  demands that each one be credited. Add a model and the test says it needs a credit.
- **The AI tab now says who recognises what**: images with YOLOX, sounds with YAMNet, 521 AudioSet
  sound types, and that neither the images nor the audio leave the computer. It sits above the
  sub-tabs rather than inside «Cameras», because it speaks for both models, as the tab's own name
  does — the sounds no longer have a page of their own to say it in.
- **A fresh install no longer has alerts nobody asked for.** Marco, 7 December, looking at the eight:
  *«I don't understand why they are all enabled … I'd like you to remove them and leave them in the
  library»*. The sound alerts used to come from two keys in the defaults, which is to say from nobody's
  decision: four alerts enabled and ten sounds listened for on a program just installed. Now a new
  install starts with none, and all ten sounds are in the action library a click away — and the
  microphone classifies nothing until an action asks for it.
- **The radio no longer goes to sleep**, which is the likeliest cause of all this: with power saving on,
  the Pi's Wi-Fi chip leaves the access point and sometimes does not come back. Right on a battery device,
  pointless on a node that lives on a wall socket. Turned off for every connection, including the ones the
  user creates later.
- **And the same guard writes the line that would have answered all of this in one night**: alive for how
  long, which radio, what signal, whether the router answers, and the supply's throttling flag. A quiet
  node writes nothing for hours, and a silence does not say whose it is.
- **The guard beats by itself rather than being woken by a timer**, because a log nobody can read is no
  use on the night it is needed. As a per-minute timer, systemd wrote three lines of its own at every
  firing — «Starting…», «Deactivated successfully», «Finished…» — which is 4,300 lines of noise a day
  against 1,400 useful ones. The first attempt to read the day, hours after shipping it, returned a
  screenful of systemd. A service that stays up and sleeps a minute writes only its own lines, and the
  installer turns off and removes the timer on nodes that already took it.
- **A sound event no longer photographs someone else's room.** A «broken glass» heard by the Mac's own
  microphone arrived with the video of the entrance camera, muted. The culprit was a fallback: *if no camera
  of this computer is on, any camera will do*. Both local cameras here were off, so the only one left was a
  node's — which is in another room by definition. Now only cameras of this computer are considered, and
  with none of them on there is simply no photo: the event still goes out, with the sound and without an
  image, and you can see at once that a camera is missing. Among several local cameras the choice now goes
  by id rather than by the order they happened to open.
- **This computer's hardware is turned on in one place.** The microphone used to live under *Settings → AI →
  Microphones* while the camera of the same computer was switched on from the home tab: two pieces of
  hardware, two places, one of them called «AI». The home tab is now **Cameras and microphones** and holds
  both, with a level meter in place of the preview — for a microphone, that *is* the preview. A node's
  microphones stay on the node.
- The settings window no longer writes that switch at all. It used to save it with whatever the checkbox
  held when the window was opened, so turning the microphone on from the home and then pressing *Save*
  silently turned it back off. A guardian now counts, with `ast`, who writes that key and insists it is one
  file.
- **A broker can be removed, not just switched off.** The broker card only appeared while the smart-home
  integration was *on*, so unticking it also made the only way of removing it disappear — address, user,
  password and adopted devices stayed written for ever. The card is now there whenever an address is set,
  greyed out and marked «not in use», with a **Forget** button. Forgetting unregisters Mirto from Home
  Assistant *while still connected*, then says goodbye, then closes, and only then clears everything: close
  first and the retained discovery messages stay on someone else's broker, where Home Assistant shows them
  as ghost entities that cannot be deleted from its own interface.
- Those removals are now published at QoS 1. They were sent and the socket was closed immediately after, and
  the broker's retained store stayed full: `publish()` returns when the bytes are on the socket, not when
  the broker has obeyed.
- **A list row no longer pushes its own buttons off screen.** A label that does not wrap asks Qt for the
  full width of its text; in a compact row that became the minimum width of the card, then of the window,
  and *Test · Edit · Delete* ended up past the edge — where it does not look cut off, it looks absent. The
  Actions list now puts the grey description under the title, and in any compact list the subtitle can
  shrink, with whatever does not fit kept in the tooltip.
- **New action** and **Action library** are no longer two grey buttons on a grey panel: filled for the one
  you press most, outlined for the other.
- **The «Tests» tab is gone, and every test button moved next to the knob it turns.** Three of its eight
  entries — Telegram, email, SMS — were *already* on their own page: that tab showed them twice. The
  criterion is one line, and following it to the end makes the tab disappear by itself: *a test sits where
  the knob it turns sits*. Asked for by name: «if the mail and Telegram settings are somewhere else, I want
  the test buttons there too — why did you separate them?»
- **An action that listens through blocks is actually heard.** The audio monitor read the old `targets`
  field to decide which sounds to watch for, so an action built with the new listening blocks — the ones
  whose position gives them their meaning — switched nothing on, and its sound was never recognised. It now
  reads the blocks, through the same conversion the rest of the program uses.
- **Which camera photographs a sound now sits with the microphone.** It was a dropdown in *Settings → AI →
  Microphones* called «Photo from camera», listing every camera including the nodes' — which are in another
  room by definition. A microphone sits in a room, and the room does not change from one action to the next:
  the choice belongs to the microphone, so it is on its own row in the home, and it is only asked when this
  computer has more than one camera on. A node's microphone has no such row at all: it photographs its own
  node's camera, because that is the same room.
- **The node's microphone has a box of its own.** «Audio» means *outputs* — jack, Bluetooth, USB — and a
  microphone is an input; it sat in there because it goes through the same sound card, which is a reason
  belonging to whoever wrote the window and not to whoever opens it. *Configuration* now has a **Microphone**
  box beside **Audio**: the same window, opened on the face you asked for, with the tab bar hidden when
  there is only one page. Every sentence in the program that pointed at the old address was redirected, in
  both guides too: a line that sends you to a knob that is not there is worse than no line at all.
- **«The router does not answer» no longer means two different things.** On 12 December the node's guard
  wrote `risponde=no` for 190 minutes, re-associated the radio, restarted the network manager and rebooted
  the machine twice. The router was answering the whole time: it took three seconds. The guard pinged with
  `-W 2`, so a router slower than two seconds was mute *by definition*, and the remedy fired on a link that
  worked. A remedy must not be able to become the fault — and this was worse, because the measurement said
  one thing for another. Nobody could notice, because the beat recorded a yes/no and never **how long**.
  The guard now waits five seconds and writes the milliseconds: `ping=3ms` is a healthy link, `ping=2964ms`
  is a link that will not carry video, `ping=-` is a real hole. Three different facts that a yes/no
  flattened into one, and the wrong one.
- **…and the number travels, so the program can say the cause instead of the symptom.** The same three
  seconds kept a camera offline for a whole day while everything that Mirto could see said the node was
  healthy: in the network, ports open, signal −74 dBm — identical to the minutes when it worked — and not a
  single packet lost. All Mirto could say was «no image», which is the symptom. The guard leaves its
  measurement in a file, the node reads it (it never pings from inside its own status, which would freeze
  the status for five seconds exactly when it is needed), and *Settings → Nodes* now shows «router at
  2964 ms» on the network row and raises the fault itself: a warning from 250 ms, an error from 1000 ms,
  with the remedy spelled out — a cable or a closer spot, and explicitly **not** a reboot, because no
  reboot straightens out latency and the guard had already proved that twice in one night. Node API 1.16.
  Signal and latency are two different measurements, and that day the only one that mattered was the second.
- **The small second stream is off: this hardware cannot encode twice.** It was decided and shipped the
  same day — a second MediaMTX path on the same camera, so a computer on a weak Wi-Fi could record
  something that fits the link while the node keeps full quality on its own disk. `mediamtx
  --validate-conf` said `configuration file is valid`, and it was: the shape was right. On the Raspberry
  it was not. From the minute that config went live, the node's log was
  `encoder_hardware_h264_encode(): ioctl(VIDIOC_QBUF) failed` — **600 lines out of 604 in sixty
  seconds** — and nobody could read the camera any more: not the computer, not the node's own recorder,
  which opened and closed a connection to itself every minute. Two hardware H.264 encodes from one
  sensor exhaust the encoder, and it does not fail at startup, it fails under a reader. Removing the
  path brought the camera back immediately. Validating a config checks its form, not what the hardware
  does with it; the feature now ships off, and turning it back on needs a mechanism that does not ask
  the sensor for a second hardware encode — plus a test that watches it run.
- **…and the node no longer promises a stream it does not serve.** This was the worse of the two
  defects. Which paths exist was decided in the config generator; whether to *tell* the computer about
  the small one was decided in another file, from a constant. When the first changed, the second kept
  saying «I have a small stream» — and MediaMTX answers **401 Unauthorized** for a path that does not
  exist, so as not to reveal which paths it has. So the recording gave up with «authorization failed»
  on what was a missing path, and that message sends you looking at credentials. One constant now
  decides both, read through its module rather than imported by value, because an import makes a copy
  and a copy is how the two drifted apart in the first place. The mechanism that lets the computer
  *forget* the small address when a node stops offering it already existed, correctly, and had no test
  at all — it has four now, including the two-step round this evening actually took.

### This computer can send an alert

The groundwork for moving the ten sound checkboxes out of *AI → Microphones* and into the actions,
where they belong. Nothing changes behaviour yet.

- **An action could not simply send an alert.** The engine wants a command and a device that carries
  it out, and the sound alerts travelled a road of their own, parallel to the actions. Now `alert` is
  a command like «siren», and the device that carries it out is *this computer* — the same shape a
  step on a smart bulb has had since 15 November, which goes to the broker rather than to a node. No
  new kind of block, deliberately: the chain that runs is read from the *steps*, so a block would
  have needed a step underneath it anyway, and two ways of saying the same thing never agree.
- **One place knows how to alert.** That code moved out of the sound handler into a function both
  callers use — not a copy that resembles it. The alert silence is checked there, because that is the
  only place that knows what alerting means; the caller only decides whether the thing is of
  interest.
- **«Even while alerts are paused» is now written on the step.** It used to be a configuration key
  with one value in it since forever — the smoke alarm — and the reason has not changed: you ask for
  a pause after a false alarm, not to stop finding out whether the house is on fire. Now you can read
  it in the action.
- **An action with no node was being thrown away.** Actions were kept only if their `node` field was
  among the known nodes — the last line that still believed an action belongs to a node. It never
  showed, because an action without a node could not be written. The rule is now: every node an
  action *names* must exist; one that names none is fine.
- **«Stop everything» would have silenced the alerts too**, for an hour, which today it does not do.
  That is a behaviour change nobody asked for, hidden inside a tidy-up. The distinction is now
  written down and tested: *Stop everything* stops what makes noise **in the house**, and a message
  on your phone makes none.
- **An alert read like a doorbell.** The row in the list said three false things about it: «Output or
  node sound» (it has no node), «60 s» (a message has no duration) and «also for: Broken glass» —
  which is not an «also», it is the only thing it exists for. There are now five kinds of action, with
  **📣 Alert** among them: «🔔 Doorbell and alerts» held two different things together because one of
  them could not yet be written. A doorbell rings **in the house**.
- The band above *Actions* built its labels with a hardcoded four, so the fifth kind would have been
  dropped by a `zip` **in silence**. How many there are is now read from the list.
- **The library proposes them.** It could only ever offer what a node declares it can do, because
  there was nothing else; listening and alerting is something this computer can do too. One entry per
  recognisable sound, belonging to no node, and a sound that already has an alert is not offered
  again.
- Saving an action from the window **lost four things** a step has gained since October: its device,
  «times» (exact repeats of a sound), its output, and «even while paused». The worst case is not the
  alert: an action of the entrance whose single step sounds in the garage came back without the
  garage, and the command would have gone to the entrance — the siren in the wrong room. Nobody had
  seen it because reproducing it takes two nodes.

### The sound checkboxes are actions now

Ten checkboxes in *AI → Microphones* used to decide which sounds send an alert, and the alert left by
a road of its own, parallel to the actions. You could not switch one off for an hour, limit it to a
time window, read it in the list, or find out why a broken glass alerts with the house unarmed. On
first start they become **two actions** — one for the ordinary sounds, one for the smoke alarm, which
is the only one that overrides the alert silence — and the old keys are deleted. Running it once and
deleting them is the whole point: two places that say the same thing never agree, and that is the
third time in two months.

- **The recogniser now listens for one reason.** It used to read the checkboxes *and* the actions,
  and each could lie on its own: a sound ticked with no action had its score computed for nobody,
  and a sound an action was waiting for but nobody had ticked was not computed at all — so that
  action never fired, with no error anywhere.
- **An alert no longer makes Mirto think it heard itself.** While a node is playing, recognised
  sounds are probably its own, so they are discarded; that check counted *every* running action, and
  an alert is a running action too. A recognised smoke alarm sent its alert, and the broken glass
  right after was thrown away as our own noise — a sound nobody heard, discarded because of a
  message on a phone. A test that already existed turned red the moment alerts became actions.
- **The *Microphones* page under *AI* is gone.** It emptied itself while its knobs went where they
  are used: the microphone switch moved to the home page with the cameras, a node's to its own box,
  the camera that takes the photo onto the microphone's row, and the ten sound checkboxes became
  actions. What was left was a page that explained — and keeping it for the live-confidence bench
  that does not exist yet is the same mistake we corrected this morning with the *Tests* tab, in the
  opposite direction: **a tab exists where there is a knob**, not where there will be one. The two
  useful sentences went to the microphone's switch instead, in the home page and in a node's box:
  what happens to the audio Mirto listens to, and who decides what a sound does. The first is a
  privacy statement, and removing a statement in silence is worse than never having written it.
- **«Even while alerts are paused» was lost by opening and closing a window.** The piece-editing
  window rebuilds a step from scratch out of its own fields, so anything it does not ask about was
  born at its default value. On 25 October that cost a group its grouping, and the fix copied two
  fields **by name**, with a note beside it saying this was not one field's oversight but the whole
  row of fields the window does not concern itself with. That note was right, which is exactly why
  listing them was not: the new field fell straight through, and with it the only safety rule an
  alert action carries. Both the code and the test now **derive** that row from the step itself
  rather than listing it. Found by CI on its first run on a work branch, through a test written on
  25 October that does not list the fields either.
- **A test can no longer ask the settings window for a field it has lost.** Removing a field left a
  test still naming it, and that test opens the window — so it is skipped where this code is
  written, because PySide6 cannot be installed there. It would have gone red on the next CI run. A
  static guardian now reads which fields the window really has and checks every one a test asks for,
  which is the one thing that can run in place of what cannot.

### Christmas is coming

- A new node sound, **natale**: the first phrase of *Jingle Bells* on a glockenspiel in G major, with a
  touch of room around it. Nothing is downloaded, linked or redistributed — the node composes its own
  sounds, and the tune itself is public domain (James Lord Pierpont, 1857; he died in 1893). Node 0.13.0.
- And a matching entry in the action library, which is the only one that picks its own sound: without the
  bells there is no Christmas, so on a node that does not have it the entry simply does not appear.

## [0.3.0] – 2026-12-03

### Your smart home, both ways

Mirto now sees the lights, plugs and sensors already on your **MQTT broker**, drives them, and reacts to
them — and, the other way round, tells the broker what is happening and announces itself so Home Assistant
finds it without anyone writing a line of YAML. Both halves are in this release; the three sections below
follow that order.

- **It finds the devices, you don't type topics.** Three ways, tried in that order: the generic announcement
  that ESPHome and friends publish; the language of the brand, recognised from what exists on the broker
  (Zigbee2MQTT answers on its own topics whether or not its Home Assistant option is on); and, for a device
  that does neither, listening to everything for a few seconds and letting you pick. Typing a topic by hand
  is the last resort, not the first step. *Settings → SmartHome.*
- **They are outputs in the actions.** A smart light goes into a chain exactly like a node's relay: *the
  camera sees the dog, the porch light comes on.* A light stays on until something turns it off, so Mirto
  keeps the time and turns it off — at the end of the step and on **Stop everything**, which otherwise would
  cancel the timer and leave the house lit.
- **A device changing state starts an action.** *The stairs light comes on, and the node's speaker plays a
  welcome.* Two things are deliberately not a change: what the broker replays when Mirto connects (learning
  that a light is on is not "the light came on"), and anything Mirto itself switched.
- **`/on` and `/off` on Telegram**, for your smart lights and for node outputs, which could not be commanded
  from Telegram at all before. `/on` by itself lists what there is, with each one's state: a command that
  switches something on never guesses its target.
- **The limits do not have a back door.** A siren switched on by hand uses the same three minutes every half
  hour as an action does; a deterrent stays capped at thirty seconds. A smart **plug** has no such cap,
  because a plug does not declare what you plugged into it — the guide says so rather than inventing one.
- **A fake smart house to develop against** (`python -m mirto --simulatore-smarthome`): a minimal broker, a
  window, and devices that behave like ESPHome, like Zigbee2MQTT, or like neither. No new dependency —
  the MQTT client is three hundred lines of our own code, so Mirto still installs without downloading
  anything.

### And Mirto tells the broker what is happening

The other direction, and the one Home Assistant cares about. **Off by default**, because what Mirto
publishes is readable by everything attached to that broker, and who is attached is the broker's
business, not Mirto's. *Settings → SmartHome → "Publish what happens on the broker".*

- **What it publishes**, under a `mirto/` branch of its own: whether it is running, whether it is armed,
  an event when one happens (which camera, what was recognised, how confident, when), and which camera is
  seeing something. With the house disarmed it publishes no events, exactly as it sends no alerts — the
  armed state it publishes always, because saying "I am disarmed" is precisely its job.
- **Frames are a second switch**, also off, and deliberately not the same one: a JPEG of your home on a
  shared board is a different kind of thing from the state of your alarm.
- **A camera does not stay "seeing something" forever.** A retained state does not switch itself off, so
  Mirto switches it off after half a minute; without that, Home Assistant would show one camera as busy
  from the first event until the next restart.
- **Two cameras whose names clean up to the same topic are reported, not silently renumbered** — a topic
  Mirto changes by itself is a topic nobody finds again.
- It says `offline` when it closes, and leaves a **will** with the broker so that a Mirto killed badly
  does not stay `online` for ever: a dead program sends no messages, but the broker can.

### And Home Assistant finds it on its own

The last piece: with publishing on, there is **nothing to configure in Home Assistant**. Mirto announces
itself over MQTT discovery and shows up under *Settings → Devices & services → MQTT* as a device called
"Mirto" — armed state, a motion sensor per camera, and each camera's picture if frames are on too.

- **Add or remove a camera and the announcement is redone**, so a new camera appears in Home Assistant
  without anyone touching it.
- **Renaming a camera changes the label and does not create a duplicate.** Mirto identifies its cameras
  by a code that never changes, so Home Assistant shows the new name on the same sensor, history intact.
  The same holds for switching Mirto's language: the labels are translated, the identities are not.
- **Its sensors go "unavailable" when Mirto is not running**, rather than sitting on their last value. A
  panel claiming "house armed" for a Mirto that stopped two days ago would be a lie, and a believable one.
- **Turning publishing off removes them.** The entities are deleted from Home Assistant instead of being
  left greyed out for ever — which is the part most programs skip, because what is left behind can only
  be cleared by digging through the broker with a command-line client. Mirto remembers what it published,
  **including which cameras**, so turning it off a month and a restart later still cleans up everything
  instead of orphaning every camera but the first.
- Nothing is published with publishing off, not even the announcement: a discovery message already says
  that this house has a Mirto, how many cameras it has and what they are called.
- Turning the whole smart-home connection off is the one case it cannot clean up on the spot — there is
  no broker left to say it to — so it keeps the memory and cleans up the day it reconnects. The guide
  says so, and says to untick publishing first if you want them gone now. Publishing and closing the
  socket an instant later loses the messages at QoS 0 (six times out of eight, measured), so the
  tempting version of this would have failed silently and burned the fallback with it.

What no test here can prove is that a **real** Home Assistant, on someone else's network, lists Mirto
among its devices. That is a manual check and it is still open; the prefix it listens on is assumed to
be the default `homeassistant`.

Both guides have a new chapter 13, and [`PRIVACY.md`](PRIVACY.md) says what a broker is, what Mirto puts
on it and what it does not.

## [0.2.0] – 2026-11-09

**The first public release.** Mirto watches the cameras your computer can already reach, decides on
your machine whether what moved is a person, and tells you on Telegram within seconds. Nothing is sent
anywhere to be looked at, and there is no account on anything of ours.

What is in this one, in short:

- **Cameras and detection**: built-in, USB and network cameras, found by themselves; motion wakes a
  detector that runs on your Mac's Neural Engine or your Windows GPU. Sounds too — breaking glass, a
  smoke alarm, a dog — listened to and thrown away.
- **Recording**: clips around each event or continuous, with a timeline, and footage that deletes
  itself by age or disk quota.
- **Nodes**: write one image to a microSD and a Raspberry Pi becomes a camera outside with a siren and
  lights, paired with a 6-digit PIN. Every request is signed, and the limits that matter — the siren
  stops after 3 minutes, nothing unlocks anything, deterrents never point at a person — are enforced
  by the node too, which does not trust the app.
- **macOS and Windows** from the same code, in English and Italian.
- **The program is called Mirto.** It used to be MyHouse; the name changed throughout on 7 November
  2026. If you were running MyHouse, read the first entry below: your nodes need their microSD
  rewritten, and macOS will ask again for camera and microphone permission.

Everything below is the detail, in the order it was built.

### Changed
- **The program is called Mirto.** `MyHouse` was already taken — by applications, by packages, and on
  GitHub — and a public project needs a name of its own. The whole name changed at once: what you see
  (windows, menus, messages, guides), the Python package (`myhouse` → `mirto`), the data folder, the
  environment variables (`MYHOUSE_*` → `MIRTO_*`), the names the nodes announce on the network
  (`_myhouse-node._tcp` → `_mirto-node._tcp`, `myhouse-garage.local` → `mirto-garage.local`), the macOS
  bundle identifier and the installers. **The nodes you already have stop being found until their microSD
  is rewritten**, and macOS asks again for camera and microphone permission, because to the system it is a
  different application. The configuration is not lost: at the first start the old folder is moved to the
  new one, once, and `MYHOUSE_*` variables still work with a note in the log. The statistics server keeps
  its old address: it is already published under that name, and renaming it here would only create an
  empty one. New icon, a myrtle berry that is also a camera lens.
- **User guide rewritten from the code** (`GUIDA_UTENTE.md`, `USER_GUIDE.md`). The guide had grown by
  addition — chapters numbered 7bis to 10quinquies, notes dated by the day they were written, terminal steps
  for things the app now does itself. It is now one chapter per area, in the order of the Settings tabs
  (17 chapters and 5 appendices: Telegram commands, installing from source and command line, node commands,
  where the data is, defaults and limits), the same numbering in both languages, and every **📖 Full guide**
  link in Settings points to its own chapter. The Actions tab used to open chapter 8 of the old guide, which
  was about keeping the computer awake.

### Fixed
- **References to Settings tabs that no longer exist.** Several messages still pointed to *Sounds*,
  *General* (for the microphone) or *Nodes* (for actions), and the node windows were named by their old
  button labels. They now give the real path, e.g. *Settings → Nodes → Configuration → Audio*. After pairing
  a node, the offer to create its actions opens the **Actions** tab instead of *Nodes*, and the pairing
  window no longer says the node is renamed on the network: the name is a label, the network name stays
  `mirto-node-XXXX.local`.


### Security
- **A node that does not say which certificate it has is not proposed for pairing** (S-06). The
  announcement on the local network carries the fingerprint of the node's certificate in a `fp` field, and
  that fingerprint is what Mirto pins at pairing: it is the whole reason a stolen name or a borrowed
  address does not get a key. An announcement **without** that field was still shown as "New node found",
  and pairing then went ahead against whatever certificate answered — which is exactly the moment someone
  on the same network could answer in a node's place. Announcements with no fingerprint are now ignored,
  with the reason written to the log; a node of ours has always sent one, so nothing real stops working.
- **The public node image no longer carries a password anyone can guess** (S-05). It shipped the user
  `mirto` with the password `mirto` and `ssh_pwauth: true`, relying on `passwd --expire` to force a
  change at first login — but on a network the first to log in is not necessarily the owner. The user now
  starts locked, and first boot gives it a **random password, different on every card**, written to
  `/boot/firmware/mirto-accesso.txt`, which is read by putting the card back in a computer. A password
  chosen in Raspberry Pi Imager is left alone. The image build fails if a password ever reappears in it,
  and a test runs the generator line taken from the script itself to check that three cards get three
  different passwords. This matters now because the first batch of nodes is about to be written: five in
  one house and then a card for each tester.
- **A new node's pairing window no longer expires before the printed PIN can be used** (node 0.7.1, API 1.5).
  The window lasted 5 minutes from first boot; after that the PIN was dead and only a terminal could open a
  new one. The plug & play plan decided on 20 October ships the PIN **printed on the sheet that travels with
  the device**: a card written today and powered up a week later has to be pairable by someone who has never
  opened a shell. So while a node has **never** been paired the window stays open and the PIN stays the one
  on the sheet. From the first successful pairing on nothing changes: each reopening lasts 5 minutes, and a
  paired node never reopens by itself. What actually protects the key is untouched — it is handed over only
  inside the home network, only to a client that knows the 6-digit PIN, only after the pinned certificate
  matches, and **5 wrong PINs close the window for good**, taking the PIN off the microSD as well. `GET
  /abbina` now carries `senza_scadenza`, so Mirto no longer shows a countdown that isn't running and no
  longer drops a brand-new node from "New node found" after five minutes — the suggestion used to come and
  go between one scan and the next. Nodes on an older version don't send the field and keep the old
  behaviour.

### Changed
- **The *System* column folds: closed rows say the state, open rows say everything** (asked for on 22
  October, looking at the real window). *System* had grown to the point where a single node filled a
  screenful — actions, network, camera, speaker, siren, recording, temperature, version — and a house
  with five nodes would have been unreadable. Every long row now sits behind a **plus** on its left:
  closed it shows the title and a summary, open it shows exactly what it showed before. What is open is
  remembered between runs, so whoever watches their nodes does not reopen them at every start.
  - a **node is one line**: name, whether anything is on, and five signs for camera, speaker, siren,
    recording and network, each green, amber, red or grey. They are fixed-width symbols rather than
    emoji on purpose — with five nodes stacked the signs line up in a column and are read as a column,
    and emoji have different widths and a different drawing on Windows. Each node opens on its own;
    a node that is **not answering** is never folded away, because that is the one you must not have to
    click on;
  - **Notifications** keeps the channel lines (*Telegram connected*, *Email off*) and puts the group,
    the bot and the authorized users behind the plus: six lines read once, when setting it up;
  - **Cameras** no longer lists the switched-off ones among the working ones. The count stays
    ("Off: 2"), the names appear if you open it — in a house with six cameras, two of them old, the
    thing that matters (how many are watching now) was drowning;
  - **AI Recognition** keeps the model name and folds what it watches, where it runs and the threshold;
    **Recording** and **Sounds** fold the same way. A microphone fault is still said with the row closed,
    because it is a fault, not a detail. A plus never appears where there is nothing to open.
- **The *System* lines moved out of the window code and into `gui/sistema`** (same day). They are text
  with colours in it, and they were sitting inside the module that imports Qt: they could be tested only
  where PySide6 is installed, which is CI and not the machine they are written on, so they were written
  blind. They are now a Qt-free module (with the palette split into `gui/colori`), and the first run of
  the new tests found a function that had been calling `re.sub` without importing `re` — it would have
  thrown the moment a node with actions was drawn. Two existing tests that used to be skipped locally
  now run everywhere, and a test refuses the day Qt comes back into that file.
- **A node's name is a label, and the network name never moves** (node 0.7.2, decided on 21 October).
  Renaming a node used to rename the device as well: `mirto-studio.local` became
  `mirto-ingresso.local`, Mirto rewrote the address it had saved, and the root helper restarted the
  service that announces the name. It worked, but
  it let a cosmetic choice reach into the plumbing: every rename answered `ssh` with "REMOTE HOST
  IDENTIFICATION HAS CHANGED", a second computer paired with that node went on looking for the old name until
  someone fixed it by hand, and in between the two names the node was reachable under neither. The name a
  person types is now only what they read — on the node and in Mirto — while on the network the node keeps
  the generic name it was born with (`mirto-node-XXXX.local`), random suffix and all, which is also the name
  the saved address, the camera stream and `ssh` use. `POST /configura/nome` answers with that unchanged name,
  nothing is written for the root helper any more, and the only things that follow a rename are the ones that
  carried the old name: the node's camera and the proposed actions.

### Fixed
- **A "no" from the keychain is no longer asked again every two seconds, forever** (found on
  22 October, in the first `.dmg` that started). The consent window came up about ten times and did
  not stop. A secret that has been read is remembered, but a **refusal** was not: the comment said "an
  error is not an answer, we try again next time", and next time was two seconds later, because the
  recorder re-read the camera credentials inside its own watch loop. Being told no and seeing the same
  window return two seconds later, endlessly, is the fastest way to make someone quit a program and
  not open it again. The principle stands — five minutes later it tries again, and writing that secret
  clears the refusal at once, because whoever just wrote it plainly has permission. And the recorder's
  loop now compares the **address**, which costs nothing, instead of the full stream URL that reads the
  keychain; if the credentials do change, ffmpeg fails, that part restarts and reads them once.
  (Some prompts are still expected on every launch until the app is signed: that is what signing is
  for, and it is the next step of W-05.)
- **The packaged app starts** (found on 22 October, the first time the `.dmg` was ever built and
  opened). It closed before showing anything, with *"attempted relative import with no known parent
  package"*. The PyInstaller spec handed it `mirto/__main__.py` as the starting script, and
  PyInstaller runs a script **as a program of its own**, calling it `__main__`: that file is a
  package's entry point and uses relative imports, which outside the package have nothing left to
  refer to. Nothing could have shown this before opening the package — `python -m mirto` works
  perfectly, because there the package is there. The app now starts from `packaging/avvia.py`, which
  comes in by the front door with an absolute import, and a test **runs** that file rather than
  reading it, with a companion test that the old entry point still cannot be run as a script, so the
  reason for the launcher stays written down.
- **A disk that is pulled out no longer leaves the node showing green** (node 0.7.7, found a few
  minutes after the fix below, by pulling the stick again). This is the worse half of the same story.
  Linux does not remove a mount point when a stick is yanked: it stays, pointing at a `/dev/sda` that
  no longer exists. `lsblk` showed nothing, `findmnt` still said "mounted", and the node — which only
  asked "is something mounted there?" — said nothing at all: the row in Mirto stayed **green** while
  not a byte was being recorded. That is worse than stopping, because an error gets acted on and green
  does not. The node now also checks that the device behind the mount still exists (it disappears from
  `/dev` the instant the stick leaves), with a `statvfs` as a second net for a filesystem that stops
  answering while the device is still there; and the part that remounts clears a dead mount first,
  because nothing can be mounted on top of one.
- **A recording disk that is unplugged and plugged back in starts recording again by itself** (node
  0.7.6, found by testing it on 22 October). It never did. The `/etc/fstab` line mounts the disk **at
  boot** and nothing else: pull the stick out of a running node, push it back in, and nothing remounts
  it — the node just kept saying "disk not connected" until someone rebooted it. Meanwhile the panel
  and the diagnosis both promised the recording would resume on its own, which is the kind of promise
  that gets believed and then quietly broken. The node now leaves a note for the part of it that can
  mount, once a minute while the disk is missing, and that note is honoured only for a mount point
  that is **already in `/etc/fstab`** — a note must never be able to mount something nobody chose.
- **The installation key can now actually be removed where the program says to remove it** (node 0.7.5,
  found while using it on 22 October). *System* and the diagnosis both said "still accepts the
  installation key: remove it in **Other computers…**" — and once there, there was nothing to click.
  The list only held paired computers; the one useful button, **Detach…**, acted on the selected row,
  and the only row was *this computer*. Whoever tried stopped a moment before detaching their own Mac,
  and was right to. The note at the bottom, for good measure, suggested `--revoca-tutti`, which
  detaches **everything** including that Mac: the exact opposite of what was wanted. The installation
  key is now a row of its own, last in the list, which says what it is and how long is left before it
  retires by itself; it can be selected and detached like the rest, with its own question — this one is
  final, a reinstall will not bring it back, and the pairings above are untouched. The node accepts
  that name (it refused it before, because the key is not a pairing), the guard that matters is
  unchanged — the last paired computer still cannot be detached from here — and a special name can no
  longer shadow a real key. The note now points at the button, and names `--revoca installazione` as
  the fallback instead of the command that would have cut the user off.
- **An update that fails no longer leaves the house without a camera** (node 0.7.4, found on hardware
  on 22 October). `install.sh` stops MediaMTX on purpose, to free the camera long enough to recognise
  the sensor, and starts it again fifty lines further down. In between, `set -e` means any failing
  command ends the script — with the camera off and nothing said about it. That is exactly what
  happened: the installation died at step 4/8 and the node sat there with no stream until someone
  noticed, eleven hours of recording later. An update is allowed to fail; it is not allowed to leave a
  house blind. The moment MediaMTX is stopped, the script now takes on the obligation to start it again
  even if it dies on the way, and drops that obligation only once the real restart has happened.
- **A recording disk without Unix permissions no longer kills the installation** (node 0.7.4, the cause
  of the above). The USB stick in use was **vfat**, as sticks come from a shop: there, ownership and
  setgid do not exist — the mount decides them, the same for every file — so `chown` and `chmod` fail,
  and rightly so. What was wrong is that they took the whole installation down with them. Those two
  commands are now allowed to fail, the installation says in one line that this disk cannot hold Unix
  permissions and that this is fine, and `tmpfiles.d` is not written for a disk that would reject it at
  every boot. Recording on such a disk already worked and still does.
- **The ring no longer drowns the node's log** (node 0.7.4, seen while hunting the bug above). Trimming
  one segment a minute is what the ring does forever once it reaches its cap, and it was written at
  INFO: thirty identical lines filled the "last errors" view of the status script, and there was no way
  to tell whether any real error had happened — while looking for one. The ordinary trim is now DEBUG;
  removing more than one segment at once stays INFO, because that means something piled up (another
  program filling the disk, a node that sat still, a cap just lowered).
- **The node wakes its own Bluetooth controller up before giving up** (found on hardware, late the
  same evening — and this was the real one). After an afternoon of failed attempts the Raspberry's
  controller stays in a state where it refuses everything with generic errors
  (`br-connection-unknown`, `page-timeout`), with the speaker factory-reset, in pairing mode and half
  a metre away; `l2ping` says the host is down on a device advertising at −42 dBm. Restarting
  `bluetooth` and cycling `hci0` (`down` / `reset` / `up`) made the **same** sequence answer "Pairing
  successful" at the first attempt. So a failed try is now followed by a wake-up and one more go, five
  seconds inside a minute-long operation — and, since a freshly paired speaker closes the link itself
  (`disconnected with reason 2`), the connection is retried up to three times once the bond exists,
  instead of stopping one step from the end. Temperature and `get_throttled` were checked and ruled
  out, as was the shared Wi-Fi antenna.
- **When a speaker refuses, the node says which of the three situations it is** (found on hardware,
  the same evening). "The speaker will not connect" covered three different problems with one useless
  sentence. The node now reads its own session log and says: the speaker **gave its place away** —
  `br-connection-unknown`, which is what happens when a phone pairs with it, because many speakers
  keep a single key, so the remedy is to hold the Bluetooth button until it blinks fast and press
  Pair *while* it blinks; or the node **saw it and it refused**, so it only needs to be put into
  pairing mode; or the node **never saw it at all**, so it is off, far away, or still held by a phone.
  The panel says the same while it works ("keep it close and in pairing mode"), and both guides carry
  the one-key explanation, with the jack or a USB speaker as the way out for a permanent siren.
- **A Bluetooth speaker now actually connects, and what it takes was measured, not guessed** (node
  0.7.2, found on hardware). After four defects fixed from the logs the speaker still refused, with
  `Device … not available` on a JBL Flip 6 switched on and sitting next to the node. A script that
  tried the known recipes in turn, on the node, settled it in one run. Two things were wrong, and both
  were assumptions. **One command at a time cannot work**: each `bluetoothctl` invocation is a separate
  process, and between them BlueZ discards a speaker that is not bonded — the next command then talks
  about a device that, for it, no longer exists. Everything now happens inside **one session**, with
  discovery running and the waits in between, because it takes about twenty seconds for the speaker to
  appear at all. And **pairing is not what matters**: the speaker connected and played with `Paired:
  no`, `Bonded: no`, `Trusted: yes` — A2DP speakers often leave no stored bond. So `pair` is attempted
  and allowed to fail, `trust` and `connect` are what count, and success is measured on `Connected:
  yes` rather than on a field that means nothing here.
- **A speaker that works is no longer declared lost** (same evening). The rule written on 18 October —
  "without `Paired: yes` do not even try" — came from one broken bond and was wrong: it would have
  refused to reconnect the very speaker that works, leaving the siren silent after any disconnection.
  What decides now is the error the connection returns: `br-connection-unknown` means the bond is
  broken (and Mirto says so, with the panel as the remedy, and stops retrying every minute),
  `not available` means BlueZ has forgotten the device (a short search, then one more attempt), and
  anything else is a speaker to try again within the minute.
- **Pairing a Bluetooth speaker from the panel: four defects found in one evening on hardware**
  (node 0.7.2). The speaker never paired, and each attempt was harder to understand than the last.
  (1) **The list offered everything that advertises nearby.** In one flat, twelve BLE devices —
  phones, watches, a "BLE MF8470" — and one real speaker. Audio cannot travel over a random BLE
  address at all, so those rows could only waste attempts; now a device is offered when it is already
  paired, or when it has a real name and a **public** address. (2) **The list forgot the speaker.**
  BlueZ keeps an unpaired device only while it keeps advertising, and a speaker in pairing mode stops
  as soon as something touches it: the search found "JBL Flip 6" and the listing half a minute later
  did not have it any more. What passes by **during** the search is taken as it goes. (3) **Pairing
  was attempted on a device BlueZ had already dropped**, which is the whole of "Device … not
  available" on a speaker that is switched on and sitting there: the node now takes a short look
  around first, and declares itself pairable. (4) **The reason was thrown away.** The root helper ran
  the pairing with `>/dev/null 2>&1`, so the log said "speaker … NOT paired" and nothing else, and the
  error of `pair` — the real one — was swallowed by the error of `connect`, which is only its
  consequence. Both are kept now, the reason comes first in the message (it is cut at 300 characters,
  and the part that explains must not be the part that falls off), and it names what is nearly always
  true: the speaker is still connected to a phone.
- **Installing the node can no longer leave the program unreadable to the service that runs it**
  (found on hardware). The node vanished from Mirto with "connection refused" while its camera went
  on working — two different services, and only one of them was dead: `PermissionError: [Errno 13] …
  /opt/mirto-node/mirto_node/server.py`. The files had arrived from a computer where they were
  `rw-------`; `rsync -a` carries permissions as they are and `cp -r` copies them as they are, so the
  program landed in `/opt` readable by root alone — and the service runs **without privileges**
  (S-03), on purpose. `umask 022` in the installer does not help, because it applies to files being
  created, not to copies. The installer and the image build now make what they install readable
  (`chmod -R u=rwX,go=rX`), whatever the source looked like: a tarball unpacked with a strict umask, a
  USB stick, a copy from someone's laptop. A test holds both in place.
- **The audio panel now says what it is doing, and stops when the node goes quiet** (found while
  testing it). Three defects in the same waiting loop. The node leaves its answer in a file, and that
  file still holds the answer to the **previous** attempt: the panel only checked which action it
  belonged to, so pressing "Find speakers…" could show "search finished" instantly, with the old list
  — which is why it was impossible to tell whether anything was happening. The wait had **no end**: if
  the node never wrote an answer (root helper stopped, ticket lost, node rebooted) the bar span for
  ever and the buttons stayed switched off, with nothing said; now the panel gives up thirty seconds
  after the time the node itself declared, and says the node did not answer. And **"Test sound" was
  always offered**, including with Bluetooth chosen and no speaker paired, where it could only do
  nothing and look broken; it is now enabled when the node is already set up the way the panel shows,
  with a tooltip saying to apply the choice first. The three rules live in
  `mirto/actions/pannello_audio.py`, outside the window, because windows cannot be run where this
  code is written — so they are covered by tests everywhere, not only on the runners.
- **The speaker you chose stays chosen** (found on hardware). The list is rebuilt after every search
  and every attempt, and the selection was only restored to the speaker configured on the node: with
  none configured it fell back to the first row. After a failed attempt the panel showed a BLE device
  nobody had picked, and the next attempt would have gone to it. The choice survives now — the
  attempt in progress first, then what the person picked, then the node's — and the outcome names the
  speaker it was talking about.
- **Renaming a node now renames what only carried its name** (found on hardware). The node was renamed
  from "Studio" to "Ingresso": the device and the node row followed, and the camera
  in *All cameras* was still called "Studio" — on a node named Ingresso — along with two actions ending
  in "– Studio". A node's camera is created with the node's name, and the proposed actions are named
  "Siren … – Studio", so after a rename those names belong to nobody. They follow the node now, and
  **only** they: a name a person chose stays theirs, and so do the cameras and actions of other nodes.
  The camera's id never changes, because the keychain entry and the recorded events hang from it.
- **While the node works, the window says so** (found on hardware). Connecting to Wi-Fi takes up to half
  a minute, and the window said it in a small grey line at the bottom; half a minute with no signal
  looks like a frozen program, and the person presses again or closes. There is now a bar that moves, a
  countdown using the time the node itself declares, and a coloured outcome at the end — green when it
  worked, amber when it didn't. It lives in one line that behaves like the label it replaces, so the
  three slow panels (Wi-Fi, disk, audio) use it without changing anything else; it matters most for
  formatting a disk, which takes minutes.
- **A Bluetooth speaker that no longer recognises the node is re-paired without a terminal** (found on
  hardware). Pairing from the audio panel failed with `br-connection-unknown`: the same defect as
  18 October — many speakers, put into pairing mode, replace the previous device's key, so the bond dies
  on one side only. The remedy was written in the guide (`bluetoothctl remove`, then `pair` again) and
  had to be typed into a terminal, which is exactly what this panel exists to avoid. The node now does
  it by itself, but **only** for that error: if the speaker were merely switched off, throwing the bond
  away would make things worse. When it still fails, the message says what to do instead of printing a
  Python list.
- **"No speaker chosen" and "the speaker does not answer" are two different problems** (found on
  hardware). Every node born from the image starts with Bluetooth as its output and no speaker known, and
  the diagnosis called it a fault, with the wrong sentence. Nothing is broken there: a choice is missing,
  and the remedy is to make it — the 3.5 mm jack included, which on a node just put in a house is the
  shortest way to a siren that sounds.

### Added
- **The node says how it is attached: cable or Wi-Fi, and how strong the signal is** (node 0.7.3, asked
  for on 22 October). *System* listed a node's camera, speaker, siren and recording but never said where
  the node was reachable *from* — and that is the first question when one stops answering. The morning
  before, a Raspberry Pi 4 had been switched on with no network cable and had come back on Wi-Fi by
  itself: it worked, and from the window there was no way to tell. The node now reports it, read from
  the system's own files (`/sys/class/net`, `/proc/net/wireless`) rather than by running a program, so
  the status Mirto asks for at every heartbeat can never hang on the network; the only command
  involved is `iwgetid`, and only when a wireless card is actually up. With both up the cable wins,
  because that is what carries the traffic, and the Wi-Fi is named as the reserve — the situation of
  anyone setting Wi-Fi up from the panel with the cable still plugged in. A signal below 40 % is a
  warning in *System* and in *Status and diagnosis*, with the only remedy that works: move the node, or
  put it on the cable. There is no setting that fixes a bad spot, which is also why the network scan is
  done by the node and not by the computer. Loopback, Docker and VPN interfaces are ignored. Nodes on
  an older version don't send the field, and then nothing is shown rather than an "unknown" that reads
  like a fault.
- **The Wi-Fi password can come from the computer's own keychain** (N-08). Whoever is putting a node in
  their house already has that password: it is in the Mac's keychain or in Windows' saved profiles,
  because the computer is on the same network. Retyping thirty characters by hand is where one gets
  mistyped and the node gets the blame. **Node Wi-Fi…** now offers **Take it from this computer** for a
  network this machine already knows, and offers nothing for one it doesn't. Nothing is stored on our
  side: Mirto asks the system, sends it to the node over the pinned, signed connection, and forgets
  it — it is never shown (the field stays masked), never written to a log, and never saved to a file.
  The consent is the operating system's, not ours: on macOS the keychain opens its own window (Touch ID
  or the user's password) for every request, and on Windows `netsh` only reveals a key to an
  administrator. Mirto says what is about to happen before the system prompt appears, and when the
  answer is no it says what to do instead rather than failing silently. The text parsers are separate
  from the commands, so a Windows in Italian, English, Spanish, French or German is read correctly and
  all of it is tested everywhere.
- **A node now says what is wrong with it, and how to fix it.** Settings → Nodes → **Status and
  diagnosis…**: the problems first, each with the remedy next to it, then the numbers. The node answers
  with some twenty fields across `/stato`, `/info` and `/configura/camera` — facts, not a diagnosis — and
  until now reading them was our job, over a chat, one question at a time. A camera switched on in the
  settings that the system cannot see now says so, with the fix that actually worked on 20 October
  (refit the ribbon cable at both ends); an unplugged recording disk, a speaker whose Bluetooth bond is
  gone, a node at 84 °C that is throttling itself, the installation key still lying around, a pairing
  window left open, an old node that needs `install.sh` — each one is a line with a remedy a person can
  carry out. A node in order says exactly that, instead of a wall of green ticks.
  **Copy for support** puts a plain-text report on the clipboard: identity, versions, addresses, uptime,
  camera, recording, siren, who is paired, and the problem list. A tester who writes "it doesn't work"
  costs three messages to find out what; this answers all three at once, and a test checks that neither
  the pairing PIN nor the camera password can end up in it. The part that decides what counts as a
  problem lives outside the window on purpose (`mirto/actions/diagnosi.py`), because windows cannot be
  run where this code is written — twelve tests cover it, and they run everywhere.
- **A paired node can be renamed, and a second computer added, from Mirto** (`GET`/`POST
  /configura/abbinamenti`, node 0.7.1, API 1.5). Two holes left by the wizard, both found by using it.
  The name is asked once, at the first pairing: whoever typed "Balocne" instead of "Balcone" — which
  happened — had the terminal as the only cure. **Rename the node…** now does it in the right order: the
  device first (if it refuses, nothing here changed), then the name in Mirto, then the camera and the
  actions that still carried the old name.
  And **Other computers…** lists every Mirto holding a key, with name, address and date, marking which
  one is this computer; **Open pairing** shows the PIN to type on the other machine and can be closed
  again immediately, so the window is open for a minute instead of until someone remembers it; **Detach…**
  takes one key away after a confirmation that says what it costs. The PIN only ever leaves the node while
  the window is open, and the **last** pairing cannot be detached from here — it would leave the house
  with no Mirto at all and no way back in but a terminal, so that one stays where a person has to be
  standing in front of the node. Adding the household laptop used to mean `mirto-nodo abbina` over ssh;
  the six node-configuration buttons also moved out of **Cameras**, which is not where anyone looks for
  Wi-Fi, into a **Node configuration** branch of their own.
- **The recording disk is chosen, and prepared, from Mirto** (`GET`/`POST /configura/disco`, node 0.7.1,
  API 1.5). Settings → Nodes now has **Node disk…**: the USB disks **the node** can see with size, format
  and free space, where it is recording right now and how much of it is video, the two ring limits (how
  much to use at most, how much to always keep free), and recording on or off. A disk that is already
  formatted properly takes one button; one that is not has to be **prepared**, which erases it.
  That is the only thing in all of Mirto that destroys data, and it is built to be hard to do by
  accident: a separate button, a window that lists the other partitions on the disk, no preselected
  value, Enter on the confirmation cancels instead of formatting, and the OK stays dead until the device
  name — `/dev/sdb` — is typed again by hand. The node then refuses the request unless it repeats that
  name and unless the disk is one from its own last scan, and that scan never offers the disk the system
  boots from; the root helper re-runs the same checks before erasing anything, because it is the one
  holding the knife. Until now this was `sudo mirto-nodo disco` over ssh — which, for a tester who
  received a node and an SSD in the same box, means the box is useless until someone opens a terminal.
- **The node's Wi-Fi is set from Mirto** (`GET`/`POST /configura/wifi`, node 0.7.1, API 1.5).
  Settings → Nodes now has **Node Wi-Fi…**: the networks **the node** can see, with signal strength and
  security, the password field, and the outcome of the attempt. Scanning from the node is the point —
  what matters is whether the signal reaches the shelf the device will sit on, not whether it reaches the
  laptop — and it also works when the computer is on a cable and can see no networks at all. Scanning and
  connecting need privileges (the radio, the regulatory domain), so the node leaves a one-line note for
  the root helper and the panel comes back to read the result instead of freezing. The password is the most
  delicate secret that passes through here: it never reaches the log, it is not in the note for root (which
  says only "connect"), it sits in a `0600` file that whoever uses it deletes immediately, and it is handed
  to `nmcli` as an argument, not as a shell line. The node stays on its cable throughout, so a wrong
  password costs a retry and not a card rewrite — the panel says so, and says to unplug the cable only once
  the new address has appeared. Wi-Fi was the piece the testers need first: a node that has to stay on a
  cable is a node that cannot be put where a camera should go.
- **When the CI is red, the reason arrives in the annotations too.** The full log of a run lives on a
  storage service that is not always reachable from where this work is done, and on 20 October Windows
  stayed red for half a day because the only copy of the reason was in a log that could not be downloaded.
  `tools/tempi-test.py` now repeats every failed test as a GitHub `::error::` annotation — name and last
  lines of the traceback — which can be read from the check page and from the API.
- **Pulling the plug no longer leaves a node that cannot be paired** (found on hardware). A node whose
  power was cut a minute after first boot came back with `pin` and `abbina_fino` **zero bytes long**: the
  file names had been recorded, the contents had not. The window then looked open — the PIN file existed —
  while the PIN itself was gone, so pairing answered "PIN expired" and, without a terminal, that card was
  only good for rewriting. Three things changed. State files are now written whole: into a temporary file,
  flushed to the disk, renamed (a rename is atomic), with the directory flushed too. An unreadable PIN no
  longer counts as an open window. And a node that has **never** been paired makes itself a new PIN when
  it restarts, so a card yanked in the wrong minute heals itself; a node that has been paired does not,
  because a window that reopens by itself is a door. The boot partition is FAT with no journal, so writing
  or deleting the PIN there is followed by a `sync`. The image also keeps a persistent journal now: of the
  first boot that went wrong, nothing at all was left to read.
- **A node built from the public image announces itself again.** The step that writes the access sheet
  ran `umask 077`, and that umask stayed for the rest of the script — including the installation that
  runs right after it. The two Avahi service files were created `0600`, the daemon runs unprivileged
  and could not read them, so the node never appeared on the network: Mirto simply did not see it.
  It only happened on the public image, because on a personal one that branch never runs (the user
  already has a password), which is why a whole afternoon of tests never showed it. The umask is gone —
  the sheet gets its 0600 from the `chmod` that already followed — and the installation now sets `644`
  on both announcements itself, so it no longer depends on the umask of whoever runs it. First boot is
  now exercised end to end in a fake root: a test creates a file from the stubbed installation and fails
  if it is born 0600.
- **The public image carries its user, instead of hoping one appears** (S-05, found on hardware). The
  first node ever booted from this image, on 20 October, had **no user at all**: nobody could log in,
  not the owner and not us. The image removes every user and left cloud-init to create `mirto` at
  first boot from `user-data`; when `firstboot.sh` reached the step that gives that user a random
  password, no account with uid ≥ 1000 existed yet, so it skipped the whole thing **in silence** — no
  password, no `mirto-accesso.txt`, and a sealed box. The user is now created while the image is
  built, locked and without a password, in the groups it needs; first boot still gives it a random
  password, different on every card, so S-05 holds without depending on which service wins the race.
  The build refuses an image whose user is missing, has a password, or cannot use `sudo`. And if a node
  somehow still comes up with no user, first boot now writes a sheet that says so, with what to do,
  rather than leaving the card silent.
- **Building the node image picks a compression level the machine can afford.** `make_public_image.sh`
  always ran `xz -6`, which on a Raspberry Pi 3B with 1 GB of RAM silently drops to a single thread:
  measured on 20 October, 264 MB compressed in 25 minutes on a 4.2 GB image, with over an hour to go.
  Half the file size is not worth an hour, so below 2 GB of memory it now uses `-2` — four times
  faster, about 15 % larger — and says which level it chose and why. `MIRTO_XZ=6` overrides it.
- **Where the siren sounds is chosen from Mirto** (`GET`/`POST /configura/audio`, node 0.7.1, API
  1.5). Settings → Nodes now has **Node audio…**: the outputs the node really has (the jack, a USB card,
  HDMI, a Bluetooth speaker), the speaker list, a **Find speakers…** button and a test chime — none of it
  needs a terminal any more. Looking for speakers and pairing one take seconds and need privileges, so
  the node does not do them itself: it leaves a one-line note for the root helper, writes the result to a
  file, and the panel comes back to read it instead of freezing on an open connection. The node refuses
  an output it does not have, an address that is not an address, and Bluetooth without a speaker. This is
  the first piece of a rule set on 20 October: **if configuring a node needs a terminal, that piece is
  not finished** — Wi-Fi, the recording disk, renaming and adding a second computer are still to come.
- **The node's camera is set from Mirto** (`GET`/`POST /configura/camera`, node 0.7.1, API 1.5).
  Whether a camera is a NoIR model cannot be detected: the sensor is the same in both, so a person has
  to say. Until now that person had to open an ssh session on each node — and the fleet of test nodes
  will have mixed cameras, NoIR where there are infrared lamps and standard everywhere else. Settings →
  Nodes now has **Node camera…**: on or off, NoIR or not, resolution, with the node's own list of
  resolutions and the sensor it actually sees — and, when it sees none, the ribbon-cable advice instead
  of silence. The node validates (a resolution nobody offered is refused) and leaves the real work to
  the root helper, which rebuilds the MediaMTX configuration and restarts the stream, because the node
  service has no privileges (S-03). The NoIR question is now phrased so that it can be answered: it
  explains that the model only helps with infrared lamps, and that when in doubt the answer is no.
- **The node takes its name from Mirto, not from a terminal** (`POST /configura/nome`, node 0.7.1, API
  1.5). Naming a node meant `ssh` and `mirto-nodo nome Garage` on the Raspberry: with five cards to put
  in one house, five ssh sessions — and the plug & play plan has the wizard ask for the name right after
  pairing, so that someone configuring one node after another always knows which box is in their hands.
  The request is signed like every other one; the node validates the name, writes it where it survives a
  restart, and answers with the network name it keeps — the name is a label (decided on 21 October), so the
  address Mirto saved goes on working and no rename can leave a computer looking for a name that no longer
  answers. Writing this turned up a real bug: `registrazioni-da-preparare`
  was a note nobody was waiting for — it was missing from `mirto-boot-segnali.path`, so a recordings
  folder was only prepared by accident, at the next boot or when another note arrived. Both are watched
  now, and a test fails if a note the script reads is not in that list.
- **The pairing window asks for the node's name, and that name reaches the device** (plug & play, step
  one). The box asked for a "Name in Mirto", which was only a label in this computer's configuration: the
  node kept the name it gave itself at first boot, `Node 17a9`. Now the first pairing of a never-paired node
  sends the chosen name to it, and the node writes it where a restart does not lose it; the network name is
  left alone, so there is nothing to fix afterwards. A factory name is no
  longer offered as a suggestion, because in front of five identical boxes `Node 17a9` tells nobody
  anything. A node already in service is left alone when a second computer pairs with it: renaming it would
  leave the first computer looking for a name that no longer answers. A node too old to know the request
  keeps its name and the pairing still succeeds.
- **Windows documentation** (W-09). Until now the README and the 25-chapter guide described a Mac only:
  Terminal, Keychain, `~/Library/Application Support`, `source .venv/bin/activate`. None of that exists on
  Windows, and a reader stopped at the second command. Both READMEs now carry a Windows quick start, and
  both guides a chapter "2b" with the PowerShell commands, plus a table of what is genuinely different:
  Credential Manager instead of the Keychain, `%LOCALAPPDATA%\Mirto\` instead of Application Support,
  DirectML instead of CoreML, a filled tray icon instead of an outlined menu-bar one, Ctrl+Q instead of
  ⌘Q. Three things are said where they bite rather than in a footnote: Python from the Store runs
  sandboxed and may not see USB cameras; autostart on Windows is the `Run` key, so Mirto does **not**
  come back after a crash the way it does on macOS; and Telegram allows one program per bot, so a second
  computer needs a second bot — discovered the hard way with a Mac and a PC polling the same token. Five
  tests keep the two languages aligned and tie the claims to the code: if autostart stops being the `Run`
  key, the test that guards that sentence fails.

### Fixed
- **The timeline bar no longer regroups every event on every repaint.** The dots on the *Review* bar were
  sorted and grouped inside `paintEvent`, which runs ten times a second while the video plays: with a day
  full of events the bar became sluggish (reported on the Windows PC on 19 October). Their positions depend
  only on the visible window, the width and the events themselves, so they are now computed once and kept
  until one of those three changes. The grouping rule moved to `timeline.group_events()`, outside the
  drawing code, where four tests check it: close events merge into one bigger dot, distant ones stay
  separate, a person wins over an animal and a sound in the same dot, and events outside the window are
  not drawn.
- **The player's skip buttons came out in colour on Windows.** "⏮", "⏭" and "⏸" are emoji code points:
  Windows draws them with the colour emoji font, so in the *Review* control bar they stood out against the
  white symbols next to them, while "▶" — a plain text character — looked right. That is also why only two
  of the five buttons were wrong. The four player controls are now drawn icons, recoloured by the theme
  like every other icon in the app: the same on every system, with no font in the way. A test fails if an
  emoji code point ends up on a button again.
- **Detection no longer runs one camera at a time** (Q-03). A `Lock` around `session.run` let a single
  inference through at a time, so with four cameras the fourth waited for the other three and the promised
  cadence ("two frames out of five") became seconds for it. The lock was never about correctness —
  `InferenceSession.run` is safe to call from several threads — it was about not eating the whole CPU, and
  two things already do that better: `intra_op_num_threads = 2` inside each inference, and now a ceiling on
  how many run together (half the cores, never fewer than two, so two cameras never queue behind each other
  even on a small machine). A test with a deliberately slow fake model checks that more than one gets
  through and that the ceiling is respected. The bird-species model keeps its single lock: it runs once in
  a while, on an event, not on every frame.
- **A node that does not show up now says why.** Node discovery needs an IPv4 address — a URL built on an
  IPv6 link-local (`fe80::…`) loses the interface index and cannot be reached — and it used to drop such
  announcements silently, so the node simply did not exist for whoever was looking at the list. It now logs
  which node was skipped and what addresses it announced. This is not hypothetical on Windows: there
  `mirto-ingresso.local` resolves to a `fe80::…` first, and the IPv4 only comes with `ping -4` (W-01).
- **The tray icon was invisible on Windows.** Mirto drew a 2 px grey outline of a house with a coloured
  dot inside — right for the macOS menu bar, where icons are thin monochrome glyphs, and lost at 16 px in
  the Windows notification area, where every neighbouring icon is a solid saturated square. Outside macOS
  the house is now filled with the state colour (green protected, amber paused, grey off, red alarm) and
  outlined a shade darker so it still reads on a light taskbar; macOS keeps the outline. Found by looking
  at a real Windows taskbar during W-01.
- **"1 camere"** in the *Recording* row of the System column, and the same in the message about cameras made
  visible again: a single camera now gets its own sentence in both languages. Small, but it sits in the first
  screen, and a line that gets its own plural wrong is what a careful reader uses to judge the rest.
- **Recording worked on Windows; Mirto just could not see it** (W-01, 19/10, on the node's camera). The
  recorder decides the stream is alive by watching the newest segment grow, and asked the folder entry for
  the size (`os.scandir`). On Unix that number is always current; on Windows it is **not updated while the
  file is open**, so a segment that was growing looked frozen. After 30 seconds Mirto declared "no data
  from the camera", killed ffmpeg and started again — for ever. The log said both things in the same minute:
  "deleted 2 segments (retention and space)" and "recording stopped: no data from the camera". Measured on
  the PC: the folder reported 0 bytes for a file that really held 524316. The size now comes from the file
  itself (open and seek to the end), with the folder entry as a fallback; a test makes the directory entry
  lie the way Windows does and fails if the size is taken from it.
- **The interface no longer tells a Windows user about "this Mac"** (found in the first minute of W-01 on
  a real Windows 11 PC). Eleven texts named the reader's computer a Mac, because that is where Mirto had
  been written and tried: "No alerts. Events stay only on this Mac", "Mac microphone", "The Mac's first
  camera", "Mac and USB cameras", "is the Mac connected to the home Wi-Fi?", "on the same network as the
  Mac", "when you turn on the Mac", and the Telegram line about the archive. On Windows every one of them
  described a computer the user does not own. The word now follows the system — Mac, PC, or "computer"
  elsewhere — through `questo_computer()`, and the strings carry a `{computer}` placeholder in both
  languages. The name of the operating system stays where it is the subject ("macOS asks for permission"
  became "the system asks", since Windows asks too). A test fails if any translatable text calls the
  reader's computer a Mac again.
- **Two promises nobody was checking on Windows** (found during W-01, on a real Windows 11 PC, with the
  suite green there: 472 tests, but 12 skipped instead of 8). The test that measures how long an event clip
  lasts asked `ffprobe`, which `imageio-ffmpeg` does not ship: on Windows it was skipped, so "ten seconds
  before, twenty after" was verified everywhere except the system the project most wants to call tested. It
  now measures the clip by decoding it with `ffmpeg -progress`, which is always present. The test that
  checks the configuration file is readable only by its owner was skipped on Windows as well — and Windows
  is exactly where `os.chmod(0o600)` does nothing, because it only moves the read-only flag and never
  touches the ACLs. It now reads the real ACLs as SDDL, so the check does not depend on the language of
  Windows, and fails if Everyone, Users or Authenticated Users are granted anything. `SECURITY.md` no
  longer claims `0600` on every system: it says the file inherits what `%LOCALAPPDATA%` grants — your
  account, SYSTEM and the local administrators — and that an administrator can read it, which no
  application can prevent. `--diagnostica` no longer mentions a missing `ffprobe`, because nothing uses
  ffprobe any more.

### Added
- **The siren is never silent: the node falls back to another output** (asked for while testing S-03 with a
  real JBL speaker that would not reconnect). The siren used to depend entirely on the configured output: if
  the Bluetooth speaker was off, out of range or taken over by a phone — all three happen in a real house —
  `ready()` failed and nothing sounded at all. Now, when the chosen output does not answer, the node tries
  the 3.5 mm jack, then a USB card, then the system output, and the siren sounds from there. The fallback
  does not hide the fault: `last_error` keeps the reason, `status()` still reports the speaker as not
  connected, and it adds `uscita_in_uso` and `ripiego`, which Mirto shows in the *System* column as
  "⚠ not connected · playing from the 3.5 mm jack". A node with no speaker configured at all now sounds
  from the system output too, instead of raising an error during an intrusion; when there is genuinely no
  output left, the error reaches Mirto as before.

### Added
- **Public roadmap and governance, and a way to support the project** (C-02, F-01). Three documents a
  contributor or a sponsor looks for on the first day, and the honest version of each. `ROADMAP.md` says
  what is being built and, more usefully, what the project **will not** do — no cloud for video, no closed
  "Pro" tier, no faces or licence plates, no hardware sold, no mobile app for now — each with the reason,
  and no dates, because one maintainer should not promise them. `GOVERNANCE.md` says there is one
  maintainer by name rather than hiding behind a plural, which cuts both ways and says so; it repeats the
  rules a pull request cannot weaken, and answers "what if he stops" with the only true answer: the licence
  lets anyone fork and continue, and nothing in the project is needed to keep the code alive.
  `.github/FUNDING.yml` adds GitHub Sponsors, and both READMEs say what a donation does **not** buy: it
  does not change the licence and it does not buy priority. In the app, *Help → Support Mirto* explains
  what the money is for — the certificates that sign the downloads, hardware, the update server — and opens
  the page only if the person chooses to. Tests check that the roadmap keeps its "no", that the public
  documents carry none of the private plan's numbers, that no CLA reappears anywhere, and that the funding
  file names only a channel that actually exists.
- **`--diagnostica`: a report that cannot contain a secret** (part of C-03). The issue template asked for
  "version and OS" and warned against pasting tokens, IPs or chat IDs — leaving the reporter to judge what
  is sensitive while support still needs to know how the installation is put together. The new command
  prints versions, whether ffmpeg is there, the ONNX providers, how many cameras / nodes / actions, the
  recording mode, which alert channels are on, and the last ten error lines. Every line goes through one
  filter that removes passwords inside addresses, bot tokens, mail addresses, IPv4 addresses, long hex
  strings (keys) and long numeric IDs (Telegram chats); camera names are never printed at all, because a
  camera can be named after a person or a street. The safety is tested the only way it means anything: the
  test feeds real-shaped secrets through the report and fails if any of them survives. The issue template
  and both guides now ask for its output.

### Fixed
- **A broken configuration no longer means "it doesn't open"** (Q-06). `yaml.safe_load` raised straight
  through startup, so an invalid `config.yaml` — which happens to anyone who edits it by hand, or if the
  disk fills during a save — showed up as a program that simply does not start, with nothing said. Now the
  file is set aside as `config.yaml.rotto` (never deleted: it holds the cameras and schedules of someone's
  house), Mirto starts from the defaults, and it says so in a dialog that names the detail and where the
  old file went. A file that is merely unreadable — permissions — is a different case and is left where it
  is, because moving a valid file would be the damage.
- **An uncaught error is written down instead of vanishing** (Q-06). There was no `sys.excepthook` and no
  `threading.excepthook`. In a packaged build there is no console for a traceback to appear in, so an
  unexpected error made the window disappear, or killed a thread, leaving nothing to read — exactly the
  case where someone reports "it closed by itself". Both hooks are installed as soon as the log file is
  open, Ctrl-C excepted.
- **The settings window's timers stop when it closes** (Q-06). Its parent is the main window, so it does
  not die on close: `_rec_timer` kept asking for the recording state every two seconds, and opening
  Settings ten times left ten timers doing it. The window is now destroyed on close and every timer is
  stopped, with a guard test that fails if a timer added to `__init__` is forgotten in `done()`.
- **An alert's photo is compressed once, not once per channel** (Q-06). `jpeg()` read its cache but never
  filled it, so the same photo was re-encoded for Telegram, for the email and for the event folder, up to
  six quality attempts each time.
- **A test was poisoning the ones after it.** `test_config_discovery` swapped a fake `cv2` into
  `sys.modules` and then *removed* it instead of restoring the real one, so every later `import cv2`
  produced a second copy of the module, different from the one Mirto's modules hold — and a later test
  patching `cv2.imencode` silently patched the wrong object. Found because it did exactly that to one of
  the new tests above.
- **Event clips are measured, not assumed** (Q-05). The test for a clip checked that the file was larger
  than 2 KB — which a video of the wrong hour passes comfortably. The new tests build three segments of
  three different colours, ask for a window that falls inside the second one, and read the first frame back:
  if the clip starts red instead of green, it jumped into the wrong segment. A second test asks ffprobe how
  long the file really is (skipped where ffprobe is absent, since `imageio-ffmpeg` ships only ffmpeg). The
  concat list now also declares each piece's duration instead of letting the demuxer read it from the file
  header, where a fragmented MP4 can report 0 — the durations come from the file names, which are clock
  times, and the last segment is left undeclared because no start depends on it and it may still be being
  written. **Honestly**: the wrong-segment jump the plan feared did not reproduce here with ffmpeg 7.0.2,
  so this is correctness by construction rather than a fix for an observed failure — declaring the duration
  makes the result independent of how well a given ffmpeg version guesses. Both guides now explain why a
  clip can start a second or two early: the cut is made without re-encoding, so it can only begin at a
  keyframe, and "10 seconds before" is therefore an *at least*.
- **A camera that drops off no longer shows a frozen picture as if it were live** (found while running the
  Q-02 manual check on 19/10, by playing with the node's services). When a camera went offline the tile
  kept its last frame, dimmed, with "Not reachable" in small text along the bottom. For a surveillance
  program that is the worst kind of defect: you look at the empty corridor and you are looking at how it
  was ten minutes ago. The old frame is worth keeping — it says what was in view — but only if it says
  *when* it is from, so the tile now writes it across the middle of the dimmed image: "Picture frozen ·
  12:21" and, past a minute, how long ago (`· 2 min ago`, `· 3 h ago`, `· 1 d ago`). The frame's own
  timestamp already reached the window and was being thrown away. Under a minute only the time is shown,
  with no "ago": five seconds is not a wait. With no timestamp at all it says "Picture frozen" and invents
  nothing. The wording lives in `gui/testi.py`, so it is tested line by line without Qt, and a guard test
  checks the tile asks for it. The camera list in *All cameras* is deliberately left alone: there the
  status is written in words beside the thumbnail, so the old picture does not pretend to be live.
- **Camera passwords left in already-written logs are cleaned at startup** (found by running the S-02
  manual check on 19/10). `redact_url` landed on 18/10 at 10:24 and the newest leaking line was written at
  08:07 that morning, so nothing leaks any more — but two camera passwords sat in `logs/mirto.log` in
  lines from 17 and 18 October, and that file is exactly what a user attaches to an issue. A password
  written by mistake stays written: `scrub_logs()` now rewrites `mirto.log` and its rotated copies,
  replacing the password inside any address with `***` and leaving everything else (the user name, the
  host, the rest of the line) so the history stays readable. It runs from `setup_logging()` **before** the
  log file is reopened — rewriting a file the program already holds open would leave rubbish in the middle
  — and files with nothing to remove are not rewritten at all. When it does clean something it says so,
  and says the thing that matters: a log already sent to someone stays sent, so the camera password should
  be changed, not just deleted from here. Mail addresses and the word "password" in an error message are
  left alone: only `scheme://user:password@` is touched.
- **A lost Bluetooth pairing is reported as such, with the remedy** (found on the real node the same
  evening). The node only ever read `Connected:` from `bluetoothctl info`, so a speaker whose bond had
  been lost — `Paired: no`, `Trusted: yes`, connections dying with `br-connection-unknown`, which is what
  happens when a speaker is put into pairing mode and replaces the previous device's key — was reported as
  "Bluetooth speaker off or out of range". That sentence sends the user to wait, switch the speaker off and
  on, and wait again, and no amount of waiting restores a pairing: only a person can, from the node. The
  same reply already contains `Paired:`, so the node now reads it, says *«cassa … non più abbinata al nodo:
  sul nodo lancia «mirto-nodo audio» per riabbinarla»*, and does not waste a connection attempt that
  cannot succeed. `status()` reports `abbinata` beside `collegata` and Mirto shows "⚠ pairing lost · on
  the node: mirto-nodo audio" instead of the generic warning. When the state cannot be read at all,
  nothing is claimed: the node tries to connect, as before. A speaker that is merely off is still retried,
  and now within a minute instead of four — four minutes of silence is too long for a siren during a
  break-in — while an unpaired one is left alone, since insisting only fills the journal.
- **"Test" on a node action now actually switches it on** (found while testing S-03 on the real node). The
  button in Settings → Nodes → ⚡ Actions called `test_action(dry_run=True)`, which checks that the node
  answers and that the action exists in its list and then stops: it replied *"dry run successful"* without
  ever reaching the line that activates anything. Nothing in the program ever called the real branch. The
  effect was worse than an error — it reported a working chain while the chain was never exercised, and it
  cost an evening of hunting two genuine but unrelated bugs on the Raspberry because the light "worked
  according to Mirto" and did nothing in the room. Now the button switches the action on for five seconds
  (the cap was already there), the siren and the deterrent ask for confirmation first since the whole house
  hears them, and the message afterwards names what was switched on and for how long. The dry run stays —
  it is the useful answer when a node is unreachable — but it now says in plain words that nothing was
  switched on. A guard test reads `settings.py` and fails if any caller of `test_action` leaves the choice
  implicit again.

### Security
- **The node's server cannot be tied up by someone without a key** (S-04). Three ways in, all of them
  available to anyone on the home network — where there may also be a cheap camera with curious firmware
  or a guest's laptop. The body of a request was read **before** the signature was checked, up to 20 MB;
  a negative `Content-Length` became `rfile.read(-1)`, which means "read until the connection closes", so
  a request that sent nothing kept the node waiting; and no timeout ever closed a slow connection. Now a
  connection that does not speak is dropped after 15 seconds, the body is capped per path (1 KB for
  `/abbina`, 20 MB for `/audio/riproduci`, 64 KB for everything else) with a negative or non-numeric
  length refused as 400 and anything oversized as 413, `Verifier.precheck()` rejects a request with no
  signature headers or an out-of-tolerance timestamp **before the body is read at all**, and more than 16
  requests at once get an honest 503 instead of slowing everything down for everyone.
- **A silent connection no longer stops the whole node, alarm included** (found while writing S-04's
  "slow connections" test). The listening socket was wrapped in TLS, so the handshake ran inside
  `accept()` — in the loop that accepts connections. Twenty connections that opened the port and said
  nothing were enough to stop the node answering anybody, and the test proved it: a signed request timed
  out. The handshake now happens in the request's own thread (`_Server.get_request` hands over the plain
  socket with a timeout, `finish_request` wraps it), so whoever stays silent costs one thread for fifteen
  seconds and everyone else gets through. This was not in the plan's description of S-04: the plan listed
  the body and the timeouts, and the real hole was one layer below them.
- **Each credential is read from the keychain once per run** (W-05). `SecretStore.get()` went to the keychain
  every single time, and the Telegram token is read on every notification: on an unsigned `.app` macOS asks
  for consent at each read, so an intrusion alert could end up waiting behind a Keychain dialog. Secrets are
  now remembered in memory for the life of the process (`set` and `delete` keep that memory honest, `forget()`
  drops it when something may have changed from outside), and a failed read is not remembered as "empty" —
  a locked keychain is not an answer, so the next read tries again.
- **Camera passwords out of `config.yaml` and out of the logs** (S-02). The RTSP address of a node or network
  camera was saved complete with `user:password` in the configuration file and printed to `logs/mirto.log`
  — the file users attach to issues — while README and docstrings claimed no password was ever stored there.
  Now the configuration keeps the address without user info, the credentials go to the system keychain under
  `rtsp:<camera id>` and are put back only when the stream is opened (`mirto/netutil.py`); existing
  configurations are migrated at startup and the file is rewritten. Every address written to a log or a
  message passes through `redact_url()` (`rtsp://user:***@…`), and `Config.save()` now writes the file with
  `0600` permissions. The remaining exposure — the address on the `ffmpeg` command line, visible via `ps` to
  other users of the same computer — is documented in `SECURITY.md`.
- **A key per pairing, and a PIN** (S-01, node 0.6.0). Until now `POST /abbina` handed out *the* node key — the
  one written by the installer and shared by everyone — to the first client with a private IP address, and the
  pairing window reopened at **every restart of the node service** until the node was paired: whoever won the
  race kept full control of the node, and Mirto never showed it. Now:
  - every pairing gets **its own key**, in `/etc/mirto-node/chiavi/<client>.key` (folder `0700`, file `0600`),
    with a card beside it holding client name, address and date: `mirto-nodo abbina --elenco` lists them one per
    line, `--revoca <name>` detaches a single one (the others keep working) and `--revoca-tutti` detaches them all;
  - pairing needs the **6-digit PIN** shown by the node (`mirto-nodo abbina`, `mirto-nodo stato`, or
    `mirto-pin.txt` in the boot partition of the microSD at the first boot of an image); after **5 wrong PINs**
    the window closes;
  - the window opens for **5 minutes** (was 15) only when the user asks for it: installation, first boot of the
    image, `mirto-nodo abbina`, or the `mirto-abbina` file on the microSD — **never** on a plain service
    restart;
  - `/stato`, System → Nodes and `mirto-nodo stato` show **who** paired the node and **when**; Mirto sends a
    Telegram alert the first time a node reports being paired by another Mirto.
  - the shared **installation key is only a bridge**, so that nodes paired before this version keep working: from
    the first pairing with a key of its own, `mirto-nodo stato` and Mirto (System → Nodes, plus one Telegram
    alert) ask for it to be retired, and after **7 days it retires by itself**. Retiring it — by hand with
    `mirto-nodo abbina --revoca installazione`, with `--revoca-tutti`, or automatically — deletes the file and
    leaves `chiave-revocata`, so a reinstall does not bring it back. Image preparation deletes the pairing keys
    and the PIN.

### Fixed
- **Windows fixes found by the new CI** (W-02): the event store is now closed when Mirto stops, so the
  SQLite file is not left locked (on Windows a locked file cannot even be deleted); the files generated for
  the Raspberry — `mediamtx.yml` and the `/etc/fstab` line — always use POSIX separators, whatever system
  generates them; `write_atomic` no longer assumes `os.chown` exists; presence detection recognises the
  Windows error codes for "connection refused"; and `.gitattributes` keeps the node's shell scripts on LF
  endings, so a checkout on Windows cannot produce scripts the Raspberry's bash refuses to run. The second
  run brought out three more, all of them in the tests: a core opened inside a temporary folder is now closed
  **inside** that folder — `addCleanup` runs after the folder has already been removed, and Windows refuses to
  delete an open SQLite file — and a check in `tests/test_core.py` makes sure no test goes back to the old
  habit; the check that parses the node's shell scripts now looks for a `bash` that really runs a command,
  because the one in `PATH` on Windows can be the Linux subsystem's with no distribution installed, and the
  check is skipped, not failed, when no usable `bash` exists; and the test on a camera answering at two
  addresses no longer needs `127.0.0.2` to be a local address, which it is on Linux but not on macOS.
- **Closing a camera no longer freezes the window** (Q-02). Removing a source joined its thread for up to 5
  seconds and then joined the detection pipeline for 5 more — on the Qt thread, from *Settings*, from a
  reload and from the periodic scan. With an unreachable RTSP camera (the read blocks until the timeout) the
  window froze for 5 to 10 seconds. Now the stop is requested immediately and the waiting happens in a single
  background worker, while closing the app still joins every source in parallel within its deadline.
- **Camera scanning never touches a camera that is already open, and stays off the GUI thread** (W-03). The
  scan ran on the main thread on every platform (`threaded_discovery=False` was justified only for macOS and
  AVFoundation), and when the native enumeration was unavailable the fallback opened `VideoCapture(0..4)` —
  including the cameras Mirto itself was streaming. With Media Foundation on Windows, where a camera is
  exclusive, that made the camera in use look unplugged: the source was stopped and reopened at the next
  scan, so the preview flickered and the recording had holes every minute. Now the scan runs in its own
  thread everywhere except macOS, the probing fallback is given the indices Mirto has open and takes them
  as present without touching them, the fallback refresh itself runs in a background thread, and a camera is
  only declared unplugged after it is missing from **two consecutive scans**.
- **Email alerts are retried like Telegram ones** (Q-01). If Telegram failed, the event went into the retry
  queue for 24 hours; if the **email** failed, it was only written to the log — so for anyone using email
  alone, an intrusion during an SMTP outage produced no alert at all. The pending queue now tracks which
  channels are still owed (`telegram`, `email`), retries only those, with a growing wait (1 min, 5, 15) per
  item, the same 24-hour age and 20-item caps, and delivers a single copy with the event's own frozen photo.
  `last_error["email"]` is cleared on success, and System → Notifications shows "N alerts waiting to be sent
  (email)". SMS are still not retried: they cost money and have a daily cap.

### Changed
- **Supply chain** (S-08): `tools/aggiorna-lock.sh` produces a per-platform
  `requirements-<os>.lock` with SHA-256 hashes (`pip-compile --generate-hashes`), and CI installs from it
  with `--require-hashes` when the file is there, falling back to `requirements.txt` otherwise;
  `tools/fissa-action.py` pins every workflow action to its commit SHA, keeping the version in a comment so
  Dependabot can still update it; Dependabot now also watches the statistics Worker's `npm` dependencies;
  `.wrangler/` is ignored. The four actions in `tests.yml` are now pinned — `actions/checkout` and
  `actions/setup-python` at v7, `gitleaks/gitleaks-action` at v3, each with its 40-character commit next to
  the version in a comment — which also clears the Node 20 deprecation warnings. `fissa-action.py` resolves
  those commits with `git ls-remote` instead of the GitHub API: no token, no request limit, and it correctly
  prefers the `^{}` line of an annotated tag, whose own SHA is a tag object that Actions refuses to run.
  `tests/test_tools.py` covers that rule and fails whenever a workflow goes back to a movable tag. The
  CycloneDX SBOM that was missing here is now produced by the release workflow; still to come are the lock
  files for Windows and Linux, which have to be generated on those systems.
- **DirectML is real on Windows** (W-04): `person.py` looked for `DmlExecutionProvider` and the README
  promised "DirectML acceleration", but the dependency was plain `onnxruntime` (CPU only), so on Windows
  detection always fell back to the CPU without saying so. Windows now installs `onnxruntime-directml`
  instead of `onnxruntime` (they cannot coexist), the PyInstaller spec collects its DLLs, and System →
  AI Recognition names the provider actually in use: *Apple Neural Engine (CoreML)*, *GPU (DirectML)*,
  *GPU (CUDA)* or *CPU*.
- **CI covers Windows and Python 3.11** (W-02): the test matrix is now ubuntu / macOS / windows × 3.11 / 3.12
  (six combinations, `fail-fast: false`), it runs on pushes to the release branch as well, it checks the entry
  point starts (`python -m mirto --version`) before running the suite, and it keeps the statistics server
  out of the way (`MIRTO_STATS_URL=off`). File-permission assertions that mean nothing on Windows are
  skipped there instead of failing.
- **Software only, generic outputs**: the *fog* and *lock* action types and the `/apri` `/chiudi` (`/unlock`
  `/lock`) commands are gone. Node commands Mirto does not know become **generic outputs** (relay, socket,
  HTTP service) that ask for confirmation by default; saved fog/lock actions are migrated to generic outputs with
  confirmation. Siren, lights, audio and deterrents are unchanged. Guides and READMEs updated.

### Added
- **Retiring the shared key no longer kills the node at the next restart** (S-01, found on the real node).
  `mirto-nodo abbina --revoca installazione` does exactly what S-01 asks — it deletes
  `/etc/mirto-node/chiave` — but the service read that file without a guard at startup. Nothing happened
  while the process stayed up; at the first restart the node died and respawned every five seconds, and
  Mirto, getting no answer, reported the node as "pairing closed". The service now asks `KeyStore` for the
  install key, which knows how to answer "there isn't one", and starts on its own per-pairing keys; with no
  keys at all it still starts and says so, so the node can be paired again. A node that does what we told it
  to do must not take itself down.
- **`mirto-nodo stato` now shows what the *service* sees, not what root sees.** The command runs as root
  and reads the files directly, so during the first real test it reported the pairing window **open with a
  PIN** while Mirto was told it was closed — and separately said "not recording" with no reason. Both were
  the same thing: files written by root with `0600` permissions, which the unprivileged service cannot even
  open. The status now lists the files that do not belong to the service user, explains that this is exactly
  why pairing looks closed and recording does not start, and prints the one command that fixes it. The node
  also logs a warning when it cannot read the MediaMTX API password instead of falling silent. A test checks
  that every new state file in `server.py` and every key in `keys.py` is handed back to the service user, so
  a file added later cannot reintroduce the same invisible failure.
- **A manual key is a permanent key, and the question now says so.** At the end of `mirto-nodo abbina`
  came "do you also need a key to copy by hand?", and a single `s` created a key that never expires, always
  called *copiata a mano*. An afternoon of testing on the real node produced four of them, indistinguishable
  in the list and none of them in use — each one able to command the node forever. The question now says it
  creates a **permanent** key, asks what to call it so it is recognisable in `--elenco`, and prints the exact
  command to revoke it. It is also preceded by the plain truth: the PIN just shown is almost always enough.
- **"Nodes found" now reads like a sentence addressed to a person.** Searching for nodes answered with one
  dense line — `Mirto Node mirto-ingresso (https://…:8443): pairing closed: on the node run
  mirto-nodo abbina and try again` — which left the reader unsure whether a node had been found at all and
  what they were supposed to do. It now says how many nodes were found, lists each one with its address and
  state on its own lines, and ends with the command to run **on its own line**, so it can be copied without
  cleaning it up — and only when there is actually something to do: a node already paired asks for nothing.
  The text moved to `mirto/gui/testi.py`, which has no Qt in it, so the words a user reads at a confusing
  moment are covered by tests like any other behaviour.
- **The node service no longer runs as root** (S-03, node 0.7.0). An HTTPS server listening on the whole home
  network, running `aplay` and `bluetoothctl` and writing to `/sys/class/leds`, had no `User=` in its unit:
  every bug in that code was a bug with root's powers. It now runs as the system user `mirto-node` — no
  shell, no home — with `NoNewPrivileges`, an empty `CapabilityBoundingSet`, `ProtectKernelTunables`,
  `RestrictSUIDSGID` and a single writable path, its own configuration folder. It keeps only the groups it
  actually uses: `audio` for the speaker, `bluetooth` for the siren, `video` for the camera.

  Three things it used to do as root had to find another way, and each one is the kind of detail that decides
  whether dropping privileges really works or only looks like it does:
  - **the green LED.** Two obstacles, one on top of the other, and both only showed up on the real board.
    First the hardening: `ProtectKernelTunables=yes` makes `/sys` read-only, so the test light did nothing
    however right the file permissions were — the unit now reopens `/sys/class/leds/ACT` and `led0` by name.
    Then the LED still did not light, because **writing `brightness` does not drive it on this board**: on a
    Pi 4 the same LED appears four times in `/sys/class/leds` (`ACT`, `default-on`, `mmc0`, `mmc0::`) and
    microSD activity overwrites whatever we write. Checked as root with the trigger set to `none` and the
    brightness at its maximum: dark. With the kernel's `timer` trigger: blinking. So the LED is back to that
    trigger and `LedDevice` has no blinking thread at all — it writes `trigger`, which always exists and
    which the udev rule (`node/99-mirto-leds.rules`) makes group-writable, and nothing else. `delay_on`
    and `delay_off` are born with that trigger and therefore owned by root: the node tries them and, when it
    cannot, keeps the kernel's half second. It blinks either way, which is all a test light owes anyone.
    The board data behind this — the full LED table and the commands that produced it — is written down in
    `privato/documenti/Hardware del nodo.md`, so a second node on older hardware does not start from zero.
  - **the microSD.** The boot partition is FAT and belongs to root: the service cannot write the pairing PIN
    there, nor delete it when it expires, nor remove the `mirto-abbina` file someone put there to re-open
    pairing. Rather than giving it the whole card, it leaves a note in its own folder and
    `mirto-boot-segnali.path` — a root one-shot — does the job.
  - **the state files.** `mirto-nodo`, the command line, still runs as root — it has to install and
    repair — and the files it writes are `0600`. Written by root, the service could no longer read them:
    the first real test on the Raspberry generated a PIN from the command line and Mirto was told it had
    already expired. `mirto_node/fs.py` now writes every state file and hands it back to the service user,
    and the same rule covers the pairing keys.
  - **the recordings.** MediaMTX writes them, but the node runs the ring that deletes the oldest ones, and
    deleting depends on the permissions of the *folder*, not the file. The folder is now `mediamtx`-group
    with `setgid` and group write, the node is in that group, and a `tmpfiles.d` entry restores it at every
    boot; a disk plugged in later, which belongs to root, is prepared through the same note mechanism.
- **A Telegram rate limit no longer costs an alert its buttons** (Q-04). Every `ok: false` from Telegram was
  the same kind of error, so a 429 — "too many messages, retry in N seconds", which is not a failure but a
  wait — sent the alert to the retry queue, where it came back a minute later **without** its buttons: no
  *Stop everything* exactly while someone is in the house. `TelegramRateLimited` now carries the
  `retry_after`, and the dispatcher waits what Telegram asks (capped at 30 seconds, so one slow message
  cannot hold up the queue) and retries once **with the same buttons**; only then does it fall back to the
  queue. Stopping the bot also stops it properly: `stop()` unblocks the long poll with a zero-timeout call
  and waits for the thread, and the wait between attempts is now interruptible — so changing the token no
  longer leaves the old bot reading for up to 45 seconds, and saving settings while Telegram is unreachable
  no longer holds the window. A `Conflict` in the first minute after a start is logged as what it is, the
  previous copy shutting down, instead of accusing the user of running two Mirto.
- **A gitleaks false positive, closed where it can be audited.** Scanning the whole history flagged
  `mirto/__main__.py:111` of the 0.1.0 commit as a `generic-api-key`. The line is
  `api = cv2.CAP_AVFOUNDATION if … else cv2.CAP_ANY` — a variable called `api` holding a long expression of
  OpenCV constants. It is now listed in `.gitleaksignore` by fingerprint, with the reason written above it,
  and `tests/test_docs.py` fails if any entry there lacks its explanation or is not a well-formed
  fingerprint: silencing an alarm has to cost at least one line of justification, so a real leak cannot be
  hidden by a one-word commit.
- **The test suite no longer touches the network** — and says where its time goes. Tests were opening
  24 TCP connections and resolving 13 names outside this machine (`mirto-ingresso.local`, `192.168.x`,
  `192.0.2.1`): instant here and on a real Mac, but on a machine where none of those exist each unanswered
  `.local` lookup costs macOS about five seconds of mDNS waiting, and each connection its full timeout.
  `tests/senza_rete.py` now makes anything outside `127.0.0.1` unreachable and unresolvable, with two tests
  that fail if that net springs a leak; the resolution itself moved into `network_discovery.risolvi()`, one
  place that can be replaced, instead of two inline `getaddrinfo` calls. Measured with the macOS delays
  applied to the real calls: 116s before, 43.7s after. `tools/tempi-test.py` runs the suite in CI in place
  of plain `unittest` and prints the slowest tests, so a slowness that only appears on one platform is
  visible in the log instead of being guessed at. The effect on CI was larger than the measurement
  predicted: the macOS jobs went from about 510 seconds to **109–117**, the suite itself from 480 to 94,
  and macOS is now quicker than Windows. The matrix stays full — three systems, two Pythons, every push —
  because the cost was never the matrix, it was the tests reaching for a network that was not there.
- **"Who does what" instead of a vague line about AI assistance.** The README used to carry a short
  "AI-assisted development" note; it now says plainly which decisions are Marco Dalicco's — requirements and
  their order, architecture, security, what Mirto will *not* do, every test on real hardware, and the fact
  that nothing reaches `main` without him — and that most of the code, tests and documentation are written
  by Claude under that direction. From now on every commit carries an `Assisted-By:` trailer, so the history
  says it too, commit by commit; `CONTRIBUTING.md` asks contributors for the same line when they use an
  assistant, as a note of provenance and not a mark against the contribution.
- **An honest comparison with Frigate, Blue Iris and Scrypted** (R-02), in both READMEs. The first question
  a technical reader asks is "why not one of those?", and a project that does not answer it looks like it has
  not looked. The table compares what each one *is* (a desktop app you open, a Docker container you host, a
  Windows NVR, a self-hosted hub), where it runs, what it costs, what extra hardware it expects and whether
  it drives physical devices — with prices taken from the vendors' own pages and the date of the check
  printed underneath, because a price table without a date ages in silence. It is followed by what Mirto
  **does not** do: no faces and no licence plates (a deliberate choice, not a gap), no HomeKit, Home
  Assistant or MQTT, no web interface and no phone app, no multi-user, not meant for twenty cameras, and
  Linux supported for development only. `tests/test_docs.py` checks the two language versions keep the same
  number of rows, so one cannot quietly drift from the other.
- **Scope, disclosure and privacy told straight** (R-03). `SECURITY.md` said the node was "a separate
  project" and out of scope while `node/` sits in this repository — a reader could find that contradiction
  with one `grep`, and it is the kind of thing that costs trust before the code is even read. Everything in
  the repository is now in scope, the node first of all (server, pairing, keys, recording, installation
  scripts), together with the release workflows, the packaging and the statistics Worker; out of scope are
  third-party services, the Raspberry's own OS, physical access to the node, misconfiguration, and what the
  devices wired to a node do. The report now comes with a timeline — answer in 7 days, assessment in 14, fix
  within 90, and after 90 days the reporter is free to publish, because the clock protects users and not the
  project — and the same policy is published as `.well-known/security.txt` (RFC 9116). `PRIVACY.md` was
  missing the only other connection Mirto makes on its own: the recognition models downloaded once from
  GitHub and Hugging Face, which see an IP address like any download does, with nothing of the user's
  attached; `tests/test_docs.py` now reads the hosts out of `models.py` and fails if one of them is not
  declared in `PRIVACY.md`, so a model added from a new host cannot slip in silently.
- **Windows installer** (W-06, first half): `packaging/mirto.iss` builds a per-user installer with Inno
  Setup — no administrator prompt, Italian and English, Start Menu entry, optional desktop icon, an opt-in
  "start Mirto when I turn on the computer" that is removed again when the program is uninstalled, and an
  uninstaller that leaves configuration, events and recordings alone because they belong to the user. The
  `AppId` is fixed for good: changing it would install a new version *beside* the old one instead of over it,
  so a test checks it, along with the rule that the version comes from `mirto.__version__` on the ISCC
  command line and never from the installer script. Signing goes through SignPath Foundation (free for fully
  open-source projects) and, like the Apple signing, runs only when its secrets are set. The release workflow
  now builds macOS and Windows in parallel and a third job waits for **both** before opening the draft, so a
  Release can never go out with half the files.
- **Release workflow for macOS** (W-05): a tag `v*` now builds the `.app` with PyInstaller, wraps
  it in a `.dmg`, produces a CycloneDX SBOM (the piece left over from S-08) and a `SHA256SUMS` file, takes the
  release notes straight from this CHANGELOG (`tools/note-di-rilascio.py`, so they cannot drift from it) and
  opens a **draft** Release with everything attached — nothing is published without a human. The workflow
  refuses to run if the tag and `mirto.__version__` disagree. Signing and notarisation
  (`codesign --options runtime` with `packaging/entitlements.plist`, then `notarytool` and `stapler`) run only
  when the Apple secrets are set, and the build says out loud, in the job and in the release notes, when it is
  unsigned; the entitlements are five and each is commented with the reason it is there. Enrolling in the
  Apple Developer Program and loading the six secrets is Marco's part; the Windows installer joins the same
  Release with W-06.
- **Terms of use** to accept at first start, before cameras and microphones open (checkbox + *I accept*;
  declining quits): software only, the user is responsible for connected devices, film only your own property,
  tell the people in the house, no device that can cause harm, no warranty, use at your own risk. Also in
  Help → Terms of use and guide chapter 12. Acceptance version and date saved in the configuration.
- **Usage statistics (opt-in)** and **update check**: at first start Mirto asks (default *no*; only when a
  statistics server is configured); with yes, a daily message with a random, renewable ID (deleted from the server
  on withdrawal or renewal), version, OS, language, cameras/nodes in ranges and enabled features; with
  no, a single anonymous decline (version only, no ID). Settings → General: on/off, *What is sent…*, *New random
  ID*, update check. Free server in `tools/stats-worker` (Cloudflare Worker + D1, no IP addresses, 13-month
  retention, token-protected page with active installs, retention, consent rate). See `PRIVACY.md`.
- **Recording on the node** (node 0.5.0, API 1.4): MediaMTX records the node camera by itself (1-minute fMP4, UTC
  names), independently of Mirto; ring buffer kept by the node service (min 10% free, `massimo_gb`, 2 GB on the
  microSD), recording stopped when the configured USB disk is missing and resumed when it comes back;
  `mirto-nodo disco` prepares and mounts a USB SSD/stick (fstab with `nofail`); `GET /registrazioni` and
  `GET /registrazioni/file`; recording state in `/stato`, `mirto-nodo stato` and System → Nodes; Telegram alert
  after 5 minutes stopped. Review shows node-only parts in teal and downloads them on click; export uses them too.
  Image preparation deletes recordings from the microSD.
- **Video recording (NVR)**: per-camera mode *events only* (clip from 10 s before to 20 s after every event, next to
  the photo), *continuous* (kept for N days) or *off*. Network cameras are recorded by copying the RTSP stream with
  no re-encoding; local cameras are encoded with the hardware H.264 encoder (VideoToolbox, Media Foundation…).
  One-minute fragmented MP4 segments named by their UTC start time; retention by days plus a disk quota (half of the
  available space by default) and a minimum of free space, with automatic pause and Telegram alert when the disk is
  full. ffmpeg runs as a separate supervised process (shipped by `imageio-ffmpeg`).
- Node 0.4.1: camera bitrate set to 1.5 Mbit/s (`[camera] bitrate`, MediaMTX default was 5 Mbit/s) and a
  keyframe every 2 s, so continuous recording takes ~16 GB/day and event clips are cut more precisely.
- Per-camera "only when protection is on" recording (`recording.armed_only`), cameras grouped by node in
  Settings → Recording.
- **Review** view: per-camera day timeline (recorded spans, coloured event marks, zoom with the wheel), player
  that moves on to the next segment by itself, 1×–16× speed, previous/next event, ±10 s, frame photo, MP4 export of
  an interval; event clips of *events only* cameras are playable from the bar; right-click an event → Review.
- Event clips: ▶ on the event thumbnail (double-click to watch), sent to Telegram as a reply to the photo;
  `/clip [camera] [seconds]` (`/video`) for the last seconds of a camera.
- "Recording" row in System, Settings → Recording tab, recording line in `/stato`, `--prova-registrazione`
  (`--test-recording`) command to measure space and CPU per camera, user guide chapter 7quinquies.
- Bird species and sound models pinned by SHA-256; `ai-edge-litert` added as a dependency to run the species
  model (OpenCV cannot read its quantized tensors).
- Nodes as first-class objects: a node brings its own cameras (created automatically, with stream credentials)
  besides its actions; node API 1.2.
- Raspberry node: one-command installer with MediaMTX (password-protected stream), `mirto-nodo` guided tool
  (status, Wi-Fi, audio output Bluetooth/jack/USB/HDMI, camera normal/NoIR, name, pairing), node image tools
  (`prepara-immagine`, first-boot regeneration of hostname, SSH keys, node key and certificate).
- One-click pairing: "New node found → Pair" within 15 minutes of power-on; key delivered over TLS after the
  pinned certificate is verified, once, only to local-network clients.
- User guide chapter "Un nodo pronto in 10 minuti".
- **English**: translation system (`_()`, catalog `mirto/locales/en.json`, `tools/i18n_check.py`), language in
  Settings → General (automatic from the system), English Telegram commands (`/status`, `/arm`…), English
  command-line options, English user guide (`USER_GUIDE.md`); the bot sets its own command menu.
- **Bird species**: second model (iNaturalist birds, Apache 2.0) on YOLOX "bird" boxes, grouped by genus
  (pigeons, corvids, starlings, sparrows, gulls, herons, cormorants, parakeets, blackbirds, birds of prey).
- **Deterrents**: new action kind for birds and animals (targets `bird`, `bird:<group>`, animals, sounds),
  always on, never for persons, cooldown, daily limit, optional time window, rotating sounds; node API 1.3
  `dissuasore` device with built-in synthesized sounds (raptor, falcon, crow alarm, shot, gas cannon) and
  custom WAV files, max 30 s per run and 2 minutes per hour, never over the siren.
- **Sound events**: YAMNet sound recognition from the Mac microphone and node USB microphones (glass breaking,
  smoke alarm, sirens, screaming, crying, gunshots, dog barking, knocking, voices, bird calls); alerts with the
  photo of the nearest camera; sounds as action targets (glass breaking → siren); smoke alarm alerts even when
  disarmed (configurable); node `GET /audio/flusso` and working `POST /audio/registra` (`/ascolta`).
- Model downloads verified with SHA-256 pinned on first use (`ASSETS` in `detection/models.py`).

## [0.1.0] – 2026-10-17

First public release.

### Added
- Camera discovery with stable IDs (macOS AVFoundation, Windows Media Foundation, Linux), hot-plug and
  automatic reconnection; RTSP/HTTP network cameras with mDNS discovery (`_rtsp._tcp`) and IP tracking.
- Motion detection (MOG2) and object detection with YOLOX Nano/S (ONNX Runtime, CoreML acceleration),
  multi-frame confirmation, 80 selectable COCO classes, per-class thresholds and anti-spam pause.
- Alerts: Telegram bot (photo, buttons, commands, authorized users, long polling), SMTP email with photo
  attached/inline and link to the Telegram message (provider presets, Gmail app password), generic SMS
  providers (HTTP, Twilio, email-to-SMS) with daily limit; retry queue.
- Arm/disarm with persistent mute, schedules (weekdays, date ranges), presence detection from phones on Wi-Fi.
- External nodes: multiple nodes, certificate pinning, HMAC-SHA256 signed requests with replay protection,
  action editor, confirmation via Telegram, "Stop all", node simulator.
- Safety rules: siren max 180 s every 30 min, lock and audio never automatic, actions only for persons and
  only when armed, stale Telegram commands ignored, confirmation buttons expire.
- "Night console" interface: camera grid, all-cameras page, event history, animated status logo,
  built-in user guide (Italian), settings with "How to" panels, test menu.
- 24/7 operation: start at login with restart, sleep prevention, PyInstaller spec.
- Local event archive with automatic deletion; credentials in the OS keychain.

Development history before the public release (16–17 October 2026) is kept privately.
