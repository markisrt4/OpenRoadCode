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
