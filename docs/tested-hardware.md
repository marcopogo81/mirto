# Hardware tested with Mirto

*Last updated: 5 December 2026 · Mirto 0.3.0 · Mirto Node 0.12.1*

This page lists the hardware Mirto has actually been run on: computers, Raspberry Pi boards, cameras,
microphones and speakers. It is short on purpose. A line goes in only when somebody has plugged the
thing in and watched it work, or watched it fail, and every line carries the date it was last checked.

So far everything here comes from one house and one person. That is the main limit of this page, and
the reason for the last section: if you run Mirto on something else, tell us.

**How to read the status column**

| Status | Meaning |
|---|---|
| ✅ Tested | Used for real, on the date shown |
| ⚠️ Tested, with limits | It works, and the note says what to watch |
| ❔ Supported, no test on record | The code handles it and nothing suggests a problem, but nobody has written down a test |
| ❌ Does not work | Tried, and it cannot work: the note says why |

## Computers

Mirto itself runs here: the app, the recognition models, the recordings.

| Computer | System | Recognition runs on | Status | Last checked | Notes |
|---|---|---|---|---|---|
| MacBook Air, Apple M5 (10 cores), 16 GB | macOS 26 | Neural Engine (CoreML) | ✅ Tested | Dec 2026 | The machine Mirto is developed and used on every day, with an external monitor attached |
| Desktop PC, Intel Core i7-14700F, 32 GB, NVIDIA GeForce RTX 5070 | Windows 11 Pro | GPU (DirectML) | ⚠️ Tested, with limits | Oct 2026 | App, node pairing, siren, recording, Telegram alerts all checked. **USB cameras have not been tried on Windows yet**: this PC has no webcam |
| Intel Mac | macOS | CPU | ❔ Supported, no test on record | – | The user guide lists it; we do not own one |
| Any PC without a dedicated GPU | Windows 10/11 | CPU | ❔ Supported, no test on record | – | Our only Windows machine is a gaming PC, which says little about a modest laptop |

Every change is also run by the automated tests on Linux, macOS and Windows with Python 3.11 and 3.12.
That proves the code, not the hardware, so it is not counted in the table above.

**What we would call the realistic minimum**: the MacBook Air above. A laptop with 16 GB that stays on
all day is the smallest setup we can vouch for.

## Raspberry Pi boards (the node)

The node is a Raspberry Pi with a camera and a speaker that Mirto pairs with once. See
[The Raspberry node](../README.md#the-raspberry-node-node) for what it does.

| Board | Memory | Status | Last checked | Notes |
|---|---|---|---|---|
| Raspberry Pi 4 Model B (Rev 1.2) | 8 GB | ✅ Tested | Nov 2026 | The reference node, in service every day: camera, siren, microphone, ring-buffer recording, pairing from both macOS and Windows |
| Raspberry Pi 3 Model B (Rev 1.2) | 1 GB | ⚠️ Tested, with limits | Oct 2026 | The ready-made image was tested on it end to end: blank card, first boot, pairing, camera in the grid. Its Ethernet is 100 Mbit/s shared with USB, and recording at 1080p under load has not been measured |
| Raspberry Pi 5 | – | ❔ Supported, no test on record | – | Listed in the user guide next to the Pi 4; we do not own one |
| Raspberry Pi Zero family | – | ❔ Supported, no test on record | – | Never tried |

**Storage**: the node records to its microSD card (a low limit, about 2 GB) or to a USB disk. Both
nodes above run from the microSD card; recording to an SSD is supported and has no test on record.

## Cameras

Mirto opens three kinds of camera: the ones your computer already sees (built-in, USB), network
cameras that offer a local RTSP stream, and the camera of a node.

| Camera | Kind | Connected to | Status | Last checked | Notes |
|---|---|---|---|---|---|
| MacBook Air built-in camera | Built-in | Mac | ✅ Tested | Dec 2026 | Found on its own, stable ID |
| Raspberry Pi Camera Module, NoIR | Node camera | Raspberry Pi 4 | ✅ Tested | Nov 2026 | The night camera of the reference node. A NoIR module needs an infrared illuminator to see in the dark |
| Raspberry Pi Camera Module v2 (Sony IMX219) | Node camera | Raspberry Pi 3 Model B | ✅ Tested | Oct 2026 | Standard module, not NoIR |
| USB webcam (UVC) | USB | Mac | ✅ Tested | Dec 2026 | Works on the MacBook Air above. The model was not written down |
| USB webcam (UVC) | USB | Windows PC | ❔ Supported, no test on record | – | Not tried yet: the next thing on our list |
| iPhone 12 as a camera (Continuity Camera) | Wireless | Mac | ✅ Tested | Dec 2026 | Works with the MacBook Air above. Switch it off in Mirto if you do not want the phone used every time it comes near the computer |
| Third-party network camera with RTSP or ONVIF | Network | Any | ❔ Supported, no test on record | – | **No third-party IP camera has been tested yet.** The node's own camera uses the same RTSP path every day, which is why we expect them to work |
| Linklemo Wi-Fi camera (firmware 2.0.0-45-3) | Wi-Fi, cloud only | – | ❌ Does not work | Oct 2026 | It offers no local stream at all: no RTSP, no ONVIF, no open port on the home network. It only talks to its maker's servers, so there is nothing for Mirto, or any other program, to connect to |

### Before you buy a network camera

The Linklemo above is the common case among cheap Wi-Fi cameras, and it is not a limit of Mirto: a
camera that can be viewed only from its own app has no stream anybody else can open. In order of
importance, look for:

1. **RTSP stated in the specifications**, with the stream address documented. This is the one that matters.
2. **ONVIF** (Profile S or T). It is not needed to watch, it is how a camera says where its stream is, so
   Mirto can add it without you typing an address.
3. **No cloud requirement**: it must keep working with the internet unplugged.
4. **2.4 GHz Wi-Fi**, or better **PoE**: a camera on its own cable does not go down with the Wi-Fi.

To check a camera you already own, run `python tools/cerca_camere_rete.py`: it asks the network over
ONVIF and mDNS, tries the usual camera ports, and tells apart the three cases that look the same from
outside: not there, there but speaking another protocol, there and talking to nobody.

## Microphones

Used for sound recognition (breaking glass, smoke alarm, barking) and for `/listen` from Telegram.

| Microphone | Connected to | Status | Last checked | Notes |
|---|---|---|---|---|
| C-Media USB PnP Sound Device (generic USB microphone) | Raspberry Pi 4 | ✅ Tested | Oct 2026 | Capture only. At factory settings the level is far too low to recognise anything: with gain raised and the automatic gain control switched off, speech reaches about 38% of full scale and a hand clap at two metres about 50%. The node now sets these values by itself |
| MacBook Air built-in microphone | Mac | ❔ Supported, no test on record | – | Sound recognition on the computer uses it; no measured test was written down |
| Microphone of a Bluetooth speaker | Raspberry Pi | ❌ Does not work | Oct 2026 | Too poor to be useful over Bluetooth. Use a USB microphone |

## Speakers

Used by the node for the siren, the deterrent sounds and voice messages.

| Speaker | Output | Connected to | Status | Last checked | Notes |
|---|---|---|---|---|---|
| Generic USB speaker (Jieli UACDemoV1.0) | USB | Raspberry Pi 4 | ⚠️ Tested, with limits | Oct 2026 | Works well. **A USB speaker that is switched off still looks present**: the node plays, nothing is heard, and neither the node nor Mirto can tell. On this model the red light is on when it is off |
| Wired speaker on the 3.5 mm jack | Jack | Raspberry Pi 4 | ✅ Tested | Oct 2026 | The most reliable choice for a permanent installation |
| JBL Flip 6 | Bluetooth | Raspberry Pi 4 | ✅ Tested | Dec 2026 | Plays very well from the node, and pairing from Mirto takes about ten seconds. Keep in mind that any Bluetooth speaker switches itself off after a while, can be taken over by a phone, and loses the pairing if you put it back in pairing mode: for a siren you rely on, a wired speaker is safer |
| Monitor or TV speakers | HDMI | Raspberry Pi | ❔ Supported, no test on record | – | The output can be chosen; nobody has listened to it |

If the chosen speaker does not answer, the siren still sounds from the next available output.

## Lights and outputs

| Device | Connected to | Status | Last checked | Notes |
|---|---|---|---|---|
| The board's green LED, as a test light | Raspberry Pi 4 | ✅ Tested | Oct 2026 | Blinks through the kernel's timer trigger. It is there to try an action without wiring anything |
| The board's green LED, as a test light | Raspberry Pi 3 Model B | ❔ Supported, no test on record | – | The LED has a different name on this board; the node looks for both |

Smart lights, plugs and sensors reached through an MQTT broker are a different subject: they are
found by what they announce, not by model. See chapter 13 of the [user guide](../USER_GUIDE.md).

## Tell us what you run it on

This is the most useful thing a new user can do for the project.

1. Open an issue or a post in [Discussions](https://github.com/marcopogo81/mirto/discussions) with the
   make and model, what it is connected to, and what works and what does not.
2. Attach the diagnostic report: `python -m mirto --diagnostics` prints one with no personal data in it.
   For a node, use *Settings → Nodes → Configuration → Status & diagnosis → Copy for support*.
3. We add the line here, with your name if you want it.

Two rules keep this page worth reading. Only hardware that was really tried goes in, including the
things that failed. And if a manufacturer or a shop ever provides a unit for testing, the line will
say so, and it will say what we measured.
