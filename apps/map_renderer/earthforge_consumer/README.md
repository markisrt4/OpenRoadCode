# EarthForge native integration

This independent executable links the installed EarthForge package, not ORC's
MapLibre SDK. It exercises the existing navigation data root, shared vector
streaming and native offscreen frame delivery. It does not replace the
production renderer or implement the ZeroMQ protocol.

Configure independently with:

```sh
cmake -S apps/map_renderer/earthforge_consumer -B /path/to/build \
  -DCMAKE_PREFIX_PATH=/path/to/earthforge/install
cmake --build /path/to/build
/path/to/build/orc-earthforge-consumer /path/to/navigation-data
```

Use an EarthForge installation with MapLibre, GeoJSON and Vector enabled,
including the public feature_stream.hpp header. Use its matching SDK runtime
environment. The probe uses a fixed Detroit camera and a 30-second deadline.
Acceptance of a snapshot does not certify geographic coverage or visual parity.
The production renderer remains unchanged until command and embedding parity.
