# Lighting UI contracts

The lighting screen uses [`LightingUiIf`](../ui/lighting/lighting_ui_if.py)
for snapshots and [`LightingRequestHandlerIf`](../ui/lighting/lighting_request_handler_if.py)
for controls. The presenter adapts an injected `LightingControllerIf`. The
controller owns output commands and mode transitions, and the transport owns BLE
discovery, connection and write recovery. The Tk screen owns interaction and
formats the resulting values. The shared lighting factory selects the BLE adapter
or an unavailable stub. The optional Web UI audio integration composes a
simulated controller and exposes the existing host-music endpoint through
`HostMusicRequestIf`.

<div class="forge-diagram-legend orc-diagram-legend" aria-label="Architecture diagram legend">
  <strong>Diagram key</strong>
  <span><i class="orc-legend-swatch orc-legend-app"></i>App / UI</span>
  <span><i class="orc-legend-swatch orc-legend-controller"></i>Controller / domain</span>
  <span><i class="orc-legend-swatch orc-legend-message"></i>Contract</span>
  <span><i class="orc-legend-swatch orc-legend-adapter"></i>Protocol / hardware</span>
</div>

```mermaid
flowchart TD
    ui["Tk lighting screen"] --> snapshots["LightingUiIf"]
    ui --> requests["LightingRequestHandlerIf"]
    presenter["LightingPresenter"] --> snapshots
    presenter --> requests
    presenter --> controllerIf["LightingControllerIf"]
    controller["LEDDMX controller"] --> controllerIf
    controller --> gattIf["BleGattTransportIf"]
    bleak["Bleak GATT transport"] --> gattIf
    web["Web music visualizer"] --> host["HostMusicRequestIf"]
    session["Web music lighting session"] --> host
    session --> bridge["Audio analyzer output bridge"] --> demo["Simulated controller"]

    classDef app fill:#dbeafe,stroke:#2563eb,color:#172554;
    classDef contract fill:#ffedd5,stroke:#ea580c,color:#7c2d12;
    classDef domain fill:#dcfce7,stroke:#16a34a,color:#14532d;
    classDef hardware fill:#fee2e2,stroke:#dc2626,color:#7f1d1d;
    class ui,web,session app;
    class snapshots,requests,controllerIf,gattIf,host contract;
    class presenter,controller,bridge,demo domain;
    class bleak hardware;
```

## State, capabilities and availability

Each snapshot contains typed, immutable settings and operation metadata. Unknown
settings are `None`. They stay unknown after connecting because LEDDMX has no
state readback. Successful commands supply cached values. A disconnected snapshot
with cached settings is last-known. After reconnect, settings stay last-known
until a successful settings command in the new BLE connection generation. Older
fields still represent their individual last command. The contract reserves
confirmed provenance for backends with device readback.

Device address and advertised name are optional. A backend without BLE support
publishes unavailable state and its setup error. A configured BLE backend with
no reachable target publishes the transport's failed state after a connection
attempt. An operational error is independent of settings and connection state.

Capabilities describe configured support independently of whether the target is
currently reachable. Built-in effects and native music options use stable
selection indices and display labels. The LEDDMX adapter maps existing indices
onto its protocol. Presets remain Tk color shortcuts. Color temperature, custom
animation selection and direction are supported by the request contract. The
adapter selects custom animations already held by the device. Upload and
persistence of custom color sequences, user-controlled device discovery and
selection, and BLE state readback have no exposed capability.

## Connection lifecycle

```mermaid
stateDiagram-v2
    [*] --> Unavailable: BLE support absent
    [*] --> Disconnected: BLE adapter created
    Disconnected --> Connecting: Connect request
    Connecting --> Connected: GATT target ready
    Connecting --> Failed: GATT target unavailable
    Connected --> Reconnecting: Link lost or write retry
    Reconnecting --> Connected: A later connection or write recovers the link
    Reconnecting --> Failed: Retry fails
    Failed --> Connecting: Connect request
    Connected --> Disconnecting: Explicit disconnect or reconnect
    Disconnecting --> Disconnected: GATT client released
    Disconnecting --> Failed: Disconnect fails
```

The transport's reconnecting status can represent a lost link awaiting the next
write or explicit connection request. The controller does not add a periodic BLE
retry. Explicit disconnect blocks future writes until connect or reconnect
restores intent to operate. The Tk screen refreshes the cached controller
snapshot while visible so asynchronous link changes surface without a user
command. Refresh reads memory and performs no GATT operations.

## Mode transitions

```mermaid
stateDiagram-v2
    [*] --> Unknown
    Unknown --> Selected: First successful mode command
    Selected --> Selected: Successful RGB temperature effect or native music command
    Selected --> Selected: Brightness power or direction command
    Selected --> Selected: Failed mode command keeps the previous selection
    Selected --> HostMusic: Enabled simulation accepts an analyzer frame
    Unknown --> HostMusic: Enabled simulation accepts an analyzer frame
    HostMusic --> Selected: Manual mode revokes analyzer ownership
    HostMusic --> StaticRGB: Stop retains the last host RGB frame
```

Mode changes are committed on successful mode-setting commands. Pattern zero,
native EQ zero and custom animation Off select the effect-off mode. Power is a
separate cached setting. Power changes, brightness and custom direction retain
the last successful mode. Disconnect retains the cached BLE mode and reconnect
does not replay it. In the current host-music integration, the simulated
controller arbitrates ownership and atomically accepts RGB and brightness frames.
Manual mode commands revoke host control, power-off pauses frame output and
explicit disconnect releases host ownership. Stopping host mode leaves the latest
RGB frame as the selected static output. The current BLE runtime advertises
device-native music support. Host audio control is wired only in the optional
Web UI simulation.

## Requests, concurrency and cleanup

```mermaid
sequenceDiagram
    participant UI as Frontend on UI thread
    participant P as LightingPresenter
    participant C as Controller on BLE loop
    participant G as GATT transport
    UI->>P: Semantic request
    P-->>UI: Snapshot with pending operation
    P->>C: Submit validated command
    C->>G: Execute in queue order
    G-->>C: Write result
    C-->>P: Future completion via UI dispatch queue
    P->>C: Read latest authoritative snapshot
    P-->>UI: Publish changed snapshot if attached
```

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Running: Existing BLE loop starts work
    Pending --> Cancelled: Superseded or shutdown
    Running --> Succeeded: Command completes
    Running --> Failed: Command errors or shutdown interrupts it
    Succeeded --> [*]
    Failed --> [*]
    Cancelled --> [*]
```

Requests and attachment are UI-thread operations. Controller futures may complete
on any thread. Their callbacks queue completion on the existing UI dispatcher.
The presenter gives each request its own pending entry. It reads the latest
controller state after completion and preserves the last published settings if a
snapshot read fails. The most recently submitted request owns the result message.
Older and cancelled requests remove only their own pending entries. A successful
completion of the latest request clears the previous operation error. Connection
errors remain independent. Structured diagnostics retain the original operation
ID across threads.

The LEDDMX command queue runs on the existing controller loop. A contiguous run
of unstarted color and brightness work keeps only the newest command of each
kind, in latest submission order. The replaced futures are cancelled. Mode,
power and connection commands form barriers. A running command is never
superseded. Shutdown rejects new work, cancels queued work, gives the running
command a bounded opportunity to finish, then disconnects and stops the loop.

The ORC UI and Car UI compositions each create one presenter for their controller. Showing the
screen attaches the presenter, and hiding it unbinds the handler and stops
refresh. Frontend shutdown closes the presenter before destroying Tk. Runtime
cleanup closes the controller. The Web UI stops audio fanout before closing the
simulation.

## Tk screen

The color wheel previews RGB locally until release. Brightness and white balance
use drawn level controls with a short input debounce. The output panel exposes
one tab at a time for effects, custom animation, device music, or white balance.
Custom controls appear when the controller advertises them. The wheel scales
with the available viewport. Mode pickers show the selected option and use
previous and next buttons plus a separate Apply action. The output panel has no
scrollbars or scrollable dropdowns.

The ORC UI composition injects its notification sink into the lighting screen.
Connection and request errors appear in the standard popup. Persistent errors
publish once until the failure changes or clears. The screen retains a short
connection and operation status beside the reconnect action.

## Extending and accepting the contract

For a new controller, implement `LightingControllerIf`, publish explicit
capabilities and cached provenance, and map semantic commands at the adapter
boundary. Keep connection management in its existing transport mechanism. Add a
strict typing witness and hardware-free tests with controlled command futures.
For a new frontend, implement `LightingUiIf`, bind the request handler from
composition, and dispatch state callbacks on the frontend thread. Render optional
values and missing capabilities explicitly, and keep programmatic updates silent.

On a Raspberry Pi 5 with LEDDMX hardware, record the exact commit, adapter and
device model in MAR-85. Check startup without BLE and with no reachable target,
connection and reconnect, dropped links during writes, power cycling, RGB drags,
brightness while an effect is running, temperature, native music and custom
animation controls. Confirm which states the device retains after a reconnect,
and verify clean shutdown with in-flight work. Verify the existing controls on
the primary 1280×720 display. Check 1024×600 and
800×480 compatibility during visual acceptance.
