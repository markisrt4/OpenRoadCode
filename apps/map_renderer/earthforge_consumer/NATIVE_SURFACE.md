# Application-owned native surface (MAR-122)

The native surface attaches EGL ES3 directly to an existing X11 drawable
owned by the application. It does not create or reparent windows, launch
processes, consume X11 events or transfer framebuffer pixels through Python.

The host must keep the drawable alive until the surface is destroyed.
Construction, rendering, camera commands and destruction must occur on the
same owner thread. The host supplies attribution and schedules rendering.
A compatible native visual is required; failure is explicit rather than
silently creating a different window.

This is a first native integration layer, not yet a Tk binding or production
runtime. The existing MapLibre synchronous frame submission may block while
resources load; do not schedule it on the Tk event thread until that behavior
is addressed. Context compatibility and direct presentation require runtime
qualification on Termux and desktop Linux. The standalone GLFW preview
remains a diagnostic tool only.

## Presentation statistics

Read `surface.presentation_statistics` on the owner thread before closing.
Compare two snapshots from the same surface over elapsed monotonic seconds.

- Service frequency in Hz is the change in `render_requests` divided by elapsed seconds.
  This counts EarthForge host render attempts, including rejections and failures.
  Tk callbacks that never reach the renderer are excluded.
- Presented FPS is the change in `presented_frames` divided by elapsed seconds.
  Each successful host swap counts once. This measures EGL presentation, not display scanout.
- `skipped_presentations` counts accepted requests without a swap. Servicing the
  event loop can succeed without a redraw, and one request can present multiple frames.

`last_render_s` includes host preparation and any swaps. `last_swap_s` retains
the last successful swap latency across skips. Divide the change in `total_swap_s`
by the change in `presented_frames` for mean swap latency when frames advanced.
All times are seconds. Profiling flags are optional.


### Owner-thread shutdown

Close each surface on its creating thread before destroying the Tk drawable. If the final Python reference is released on another thread, native ownership is queued for the original owner. Call `drain_deferred_surfaces()` on that owner thread while the drawable is still valid; it returns the number of destroyed surfaces. The application must coordinate reference release and drain before drawable destruction or owner-thread exit. Draining on another thread does not reclaim the original owner's resources. No automatic Tk scheduling is provided by the native binding. If the owner exits without draining, resources are deliberately retained rather than destroyed on an invalid thread.
