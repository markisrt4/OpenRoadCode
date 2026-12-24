# OpenRoadCode Navigation Command Service IDD

## Interface

The navigation command service is a ZeroMQ REQ/REP interface. The server endpoint is defined by `services.navigation.zeromq_navigation_command_server.DEFAULT_NAVIGATION_COMMAND_ENDPOINT` and may be overridden by runtime configuration.

Each request is one JSON object. Each request receives exactly one JSON response.

## Commands

Versioning is command-semantic rather than envelope-version based in the current interface. The supported command names are:

- `navigation.calibrate_stationary`
- `navigation.reset_heading`
- `navigation.route.calculate`
- `navigation.route.start`
- `navigation.route.cancel`
- `navigation.route.simulate`
- `navigation.route.simulation.stop`

## Request envelope

```json
{
  "command": "navigation.route.calculate",
  "arguments": {}
}
```

`command` is required. `arguments` is an object and may be empty.

## Response envelope

Successful commands return:

```json
{
  "ok": true,
  "message": "Route calculated",
  "data": {}
}
```

Rejected commands return:

```json
{
  "ok": false,
  "message": "Human-readable failure reason",
  "data": null
}
```

`data` is command-specific and may be omitted or null when the command has no result payload.

## Stationary calibration

Command: `navigation.calibrate_stationary`

Arguments:

| Field | JSON type | Default | Meaning |
| --- | --- | --- | --- |
| `sample_count` | integer | 100 | Number of stationary samples to collect |
| `sample_interval_s` | number | 0.01 | Delay in seconds between samples |

Successful response message: `Stationary calibration complete`.

## Heading reset

Command: `navigation.reset_heading`

Arguments:

| Field | JSON type | Default | Meaning |
| --- | --- | --- | --- |
| `heading_rad` | number | 0.0 | Relative heading to establish, in radians |

Successful response message: `Heading reset complete`. Existing clients can send
`heading_deg` as an explicitly legacy field. A request cannot supply both units.

## Route calculation

Command: `navigation.route.calculate`

Request example:

```json
{
  "command": "navigation.route.calculate",
  "arguments": {
    "origin": {"latitude_rad": 0.74705, "longitude_rad": -1.44885},
    "destination": {"latitude_rad": 0.73882, "longitude_rad": -1.44942},
    "travel_mode": "AUTO"
  }
}
```

Use `latitude_rad` and `longitude_rad` for WGS84 coordinates. Latitude must
be within `[-π/2, π/2]` and longitude within `[-π, π]`. The server consumes
legacy `latitude` and `longitude` objects as decimal degrees. Mixed coordinate
keys are invalid. Version 2 coordinates can also carry nullable `altitude_m`
and an `altitude_reference` value from libNavigationForge.

Supported travel modes are `AUTO`, `BICYCLE`, `PEDESTRIAN`, and `MOTORCYCLE`.
Omit `origin` to use the current usable navigation fix. `destination` may be
an address string when geocoding is configured. `travel_mode` defaults to `AUTO`.

Successful route data has this shape:

```json
{
  "schema_version": 2,
  "operation_id": "route-operation-id",
  "distance_m": 56648.9088,
  "duration_s": 2700.0,
  "shape": [
    {"latitude_rad": 0.74705, "longitude_rad": -1.44885}
  ],
  "maneuvers": [
    {
      "instruction": "Head south",
      "verbal_instruction": "Head south",
      "distance_m": 643.7376,
      "duration_s": 50.0,
      "begin_shape_index": 0,
      "end_shape_index": 4,
      "turn": "straight",
      "road_name": null
    }
  ]
}
```

Version 2 uses meters for distance and elapsed seconds for travel duration.
The typed client also reads unversioned or version 1 route results and converts
their explicitly legacy degree and mile fields. Unknown versions are rejected.

`operation_id` is the route's correlation identifier for diagnostics and may be
null when no identifier was assigned.

## Active route and local playback

| Command | Arguments | Successful result / behavior |
| --- | --- | --- |
| `navigation.route.start` | Same as route calculation | Returns route data and activates guidance; message `Route started` |
| `navigation.route.cancel` | Empty object | Cancels the active session and stops playback; message `Active route cancelled`; no data |
| `navigation.route.simulate` | Optional `time_scale`, positive finite number, default 60 | Starts active-route playback; message `Route simulation started at <scale>x`; no data |
| `navigation.route.simulation.stop` | Empty object | Stops playback without canceling the route; message `Route simulation stopped`; no data |

Example playback request:

```json
{"command": "navigation.route.simulate", "arguments": {"time_scale": 60}}
```

`time_scale` is a dimensionless speed multiplier relative to planned route
duration. Playback follows calculated geometry, not traffic or real vehicle
movement. Position telemetry identifies these reports as `route-simulation`.
Android/gpsd playback is local to ORC: live receivers keep running and the bridge
continues reporting real GPS. Stop/cancel/replacement/arrival resumes fresh live
delivery; restarting never resumes an old playback session. Browser and standalone
simulation sources return to their normal configured input/profile on stop.

Simulation rejects unavailable playback support, a missing active route, a
non-running source, invalid time scale, or unusable route geometry with `ok=false`
and a reason. Route start rejects unavailable guidance. Cancellation is
idempotent, and stopping supported playback while inactive is harmless.

## Error behavior

Unknown commands return `ok=false`. Route calculation also returns `ok=false` when route planning is unavailable, origin/destination objects are missing or malformed, or the travel mode is unsupported. Transport clients may separately raise an error on timeout or malformed response data.

## Ownership

`NavigationCommandService` owns command semantics independently of transport. The ZeroMQ server owns REQ/REP transport only. UI request handlers and `NavigationCommandClient` are clients of this service and must not duplicate command execution policy.

## Versioning

Breaking changes to an existing command's request or response semantics require coordinated client/server updates. If independent compatibility becomes necessary, add an explicit protocol version before introducing incompatible deployed endpoints.
