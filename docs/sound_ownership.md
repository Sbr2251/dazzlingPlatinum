# Sound ownership

This note records who writes what in the sound path, because the answer isn't
obvious from any one file. I checked the compiled sources only: the port
builds `libraries/sim7/src/snd/` for the sequencer, not the ARM7 copies under
`libraries/snd/src/`, and several functions that look live in those copies
never reach the game.

## The threads

The game runs on the main thread, and `SIM_Render` pumps SDL events on that
same thread. That detail settles a lot of questions. A pause, a background
transition or a device removal can't land while the game is blocked inside a
sound wait, because the code that would set the pause is the code that's
blocked.

Four other threads touch sound:

| Thread | What it does |
| --- | --- |
| SDL audio callback | Runs the sequencer ticks and mixes channels, unless lockstep is on |
| Silent fallback | Runs ticks and channel progression when no device is open |
| PXI | Reads the mailbox the game filled, including every sound command list |
| Alarm threads | One per capture alarm, sleeping and then calling the capture handler |

Lockstep changes the picture rather than simplifying it. The callback writes
silence, the game thread advances sound by exactly one frame in
`SIM_Audio_LockstepFrame`, and the PXI and alarm threads keep running on wall
clock. `SIM_Pxi_LockstepDrain` waits for the mailbox to empty before each
frame's sound tick, which is what makes command timing deterministic today.
A soft reset re-executes the process, so there's no in-process reset to make
safe.

## Who writes what

| State | Writers today | Readers |
| --- | --- | --- |
| `SNDi_Work` players, tracks, channels | Audio driver, and PXI for prepare, start, stop and pause | The same two |
| Sequence byte cache | Whoever reads sequence bytes, so both of those | The sequencer |
| Channel control, timer, sample pointer, cursors | Audio driver, plus PXI through channel setup on a note | The mixer |
| Shared work: player status, ticks, variables | Sequencer ticks, plus PXI for prepare and stop | The game |
| Finished command tag | PXI, once per non-null list | The game, which recycles command nodes from it |
| Command free, reserve and waiting lists | The game alone | PXI reads the list it was sent |
| NitroSystem handles, faders, player lists | The game alone | The game, using shared work for liveness |
| Sound heaps, file addresses, bank wave links | The game alone | The sequencer reads banks, waves and sequences |
| Alarm and capture bookkeeping | PXI, plus the alarm threads' own flag | The capture handler |

Two things stand out. The game never writes sequencer state, which is good
news: it only produces commands and owns the memory those commands point at.
PXI is the second sequencer writer, and it's the one that has to stop being
one.

`OS_DisableInterrupts` and `SNDi_LockMutex` are both empty in the port, so
none of the original protection survived. Only the channel control and timer
words and the active mask got atomic treatment.

## Memory lifetime is the hard part

Serializing commands doesn't by itself make heap reuse safe, and this is
where I'd expect a careless version to go wrong.

A released voice outlives its player. `FinishPlayer` releases each channel
and drops its callback, but the channel keeps sounding through its envelope
with a sample pointer into the wave archive. A scene change stops the
sequences and then immediately rewinds the heap and loads new data over those
addresses, so the tail plays whatever arrived there.

Disposal also runs ahead of the commands that were supposed to protect it.
Battle entry queues a pause for the field player, then rewinds the heap
before anything flushes that pause. The wave archive's dispose callback
unlinks it from the field bank while the sequencer may still be starting
notes from that bank. `EraseSync` waits afterwards, which is too late to help
and, today, only waits for PXI to acknowledge invalidation commands it drops.

Field music resume depends on the paused player surviving all of that. Its
bank stays below the saved heap state, its sequence lives in the field
player's own heap, and returning reloads the waves and rebinds them before
unpausing. A retirement scheme therefore has to detach live voices from a
retiring wave without finishing the paused player that references its bank,
and it can't assume the wave comes back at the same address. That's also why
wiring up the raw invalidation opcodes isn't a substitute: they know a range
and nothing about which of those outcomes the game needs.

Cries have the same shape in miniature. Each cry clears its player heap
first, so a repeated cry reuses memory a released echo may still be reading.

Nothing else allocates from the sound heaps except the archive headers, the
player heaps themselves and the dead stream player, so the file types the
loader disposes are the whole retirement problem.

## Status the game actually uses

`NNSi_SndPlayerMain` reads the player status mask once and reclaims any
sequence player the sequencer has finished. Tick counters reach one game
caller. Sequence variables have no game reader, although sequences write
them. Channel and capture status are never updated in the port, and they
should stay that way for now: wave-out polls channel status to decide whether
it's finished, and its channels are ordinary sequencer channels because locks
are dropped. Publishing real channel activity would make recorded cries and
reversed cries wait on whatever the music happened to be doing.

The finished command tag carries the recycling contract. The game returns a
list's nodes to the free list when the tag passes it, so the tag may only
move after a list has really run, once per non-null list. The null message
`RequestCommandProc` sends must not move it.

## Where a blocking wait can happen

The game blocks in `SND_WaitForCommandProc`, in the blocking forms of flush,
allocate and receive, and through `EraseSync` under every heap clear and
rollback with callbacks. Capture start and stop, wave-out waits and stopping
all sound take the same route. Any design has to make those progress with no
device, with the device paused, across a loss and reopen, at startup before
the first callback, and in lockstep where the game thread is the only driver
and is the thread that's blocked. A queue that only a callback drains
deadlocks lockstep immediately, because heap clears happen during ordinary
scene loads.

There's also a plain bug in the blocking flush retry: it casts the reserve
list pointer to `u32`, while the first attempt sends it at full width.

## The design this points to

One ordered stream, one active writer, and explicit retirement:

1. The game keeps handles, faders, heaps and command production. PXI keeps
   transporting, but it copies sound work into a bounded queue instead of
   running it. Legacy timer and alarm work stays on PXI, since it spawns and
   joins threads, and a barrier keeps it in order with the sequencer work
   around it.
2. The audio driver drains the queue between mixing blocks. The silent
   fallback takes over only after the device driver has stopped, and lockstep
   gives the job to the game thread at the existing frame boundary instead of
   either. A token makes "one active writer" a checked fact rather than a
   comment, and the callback never waits for it.
3. Bank link changes and retirements travel in the same stream, after the
   commands the game had already queued. A heap clear or rollback fences
   before it frees anything, so reuse waits for the owner to detach voices
   and cached references. Ranges are half-open and pointer-width, and a
   retiring wave doesn't finish a paused player.
4. A synchronous wait services the queue itself when no driver can, without
   advancing ticks, samples or alarms. Queue emptiness isn't the signal;
   sequence numbers and the finished tag are.

External controls come after that, and only the small allowed set. The
sequencer handlers write by byte offset with no checking at all, so the
decoder has to allowlist the exact field, width, player and track mask before
anything reaches them.

## What the offline test proves

`sim_audio_offline_test` renders the real sequencer, mixer and resampler into
memory at 44.1 and 48 kHz. It shows the render doesn't depend on the caller's
chunk size, that authored levels keep the ratios the decibel table promises,
and that the player fader, track fader, pitch, pan, mute and tempo ratio
handlers already do the right thing in the SDK's own units. It also shows a
dense mix saturates rather than wrapping, with the peak and clipped count
printed.

It doesn't prove anything about threads or lifetime, and it isn't meant to.
Those need the queue first, then stress and lockstep traces.
